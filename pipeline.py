"""One CSV source, seven detection outputs, one Pathway runtime."""
import argparse
import csv
from pathlib import Path

import pathway as pw

from detections import RULE_OUTPUTS, seconds, distance_km
from log_generator import FIELDS
from log_schema import LogSchema, SimulatedLogSchema


@pw.udf
def distance(first: str, second: str) -> float:
    return distance_km(first, second)


def pairs(left, right, low, high):
    return left.interval_join(
        right, left.sec, right.sec, pw.temporal.interval(low, high),
        left.user_id == right.user_id,
    )


def build_graph(source):
    logs = source.with_columns(sec=pw.udf(seconds)(source.timestamp))
    failed = logs.filter(logs.login_success == 0)
    success = logs.filter(logs.login_success == 1)
    basic = failed.select(pw.this.user_id, pw.this.location, pw.this.timestamp)
    blocked = logs.filter((logs.location == "Russia") | (logs.location == "USA")).select(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success)
    counts = failed.groupby(failed.user_id).reduce(pw.this.user_id, fail_count=pw.reducers.count())
    frequent = counts.filter(counts.fail_count >= 3)
    repeat = failed.join(frequent, failed.user_id == frequent.user_id).select(
        failed.user_id, failed.location, failed.timestamp, failed.login_success, frequent.fail_count)
    day = success.sec % 86400
    outside = success.filter((day < 9 * 3600) | (day >= 18 * 3600)).select(
        pw.this.user_id, pw.this.location, pw.this.timestamp)

    # Anchor each inclusive five-minute window on an actual failure, as in rule5.py.
    anchors = failed.with_columns(anchor=failed.id)
    windows = pairs(anchors, failed.copy(), 0, 300).select(
        pw.left.user_id, pw.left.location, pw.left.timestamp, pw.left.login_success,
        pw.left.anchor)
    totals = windows.groupby(windows.anchor, windows.user_id, windows.location,
                             windows.timestamp, windows.login_success).reduce(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success,
        n=pw.reducers.count())
    hits = totals.filter(totals.n >= 3)
    bursts = hits.groupby(hits.user_id, hits.location, hits.timestamp, hits.login_success).reduce(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success)
    recovered = pairs(failed, success, 1, 300).select(
        pw.left.user_id, pw.left.location, pw.left.timestamp, success_timestamp=pw.right.timestamp)
    travel = pairs(logs, logs.copy(), 1, 3599).select(
        pw.left.user_id, location1=pw.left.location, timestamp1=pw.left.timestamp,
        location2=pw.right.location, timestamp2=pw.right.timestamp,
        distance_km=distance(pw.left.location, pw.right.location),
        time_diff_seconds=pw.right.sec - pw.left.sec)
    return {"rule1": basic, "rule2": blocked, "rule3": repeat, "rule4": outside,
            "rule5": bursts, "fail_success": recovered, "rule6": travel.filter(travel.distance_km > 3000)}


def run(folder, mode):
    path = folder / "logs.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        columns = tuple(next(csv.reader(stream), []))
    schema = {FIELDS: SimulatedLogSchema, FIELDS[:4]: LogSchema}.get(columns)
    if schema is None:
        raise ValueError("Unexpected logs.csv header")
    for filename, _ in RULE_OUTPUTS.values():
        if (folder / filename).exists():
            raise FileExistsError(f"Use a fresh directory to avoid mixing runs: {filename}")
    source = pw.io.csv.read(str(path), schema=schema, mode=mode)
    for name, table in build_graph(source).items():
        pw.io.csv.write(table, str(folder / RULE_OUTPUTS[name][0]))
    pw.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("simulation"))
    parser.add_argument("--mode", choices=["static", "streaming"], default="streaming")
    args = parser.parse_args()
    run(args.folder, args.mode)
