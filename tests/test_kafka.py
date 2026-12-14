from collections import Counter
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock
from uuid import uuid4

from confluent_kafka import Consumer, Producer, TopicPartition, OFFSET_BEGINNING

from backend.detections import RULE_OUTPUTS
from backend.kafka_feed import consumer_settings, create_topic, publish
from backend.log_generator import FIELDS, events
from backend.replay import HEADERS, detect


def sample():
    return events(datetime(2026, 12, 1, 9), 42)


class KafkaTests(unittest.TestCase):
    def test_mock_roundtrip(self):
        topic = "sentinel-login-test"
        broker = Producer({"test.mock.num.brokers": 1, "log_level": 0})
        # The mock broker creates a topic on the first explicit metadata request.
        metadata = broker.list_topics(topic, timeout=10)
        self.assertTrue(metadata.topics[topic].partitions)
        address = next(iter(metadata.brokers.values()))
        endpoint = f"{address.host}:{address.port}"
        from unittest.mock import patch
        with patch("backend.kafka_feed.BROKER", endpoint):
            self.assertEqual(publish(topic, sample(), 500, 0), 500)
            client = Consumer(consumer_settings())
        received = {}
        try:
            partitions = client.list_topics(topic, timeout=10).topics[topic].partitions
            client.assign([TopicPartition(topic, p, OFFSET_BEGINNING) for p in partitions])
            end = time.monotonic() + 20
            while len(received) < 500 and time.monotonic() < end:
                msg = client.poll(1)
                if msg is None:
                    continue
                self.assertIsNone(msg.error())
                event = json.loads(msg.value())
                self.assertEqual(msg.key().decode(), event["event_id"])
                self.assertNotIn(event["event_id"], received)
                received[event["event_id"]] = event
        finally:
            client.close()
        self.assertEqual(len(received), 500)
        rows = sample()
        for _ in range(500):
            expected = dict(zip(FIELDS, next(rows)))
            self.assertEqual(received[expected["event_id"]], expected)

    def test_errors_and_replay_settings(self):
        with self.assertRaises(ValueError):
            publish("unrelated", sample(), 1, 0)
        producer = Mock()
        producer.flush.return_value = 0
        producer.produce.side_effect = lambda *args, **kwargs: kwargs["on_delivery"]("failed", None)
        with self.assertRaises(RuntimeError):
            publish("sentinel-login-test", sample(), 1, 0, producer)
        settings = consumer_settings()
        self.assertEqual(settings["auto.offset.reset"], "earliest")
        self.assertNotEqual(settings["group.id"], consumer_settings()["group.id"])

    @unittest.skipUnless(os.getenv("SENTINELOPS_KAFKA_TEST") == "1", "Run bash sentinel.sh kafka-check")
    def test_broker_and_pathway(self):
        from backend.api import read_csv_safe
        topic = "sentinel-login-check-" + uuid4().hex
        create_topic(topic)
        publish(topic, sample(), 500, 0)
        generator = sample()
        events_sent = [dict(zip(FIELDS, next(generator))) for _ in range(500)]
        expected = detect(events_sent)

        def normalized(rows):
            return Counter(tuple(round(v, 5) if isinstance(v, float) else v for v in r) for r in rows)

        for attempt in range(2):
            with self.subTest(attempt=attempt), TemporaryDirectory() as tmp:
                folder = Path(tmp)
                subprocess.run([sys.executable, "-m", "backend.pipeline",
                                "--folder", tmp, "--mode", "static", "--kafka-topic", topic],
                               timeout=180, check=True)
                with (folder / "logs.csv").open(newline="", encoding="utf8") as stream:
                    actual = list(csv.DictReader(stream))
                self.assertCountEqual([r["event_id"] for r in actual], [r["event_id"] for r in events_sent])
                for rule, rows in expected.items():
                    frame = read_csv_safe(folder / RULE_OUTPUTS[rule][0])
                    values = frame[list(HEADERS[rule])].itertuples(index=False, name=None)
                    self.assertEqual(normalized(values), normalized(rows), rule)
