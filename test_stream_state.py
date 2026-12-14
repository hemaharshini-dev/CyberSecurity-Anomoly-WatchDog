from collections import Counter
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

import api
import custom_engine
import stream_state as state
from auth_testing import signed_client
from detections import RULE_OUTPUTS
from log_generator import events, FIELDS, generate
from replay import detect, HEADERS


class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        env = patch.dict(os.environ, SENTINELOPS_DATA_DIR=tmp.name, SENTINELOPS_DATABASE_URL="")
        env.start()
        self.addCleanup(env.stop)
        self.log = self.folder / "logs.csv"
        self.start = datetime(2026, 12, 1, 9)

    def test_replay_and_changes(self):
        state.prepare(self.folder, "sentinel-login-example", 120)
        sink = state.Sink(self.folder, "rule1")
        row = dict(user_id="a", timestamp="2026-12-01 09:00:00", location="Delhi")
        for key in (1, 2):
            sink.change(key, row, 1, True)
        self.assertEqual(state.read(self.folder, "rule1"), [])
        sink.commit(1)
        version = state.versions(self.folder)
        restarted = state.Sink(self.folder, "rule1")
        restarted.change(1, row, 1, True)
        restarted.finish()
        self.assertEqual(state.versions(self.folder), version)
        self.assertEqual(state.read(self.folder, "rule1"), [row, row])
        updated = dict(row, location="Mumbai")
        restarted.change(1, updated, 2, True)
        restarted.change(1, row, 2, False)
        restarted.change(2, row, 2, False)
        restarted.commit(2)
        self.assertEqual(state.read(self.folder, "rule1"), [updated])

    def test_restart_guards(self):
        generate(self.log, events(self.start, 42), 1, 0)
        state.prepare(self.folder, None, 120)
        with self.assertRaises(FileExistsError):
            state.prepare(self.folder, None, 120)
        with self.assertRaises(ValueError):
            state.restart_info(self.folder)
        (self.folder / "checkpoints" / "fixture").write_text("fixture")
        self.assertEqual(state.restart_info(self.folder), ("csv", 120, "2026-12-01T09:00:01"))
        for topic, late in ((None, 0), ("sentinel-login-other", 120)):
            with self.assertRaises(ValueError):
                state.prepare(self.folder, topic, late, True)
        with self.log.open("a") as stream:
            stream.write("partial")
        with self.assertRaises(ValueError):
            state.restart_info(self.folder)

    def test_materialized_api_matches_reference(self):
        state.prepare(self.folder, "sentinel-login-test", 120)
        simulated = events(self.start, 42)
        rows = [dict(zip(FIELDS, next(simulated))) for _ in range(500)]
        expected = detect(rows)
        raw = state.Sink(self.folder, "logs")
        for row in rows:
            raw.change(row["event_id"], row, 1, True)
        raw.finish()
        for rule, results in expected.items():
            sink = state.Sink(self.folder, rule)
            for i, result in enumerate(results):
                data = dict(zip(HEADERS[rule], result))
                if rule == "rule3":
                    data = {key: data[key] for key in ("user_id", "fail_count")}
                    i = data["user_id"]
                sink.change(i, data, 1, True)
            sink.finish()
        with state.connection(self.folder) as db:
            count = db.execute("SELECT count(*) FROM results WHERE name='rule3'").fetchone()[0]
            self.assertEqual(count, len({r[0] for r in expected["rule3"]}))
        client = signed_client(self)
        for rule, results in expected.items():
            items = client.get("/api/" + rule).json
            self.assertCountEqual([tuple(row[k] for k in HEADERS[rule]) for row in items], results)
        self.assertEqual(len(client.get("/api/logs").json), 501)
        self.assertEqual(client.get("/api/incidents").json["missing"], [])
        self.assertEqual(client.get("/api/incidents").json["total"], 36)
        policy_file = self.folder / "rules.json"
        custom_engine.policies(policy_file, "POST", data=dict(kind="restricted", location="USA",
                               name="Test USA", enabled=True, severity="high"))
        with patch.object(api, "RULES_FILE", policy_file):
            self.assertEqual(len(client.get("/api/custom-alerts").json), 5)
        with patch("incident_store.save_snapshot") as save:
            previous = api.persist_current(self.folder)
            self.assertEqual(api.persist_current(self.folder, previous), previous)
            save.assert_called_once()

    @unittest.skipUnless(sys.platform == "linux", "Linux Pathway runtime required")
    def test_live_restart(self):
        import csv
        generate(self.log, events(self.start, 42), 500, 0)
        script = str(Path(__file__).with_name("pipeline.py"))
        for restart in (False, True):
            if restart:
                generate(self.log, events(datetime(2027, 1, 1), 43, "recovery"), 7, 0)
            with self.log.open(newline="") as stream:
                expected = detect(csv.DictReader(stream))
            cmd = [sys.executable, script, "--folder", str(self.folder)]
            process = subprocess.Popen(cmd + (["--resume"] if restart else []))
            try:
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    self.assertIsNone(process.poll(), "Pathway exited before producing results")
                    if (self.folder / state.DB).exists() and all(
                        len(state.read(self.folder, name)) == len(rows) for name, rows in expected.items()
                    ):
                        break
                    time.sleep(0.5)
                else:
                    self.fail("Timed out waiting for live outputs")
                time.sleep(7)
                self.assertIsNone(process.poll())
                for name, rows in expected.items():
                    def normalized(values):
                        return Counter(tuple(round(x, 5) if isinstance(x, float) else x for x in r)
                                       for r in values)
                    actual = state.read(self.folder, name)
                    self.assertEqual(normalized(tuple(r[k] for k in HEADERS[name]) for r in actual),
                                     normalized(rows), name)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
