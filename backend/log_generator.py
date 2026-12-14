"""Generate synthetic login events for a CSV file or a local Kafka topic."""
import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path
import random
import time
from uuid import uuid4

FIELDS = ("user_id", "location", "timestamp", "login_success", "event_id", "ip_address", "device_id")
SCENARIOS = ("normal", "burst", "recovery", "travel", "after-hours", "mixed")


def events(start, seed=None, scenario="mixed"):
    rng = random.Random(seed)
    run = f"{rng.getrandbits(64):016x}" if seed is not None else uuid4().hex
    now = start.replace(microsecond=0)
    index = 0
    while True:
        kind = rng.choices(SCENARIOS[:-1], [85, 5, 5, 3, 2])[0] if scenario == "mixed" else scenario
        account = rng.randint(1, 80)
        home = "Mumbai" if account % 2 else "Delhi"
        remote = rng.choice(["USA", "Russia"])
        if kind == "after-hours" and 9 <= now.hour < 18:
            now = now.replace(hour=rng.randint(19, 23))
        if kind in ("burst", "recovery"):
            sequence = [(home, 0)] * rng.randint(3, 5)
            if kind == "recovery":
                sequence.append((home, 1))
        elif kind == "travel":
            sequence = [(home, 1), (remote, 1)]
        else:
            sequence = [(home, int(kind == "after-hours" or rng.random() >= 0.04))]
        for offset, (city, success) in enumerate(sequence):
            if offset:
                now += timedelta(seconds=rng.randint(6, 40))
            index += 1
            network = "198.51.100" if city != home else "192.0.2"
            yield (f"user-{account:03}", city, now.isoformat(sep=" "), success,
                   f"{run}-{index}", f"{network}.{account}", f"device-{account}-{city}")
        now += timedelta(seconds=rng.randint(15, 120))


def generate(path, rows, count, interval):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", newline="", encoding="utf-8") as stream:
        stream.seek(0)
        header = next(csv.reader(stream), None)
        if header is not None and header not in (list(FIELDS), list(FIELDS[:4])):
            raise ValueError("Unrecognized login CSV header")
        if not header and path.name == "logs.csv" and path.parent.resolve() == Path.cwd():
            header = list(FIELDS[:4])
        width = len(header or FIELDS)
        stream.seek(0, 2)
        writer = csv.writer(stream)
        if not stream.tell():
            writer.writerow(FIELDS[:width])
        sent = 0
        while not count or sent < count:
            if sent and interval:
                time.sleep(interval)
            writer.writerow(next(rows)[:width])
            stream.flush()
            sent += 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("--output", type=Path, default=Path("logs.csv"))
    destination.add_argument("--kafka-topic")
    parser.add_argument("--scenario", choices=SCENARIOS, default="mixed")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--start", type=datetime.fromisoformat)
    parser.add_argument("--count", type=int, default=0, help="0 runs continuously")
    parser.add_argument("--interval", type=float, default=2, help="wall seconds between synthetic events")
    args = parser.parse_args()
    if args.count < 0 or args.interval < 0 or (not args.count and not args.interval):
        parser.error("Use nonnegative values and a finite count for zero delay")
    if args.start and args.start.tzinfo:
        parser.error("Use local timestamps without timezone offsets")
    if not args.kafka_topic and args.seed is not None and args.output.exists() and args.output.stat().st_size:
        parser.error("Seeded runs need a fresh output to avoid duplicate event IDs")
    rows = events(args.start or datetime.now(), args.seed, args.scenario)
    if args.kafka_topic:
        from backend.kafka_feed import publish
        publish(args.kafka_topic, rows, args.count, args.interval)
    else:
        generate(args.output, rows, args.count, args.interval)
