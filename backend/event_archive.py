"""Append-only raw login history for the local CSV and Kafka feeds."""
import csv
import json
import os
import time

from psycopg.types.json import Jsonb

from backend import incident_store
from backend.log_generator import FIELDS
from backend.reports import fingerprint
from backend import stream_state

BATCH = 1000


def enabled():
    return bool(os.getenv("SENTINELOPS_DATABASE_URL")) and os.getenv("SENTINELOPS_ARCHIVE_LOGS") == "1"


def csv_batch(path, offset):
    rows = []
    with path.open("rb") as stream:
        header = stream.readline()
        if not header.endswith(b"\n"):
            return rows, 0
        fields = tuple(next(csv.reader([header.decode("utf-8-sig")])))
        if fields not in (FIELDS, FIELDS[:4]):
            raise ValueError("Unexpected login header")
        if offset:
            stream.seek(offset)
        while len(rows) < BATCH:
            position = stream.tell()
            line = stream.readline()
            if not line.endswith(b"\n"):
                return rows, position
            values = next(csv.reader([line.decode("utf8")], strict=True))
            if not values:
                continue
            if len(values) != len(fields):
                raise ValueError("Incomplete login record")
            rows.append((position, dict(zip(fields, values))))
        return rows, stream.tell()


def sync(folder, source, previous=None):
    kafka = stream_state.kafka_logs(folder)
    path = folder / (stream_state.DB if kafka else "logs.csv")
    stat = path.stat()
    identity = (source, path, stat.st_ino)
    offset = previous[1] if previous and previous[0] == identity else 0
    if kafka:
        with stream_state.connection(folder) as db:
            rows = [(pos, json.loads(payload)) for pos, payload in db.execute(
                "SELECT rowid,payload FROM results WHERE name='logs' AND rowid>? ORDER BY rowid LIMIT ?",
                (offset, BATCH))]
        if rows:
            offset = rows[-1][0]
    else:
        rows, offset = csv_batch(path, offset if offset <= stat.st_size else 0)
    records = []
    for position, row in rows:
        event = {key: row[key] for key in FIELDS if key in row}
        event["login_success"] = int(event["login_success"])
        # Legacy CSVs have no event IDs. Preserve identical lines at different positions.
        key = fingerprint([event, None if event.get("event_id") else position])
        records.append((source, key, event["user_id"], Jsonb(event)))
    if records:
        with incident_store.connect() as db, db.cursor() as cur:
            cur.executemany("""INSERT INTO sentinel_login_events(source,event_key,account,payload)
                VALUES (%s,%s,%s,%s) ON CONFLICT (source,event_key) DO NOTHING""", records)
    return (identity, offset), len(records)


def worker(folder, source, logger):
    cursor = None
    while True:
        try:
            cursor, count = sync(folder, source, cursor)
            if count == BATCH:
                continue
        except Exception as exc:
            logger.error("Raw login archive failed (%s), retrying", type(exc).__name__)
        time.sleep(5)


def history(source, account, before):
    clauses, args = [], []
    for condition, value in (("source=%s", source), ("account=%s", account), ("id < %s", before)):
        if value:
            clauses.append(condition)
            args.append(value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with incident_store.connect() as db:
        rows = db.execute("SELECT id,source,payload FROM sentinel_login_events" + where +
                          " ORDER BY id DESC LIMIT 101", args).fetchall()
    return dict(events=[dict(source=s, **event) for _, s, event in rows[:100]],
                next=str(rows[99][0]) if len(rows) > 100 else None)
