"""Paced one-minute trials on a disposable local Kafka, Pathway and Flask stack."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import itertools
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

import psycopg
import requests

from backend import auth
from scripts.check_postgres import temporary_database
from backend.kafka_feed import create_topic, publish
from backend.log_generator import events, FIELDS
from backend.replay import detect
from backend import stream_state

RATES = (1000, 5000, 10000, 25000, 50000, 100000)
BASE = "http://127.0.0.1:5000/api/"
clock = time.monotonic


def guard():
    free = min(shutil.disk_usage(p).free for p in ("/tmp", "/mnt/c"))
    memory = int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])
    if free < 4 * 1024**3 or memory < 550 * 1024:
        raise RuntimeError("Stopped at disk or RAM reserve")
    return memory // 1024


@contextmanager
def service(root, env, name, *cmd):
    with (root / (name + ".log")).open("w") as log:
        proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=log, stderr=log)
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def wait_port(proc, port):
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError(f"Service on {port} exited")
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(.25)
    raise TimeoutError(port)


def workload():
    return events(datetime(2026, 12, 1, 9), 42)


def reference(n):
    rows = (dict(zip(FIELDS, row)) for row in itertools.islice(workload(), n))
    return {key: len(values) for key, values in detect(rows).items()}


def counts(folder):
    with stream_state.connection(folder) as db:
        values = dict(db.execute("SELECT name,count(*) FROM results GROUP BY name"))
    # The live store holds the account aggregate for rule3, expanded on read.
    values["rule3"] = len(stream_state.read(folder, "rule3"))
    return values


def trial(root, env, url, n, password):
    expected = reference(n)
    key = f"sentinel-login-bench-{n}"
    folder = root / str(n)
    folder.mkdir()
    create_topic(key)
    env = dict(env, SENTINELOPS_SOURCE=key, SENTINELOPS_DATA_DIR=str(folder))
    with service(root, env, "pipeline", sys.executable, "-m", "backend.pipeline", "--folder", str(folder),
                 "--kafka-topic", key) as pipeline, service(root, env, "api", sys.executable,
                 "-m", "backend.api") as api, requests.Session() as client, ThreadPoolExecutor(1) as pool:
        wait_port(api, 5000)
        client.trust_env = False
        client.headers["X-Sentinel"] = "1"
        client.post(BASE + "login", json=dict(username="Bench", password=password),
                    timeout=5).raise_for_status()
        deadline = clock() + 30
        while not (folder / stream_state.DB).exists():
            if pipeline.poll() is not None or clock() > deadline:
                raise RuntimeError("Pathway failed to start")
            time.sleep(.2)

        def overview():
            before = clock()
            response = client.get(BASE + "incidents?view=overview", timeout=15)
            response.raise_for_status()
            return response.json(), round((clock() - before) * 1000, 1)

        samples = []
        timings = []
        lowest = guard()
        start = clock()
        rows = workload()

        def paced():
            nonlocal lowest
            for i in range(n):
                if i % max(1, n // 60) == 0:
                    lowest = min(lowest, guard())
                    if pipeline.poll() is not None or api.poll() is not None:
                        raise RuntimeError("Service exited during trial")
                if i % max(1, n // 1200) == 0:
                    time.sleep(max(0, start + i * 60 / n - clock()))
                yield next(rows)

        def send():
            publish(key, paced(), n, 0)
            return clock() - start

        print(f"Starting {n:,} events/min", flush=True)
        producer = pool.submit(send)
        for tick in range(10, 61, 10):
            time.sleep(max(0, start + tick - clock()))
            if producer.done():
                producer.result()
            with stream_state.connection(folder) as db:
                seen = db.execute("SELECT count(*) FROM results WHERE name='logs'").fetchone()[0]
            samples.append([round(clock() - start, 3), seen])
            if tick < 60:
                _, latency = overview()
                timings.append(latency)
        delivered = producer.result(timeout=35)
        while True:
            lowest = min(lowest, guard())
            actual = counts(folder)
            if actual.get("logs") == n and all(actual.get(k, 0) == v for k, v in expected.items()):
                break
            if clock() - start > 90:
                raise RuntimeError(f"Detection counts did not converge: {actual}, expected {expected}")
            time.sleep(.25)
        drained = clock() - start
        with stream_state.connection(folder) as db:
            ids = {row[0] for row in db.execute(
                "SELECT json_extract(payload,'$.event_id') FROM results WHERE name='logs'")}
        if ids != {row[4] for row in itertools.islice(workload(), n)}:
            raise RuntimeError("Event ID mismatch")
        with psycopg.connect(url, autocommit=True) as db:
            while True:
                lowest = min(lowest, guard())
                data, _ = overview()
                saved = db.execute("SELECT count(*) FROM sentinel_incidents WHERE source=%s "
                                   "AND withdrawn_at IS NULL", (key,)).fetchone()[0]
                if data["archive"] == "synced" and data["outputs"] == 7 and saved == data["total"] > 0:
                    break
                if clock() - start > 120:
                    raise TimeoutError("Archive failed to catch up")
                time.sleep(1)
        return dict(target_per_min=n, kafka_ack_seconds=round(delivered, 3),
                    elapsed_and_visible=samples, unique_events=len(ids), rule_counts=expected,
                    counts_verified_seconds=round(drained, 3), incidents=saved,
                    archive_confirmed_seconds=round(clock() - start, 3),
                    overview_ms=timings, min_available_mib=lowest)


def main():
    guard()
    for port in (5000, 9092, 9093):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Port {port} in use. Stop the launcher first.")
    output = Path("verification") / datetime.now(timezone.utc).strftime("live-%Y%m%dT%H%M%SZ")
    output.mkdir(parents=True)
    print(output, flush=True)
    results = []
    with tempfile.TemporaryDirectory(prefix="sentinel-load-") as tmp, temporary_database() as url:
        root = Path(tmp)
        # Only copy application source into the disposable stack, never .env or state.
        (root / "backend").mkdir()
        (root / "scripts").mkdir()
        for path in [*Path("backend").glob("*.py"), Path("backend/incidents.sql"),
                     Path("scripts/kafka-local.sh")]:
            shutil.copyfile(path, root / path)
        (root / "custom_rules.json").write_text("[]")
        dist, = Path(".kafka").glob("kafka_2.13-*/bin")
        (root / ".kafka").mkdir()
        (root / ".kafka" / dist.parent.name).symlink_to(dist.parent.resolve())
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GROQ_", "SENTINELOPS_"))}
        os.environ["SENTINELOPS_AUTH_DIR"] = str(root / "accounts")
        env.update(SENTINELOPS_DATABASE_URL=url, SENTINELOPS_AUTH_DIR=os.environ["SENTINELOPS_AUTH_DIR"],
                   GROQ_API_KEY="", SENTINELOPS_SMTP_HOST="", SENTINELOPS_ARCHIVE_LOGS="0")
        password = secrets.token_urlsafe(32)
        auth.initialize()
        auth.set_account("Bench", "analyst", password)
        subprocess.run(["bash", "scripts/kafka-local.sh", "setup"], cwd=root, env=env, check=True)
        with service(root, env, "broker", "bash", "scripts/kafka-local.sh", "start") as broker:
            wait_port(broker, 9092)
            for rate in RATES:
                result = trial(root, env, url, rate, password)
                results.append(result)
                (output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
                print(json.dumps(result), flush=True)
                if result["counts_verified_seconds"] > 70 or result["archive_confirmed_seconds"] > 90:
                    print("Stopping escalation due to catch-up time", flush=True)
                    break


if __name__ == "__main__":
    main()
