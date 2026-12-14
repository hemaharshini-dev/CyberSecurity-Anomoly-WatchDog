"""Validated login policies evaluated against a stable, event-time ordered CSV snapshot."""
from collections import Counter, defaultdict, deque
import csv
from datetime import datetime
from functools import lru_cache
import json
import os
from pathlib import Path
from threading import Lock
from uuid import uuid4

from psycopg.types.json import Jsonb
from backend import incident_store
from backend import stream_state

from backend.detections import CUSTOM_TYPES as TYPES

LOCK = Lock()


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Expected a rule object.")
    name, kind = data.get("name"), data.get("kind")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable():
        raise ValueError("Enter a rule name of 1 to 80 printable characters.")
    if not isinstance(kind, str) or kind not in TYPES:
        raise ValueError("Choose a supported rule type.")
    if type(data.get("enabled")) is not bool or data.get("severity") not in ("medium", "high"):
        raise ValueError("Select a severity and enabled state.")
    rule = dict(name=name.strip(), kind=kind, enabled=data["enabled"], severity=data["severity"])

    def integer(key, low, high):
        value = data.get(key)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} must be an integer from {low} to {high}.")
        return value

    if kind == "restricted":
        value = data.get("location")
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80 or not value.isprintable():
            raise ValueError("Enter a restricted location.")
        rule["location"] = value.strip()
    elif kind == "hours":
        rule.update(start=integer("start", 0, 23), end=integer("end", 0, 23))
        if rule["start"] == rule["end"]:
            raise ValueError("Start and end hours must differ.")
    else:
        rule.update(threshold=integer("threshold", 2, 1000), minutes=integer("minutes", 1, 1440))
    if set(data) - set(rule):
        raise ValueError("Unexpected rule fields.")
    return rule


def read_store(db, path):
    if db:
        return [row[0] for row in db.execute("SELECT policy FROM sentinel_rules ORDER BY id")]
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf8"))


def policies(path, method="GET", key=None, data=None):
    from contextlib import nullcontext
    path = Path(path)
    with LOCK, (incident_store.connect() if os.getenv("SENTINELOPS_DATABASE_URL") else nullcontext()) as db:
        if db and method != "GET":
            db.execute("SELECT pg_advisory_xact_lock(hashtext('sentinel_rules'))")
        rules = read_store(db, path)
        if method == "GET":
            return rules
        old = next((r for r in rules if r["id"] == key), None)
        if method != "POST" and old is None:
            raise LookupError()
        if method == "POST" and len(rules) >= 50:
            raise ValueError("Limit reached (50 rules).")
        if old:
            rules.remove(old)
        if method == "DELETE":
            if db:
                db.execute("DELETE FROM sentinel_rules WHERE id=%s", (key,))
            result = None
        else:
            result = validate(data)
            if any(r["name"].casefold() == result["name"].casefold() for r in rules):
                raise ValueError("Rule name already exists.")
            result.update(id=key or str(uuid4()), version=(old or {}).get("version", 0) + 1)
            rules.append(result)
            if db:
                db.execute("""INSERT INTO sentinel_rules (id, policy) VALUES (%s,%s)
                    ON CONFLICT (id) DO UPDATE SET policy=excluded.policy""", (result["id"], Jsonb(result)))
        if not db:
            temp = path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(rules, indent=2), encoding="utf8")
            temp.replace(path)
        return result


def evaluate(rule, rows):
    kind = rule["kind"]
    window = rule.get("minutes", 0) * 60
    threshold = rule.get("threshold", 0)
    queues = defaultdict(deque)
    counts = defaultdict(Counter)
    for when, user, location, success in rows:
        match = False
        value = 1
        if kind == "restricted":
            match = location.casefold() == rule["location"].casefold()
        elif kind == "hours":
            start, end = rule["start"], rule["end"]
            match = success and (when.hour - start) % 24 < (end - start) % 24
        else:
            queue, places = queues[user], counts[user]
            while queue and (when - queue[0][0]).total_seconds() > window:
                _, place = queue.popleft()
                places[place] -= 1
                if not places[place]:
                    del places[place]
            if kind == "recovery" and success:
                value = len(queue)
                match = value >= threshold
                queue.clear()
                places.clear()
            elif (kind == "locations" and success) or (kind != "locations" and not success):
                before = len(places) if kind == "locations" else len(queue)
                queue.append((when, location.casefold()))
                places[location.casefold()] += 1
                value = len(places) if kind == "locations" else len(queue)
                match = kind != "recovery" and before < threshold <= value
        if match:
            yield dict(rule_name=rule["name"], kind=kind, severity=rule["severity"],
                       user_id=user, timestamp=when.isoformat(sep=" "), location=location,
                       login_success=success, observed=value, version=rule["version"])


def inputs(folder, path):
    enabled = [r for r in policies(path) if r.get("enabled") and r.get("kind") in TYPES]
    if not enabled:
        return None
    if stream_state.kafka_logs(folder):
        return folder / stream_state.DB, stream_state.versions(folder)["logs"], None, json.dumps(enabled, sort_keys=True)
    logs = folder / "logs.csv"
    stat = logs.stat()
    return logs, stat.st_size, stat.st_mtime_ns, json.dumps(enabled, sort_keys=True)


@lru_cache(maxsize=2)
def matches(snapshot):
    if not snapshot:
        return {}
    logs, size, modified, config = snapshot
    if modified is None:
        rows = [(datetime.strptime(r["timestamp"], "%Y-%m-%d %H:%M:%S"),
                 r["user_id"], r["location"], int(r["login_success"]))
                for r in stream_state.read(logs.parent, "logs")]
    else:
        rows = csv_rows(logs, size, modified)
    rows.sort(key=lambda row: row[0])
    return {"custom_" + rule["id"]: list(evaluate(rule, rows)) for rule in json.loads(config)}


def csv_rows(logs, size, modified):
    with logs.open("rb") as stream:
        if not size:
            raise ValueError("Empty login stream")
        stream.seek(-1, 2)
        if stream.read() != b"\n":
            raise ValueError("Incomplete login event")
    with logs.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not {"user_id", "location", "timestamp", "login_success"} <= set(reader.fieldnames or []):
            raise ValueError("Invalid login headers")
        rows = []
        for row in reader:
            if row["login_success"] not in ("0", "1") or not row["user_id"] or not row["location"]:
                raise ValueError("Invalid login event")
            rows.append((datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S"),
                         row["user_id"], row["location"], int(row["login_success"])))
    stat = logs.stat()
    if (size, modified) != (stat.st_size, stat.st_mtime_ns):
        raise ValueError("Login stream changed")
    return rows
