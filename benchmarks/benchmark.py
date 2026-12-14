"""Repeatable synthetic batch and authenticated dashboard benchmark."""
import argparse
from datetime import datetime, timezone
import json
from math import ceil
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

from backend.log_generator import events, generate
from backend.replay import replay


def percentile(samples, p):
    return sorted(samples)[ceil(len(samples) * p) - 1]


def trial(folder, engine, count, requests, client):
    from backend import api
    generate(folder / "logs.csv", events(datetime(2026, 12, 1, 9), 42), count, 0)
    os.environ["SENTINELOPS_DATA_DIR"] = str(folder)
    api.incident_snapshot.cache_clear()
    start = perf_counter()
    if engine == "pathway":
        subprocess.run([sys.executable, "-m", "backend.pipeline",
                        "--folder", str(folder), "--mode", "static"], check=True, timeout=300)
    else:
        replay(folder)
    duration = perf_counter() - start
    timings = []
    for _ in range(requests + 1):
        start = perf_counter()
        response = client.get("/api/incidents?view=overview&hours=168")
        elapsed = (perf_counter() - start) * 1000
        if response.status_code != 200:
            raise RuntimeError(f"Dashboard returned HTTP {response.status_code}")
        data = response.get_json()
        if data["outputs"] != 7 or not data["total"]:
            raise RuntimeError("Expected seven outputs and nonempty incidents")
        if timings and data != previous:
            raise RuntimeError("Dashboard changed during a fixed replay")
        previous = data
        timings.append(elapsed)
    return dict(incidents=data["total"], high=data["high"], accounts=data["accounts"],
                batch_seconds=round(duration, 5), events_per_second=round(count / duration, 1),
                cold_ms=round(timings[0], 3), warm_median_ms=round(median(timings[1:]), 3),
                warm_p95_ms=round(percentile(timings[1:], .95), 3))


def measure(args):
    started = process_time()
    results = {}
    reference = None
    with TemporaryDirectory() as tmp, patch.dict(os.environ, SENTINELOPS_DATABASE_URL="",
            SENTINELOPS_AUTH_DIR=tmp, SENTINELOPS_SOURCE="benchmark", GROQ_API_KEY=""):
        from backend import api
        from backend import auth
        rules = Path(tmp) / "rules.json"
        rules.write_text("[]")
        password = os.urandom(24).hex()
        auth.set_account("Bench", "viewer", password)
        client = api.app.test_client()
        client.environ_base["HTTP_X_SENTINEL"] = "1"
        login = client.post("/api/login", json=dict(username="Bench", password=password))
        if login.status_code != 200:
            raise RuntimeError("Benchmark login failed")
        with patch.object(api, "RULES_FILE", str(rules)):
            for engine in (["replay", "pathway"] if args.pathway else ["replay"]):
                samples = []
                for _ in range(args.trials):
                    with TemporaryDirectory(dir=tmp) as dataset:
                        sample = trial(Path(dataset), engine, args.events, args.requests, client)
                    signature = tuple(sample[k] for k in ("incidents", "high", "accounts"))
                    if reference is not None and signature != reference:
                        raise RuntimeError("Incident totals differ across runs or engines")
                    reference = signature
                    samples.append(sample)
                results[engine] = dict(trials=samples, medians={
                    key: median(row[key] for row in samples) for key in samples[0]})
    resources = dict(parent_cpu_seconds=round(process_time() - started, 3))
    if sys.platform == "linux":
        import resource
        resources["parent_peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if args.pathway:
            usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            resources.update(child_peak_rss_kib=usage.ru_maxrss,
                             child_cpu_seconds=round(usage.ru_utime + usage.ru_stime, 3))
    return dict(utc=datetime.now(timezone.utc).isoformat(), os=platform.system(),
                release=platform.release(), python=platform.python_version(), logical_cpus=os.cpu_count(),
                seed=42, events=args.events, warm_requests_per_trial=args.requests,
                resources=resources, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=2000)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--requests", type=int, default=50)
    parser.add_argument("--pathway", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.events < 500 or args.trials < 1 or args.requests < 20:
        parser.error("Use at least 500 events, 1 trial and 20 warm requests")
    result = json.dumps(measure(args), indent=2)
    print(result)
    if args.output:
        with args.output.open("x", encoding="utf8") as stream:
            print(result, file=stream)
