from tests.auth_testing import signed_client
from collections import Counter
import csv
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.api import read_csv_safe
from backend.detections import RULE_OUTPUTS
from backend.log_generator import events, generate, FIELDS
from backend.replay import HEADERS, detect, replay

START = datetime(2026, 12, 1, 9)


class SimulationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / "logs.csv"

    def sample(self):
        generate(self.path, events(START, 42), 500, 0)
        with self.path.open(newline="") as stream:
            return list(csv.DictReader(stream))

    def test_profiles_and_repeatability(self):
        rows = self.sample()
        self.assertEqual(len({r["event_id"] for r in rows}), 500)
        accounts = {r["user_id"] for r in rows}
        self.assertGreater(len(accounts), 1)
        self.assertTrue(accounts <= {f"user-{n:03}" for n in range(1, 81)})
        self.assertEqual([r["timestamp"] for r in rows], sorted(r["timestamp"] for r in rows))
        other = self.folder / "copy.csv"
        generate(other, events(START, 42), 500, 0)
        self.assertEqual(self.path.read_bytes(), other.read_bytes())
        self.path.write_text(",".join(FIELDS[:4]) + "\n")
        generate(self.path, events(START, 1), 1, 0)
        self.assertEqual(len(self.path.read_text().splitlines()[1].split(",")), 4)

    def test_boundaries_and_ties(self):
        def row(t, ok=0, city="Delhi", user="a"):
            return dict(zip(FIELDS, (user, city, "2026-12-01 " + t, ok)))
        rows = [row("09:00:00"), row("09:00:00"), row("09:05:00"),
                row("09:05:00", 1), row("09:05:01", 1, user="b"),
                row("09:59:59", 1, "USA"), row("10:00:00", 1, "USA"),
                row("18:00:00", 1), row("09:00:00", 1, user="b")]
        result = detect(reversed(rows))
        self.assertEqual([len(result[key]) for key in HEADERS], [3, 2, 3, 1, 1, 2, 6])
        self.assertEqual(max(r[-1] for r in result["rule6"]), 3599)
        rows[2] = row("09:05:01")
        self.assertFalse(detect(rows)["rule5"])

    def test_dashboard(self):
        self.sample()
        expected = replay(self.folder)
        with self.assertRaises(FileExistsError):
            replay(self.folder)
        with patch.dict(os.environ, SENTINELOPS_DATA_DIR=str(self.folder)):
            client = signed_client(self)
            self.assertEqual(len(client.get("/api/logs").json), 501)
            for name, rows in expected.items():
                self.assertTrue(rows, name)
                self.assertEqual(len(client.get("/api/" + name).json), len(rows))

    @unittest.skipUnless(sys.platform == "linux", "Linux Pathway runtime required")
    def test_pathway_matches_reference(self):
        expected = detect(self.sample())
        subprocess.run([sys.executable, "-m", "backend.pipeline",
                        "--folder", str(self.folder), "--mode", "static"], check=True, timeout=180)
        for key, rows in expected.items():
            frame = read_csv_safe(self.folder / RULE_OUTPUTS[key][0])
            actual = frame[list(HEADERS[key])].itertuples(index=False, name=None)
            def normalized(items):
                return Counter(tuple(round(v, 5) if isinstance(v, float) else v for v in r)
                               for r in items)
            self.assertEqual(normalized(actual), normalized(rows), key)
