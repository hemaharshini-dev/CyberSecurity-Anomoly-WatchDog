"""Run all seven detections over a local Kafka topic or CSV source."""
import argparse
import csv
from contextlib import contextmanager
from pathlib import Path

import pathway as pw
from backend import stream_state

from backend.detections import RULE_OUTPUTS, seconds, distance_km
from backend.log_generator import FIELDS
from backend.log_schema import LogSchema, SimulatedLogSchema


@pw.udf
def distance(first: str, second: str) -> float:
    return distance_km(first, second)


def pairs(left, right, low, high, lateness):
    # Preserve the whole matching horizon plus the configured late-arrival margin.
    options = {}
    if lateness is not None:
        options["behavior"] = pw.temporal.common_behavior(
            cutoff=high + lateness + 1, keep_results=True)
    return left.interval_join(
        right, left.sec, right.sec, pw.temporal.interval(low, high),
        left.user_id == right.user_id, **options,
    )


def build_graph(source, lateness=None):
    logs = source.select(source.user_id, source.location, source.timestamp, source.login_success,
                         sec=pw.udf(seconds)(source.timestamp))
    failed = logs.filter(logs.login_success == 0)
    success = logs.filter(logs.login_success == 1)
    basic = failed.select(pw.this.user_id, pw.this.location, pw.this.timestamp)
    blocked = logs.filter((logs.location == "Russia") | (logs.location == "USA")).select(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success)
    counts = failed.groupby(failed.user_id).reduce(pw.this.user_id, fail_count=pw.reducers.count())
    frequent = counts.filter(counts.fail_count >= 3)
    repeat = frequent
    if lateness is None:
        repeat = failed.join(frequent, failed.user_id == frequent.user_id).select(
            failed.user_id, failed.location, failed.timestamp, failed.login_success, frequent.fail_count)
    day = success.sec % 86400
    outside = success.filter((day < 9 * 3600) | (day >= 18 * 3600)).select(
        pw.this.user_id, pw.this.location, pw.this.timestamp)

    # Anchor each inclusive five-minute window on an actual failure.
    anchors = failed.with_columns(anchor=failed.id)
    windows = pairs(anchors, failed.copy(), 0, 300, lateness).select(
        pw.left.user_id, pw.left.location, pw.left.timestamp, pw.left.login_success,
        pw.left.anchor)
    totals = windows.groupby(windows.anchor, windows.user_id, windows.location,
                             windows.timestamp, windows.login_success).reduce(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success,
        n=pw.reducers.count())
    hits = totals.filter(totals.n >= 3)
    bursts = hits.groupby(hits.user_id, hits.location, hits.timestamp, hits.login_success).reduce(
        pw.this.user_id, pw.this.location, pw.this.timestamp, pw.this.login_success)
    recovered = pairs(failed, success, 1, 300, lateness).select(
        pw.left.user_id, pw.left.location, pw.left.timestamp, success_timestamp=pw.right.timestamp)
    travel = pairs(logs, logs.copy(), 1, 3599, lateness).select(
        pw.left.user_id, location1=pw.left.location, timestamp1=pw.left.timestamp,
        location2=pw.right.location, timestamp2=pw.right.timestamp,
        distance_km=distance(pw.left.location, pw.right.location),
        time_diff_seconds=pw.right.sec - pw.left.sec)
    return {"rule1": basic, "rule2": blocked, "rule3": repeat, "rule4": outside,
            "rule5": bursts, "fail_success": recovered, "rule6": travel.filter(travel.distance_km > 3000)}


def csv_source(path, mode):
    with path.open(newline="", encoding="utf-8") as stream:
        columns = tuple(next(csv.reader(stream), []))
    schema = {FIELDS: SimulatedLogSchema, FIELDS[:4]: LogSchema}.get(columns)
    if schema is None:
        raise ValueError("Unexpected logs.csv header")
    return pw.io.csv.read(str(path), schema=schema, mode=mode, name="sentinel-csv")


@contextmanager
def writer_lock(folder):
    import fcntl
    with (folder / ".pipeline.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A pipeline is already writing to this run") from None
        yield


def run(folder, mode, topic=None, resume=False, lateness=120):
    folder.mkdir(parents=True, exist_ok=True)
    with writer_lock(folder):
        run_locked(folder.resolve(), mode, topic, resume, lateness)


def run_locked(folder, mode, topic, resume, lateness):
    live = mode == "streaming"
    if not 0 <= lateness <= 86400:
        raise ValueError("Lateness must be between 0 and 86400 seconds")
    if not live and (resume or (folder / stream_state.DB).exists()):
        raise ValueError("Static replay requires a fresh output directory")
    if resume:
        saved = stream_state.metadata(folder)
        topic = topic or saved["topic"]
    path = folder / "logs.csv"
    for filename, _ in RULE_OUTPUTS.values():
        if (folder / filename).exists():
            raise FileExistsError(f"Use a fresh directory to avoid mixing runs: {filename}")
    if topic:
        from backend.kafka_feed import consumer_settings, validate_topic
        if path.exists():
            raise FileExistsError("Kafka output requires a fresh directory without logs.csv")
        source = pw.io.kafka.read(consumer_settings(), topic=validate_topic(topic),
                                  format="json", schema=SimulatedLogSchema,
                                  mode=mode, parallel_readers=1, name="sentinel-kafka")
        if not live:
            pw.io.csv.write(source, str(path))
    else:
        source = csv_source(path, mode)
    outputs = build_graph(source, lateness if live else None)
    if not live:
        for name, table in outputs.items():
            pw.io.csv.write(table, str(folder / RULE_OUTPUTS[name][0]))
        pw.run()
        return
    stream_state.prepare(folder, topic, lateness, resume)
    if topic:
        outputs["logs"] = source
    for name, table in outputs.items():
        sink = stream_state.Sink(folder, name)
        pw.io.subscribe(table, sink.change, on_time_end=sink.commit, on_end=sink.finish,
                        name="sentinel-" + name)
    backend = pw.persistence.Backend.filesystem(str(folder / "checkpoints"))
    config = pw.persistence.Config(backend, snapshot_interval_ms=5000)
    pw.run(persistence_config=config)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("simulation"))
    parser.add_argument("--kafka-topic")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--lateness", type=int, default=120, help="Live event-time margin in seconds")
    parser.add_argument("--mode", choices=["static", "streaming"], default="streaming")
    args = parser.parse_args()
    run(args.folder, args.mode, args.kafka_topic, args.resume, args.lateness)
