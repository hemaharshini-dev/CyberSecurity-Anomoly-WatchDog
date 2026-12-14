"""Local Kafka transport for synthetic SentinelOps login events."""
import json
import re
import time
from uuid import uuid4

from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient, NewTopic

from backend.log_generator import FIELDS

BROKER = "127.0.0.1:9092"


def validate_topic(topic):
    if not re.fullmatch(r"sentinel-login-[A-Za-z0-9_-]{1,100}", topic):
        raise ValueError("Expected a sentinel-login- topic with an alphanumeric run identifier")
    return topic


def create_topic(topic):
    validate_topic(topic)
    client = AdminClient({"bootstrap.servers": BROKER, "log_level": 0})
    request = NewTopic(topic, num_partitions=1, replication_factor=1,
                       config={"retention.ms": "86400000", "segment.ms": "3600000"})
    client.create_topics([request], request_timeout=60)[topic].result(timeout=65)
    wait_for_topic(topic)


def wait_for_topic(topic):
    validate_topic(topic)
    client = AdminClient({"bootstrap.servers": BROKER, "log_level": 0,
                          "allow.auto.create.topics": False})
    for _ in range(30):
        info = client.list_topics(topic, timeout=5).topics.get(topic)
        if info and not info.error and info.partitions and info.partitions[0].leader >= 0:
            return
        time.sleep(1)
    raise TimeoutError("Kafka topic has no leader")


def consumer_settings():
    # A fresh output directory needs the complete retained input, including replay.
    return {"bootstrap.servers": BROKER, "auto.offset.reset": "earliest",
            "group.id": "sentinel-" + uuid4().hex, "enable.auto.commit": "false",
            "allow.auto.create.topics": "false"}


def publish(topic, rows, count, interval, producer=None):
    validate_topic(topic)
    if producer is None:
        producer = Producer({"bootstrap.servers": BROKER, "enable.idempotence": True,
                             "acks": "all", "delivery.timeout.ms": 30000,
                             "allow.auto.create.topics": False})
    failures = []

    def delivered(error, message):
        if error is not None:
            failures.append(str(error))

    sent = 0
    try:
        while not count or sent < count:
            if sent and interval:
                time.sleep(interval)
            producer.poll(0)
            if failures:
                break
            event = dict(zip(FIELDS, next(rows), strict=True))
            message = json.dumps(event, allow_nan=False).encode()
            while True:
                try:
                    producer.produce(topic, key=event["event_id"].encode(), value=message,
                                     on_delivery=delivered)
                    break
                except BufferError:
                    producer.poll(0.2)
                    if failures:
                        raise RuntimeError(failures[0])
            sent += 1
    finally:
        remaining = producer.flush(35)
        if remaining or failures:
            detail = failures[0] if failures else "flush timed out"
            raise RuntimeError(f"Kafka delivery failed: {len(failures)} errors, {remaining} pending. {detail}")
    return sent


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Create a new local login topic")
    parser.add_argument("topic")
    parser.add_argument("--existing", action="store_true")
    args = parser.parse_args()
    (wait_for_topic if args.existing else create_topic)(args.topic)
