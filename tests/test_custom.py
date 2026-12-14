import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.auth_testing import signed_client
from backend.custom_engine import validate
from backend.reports import facts


class CustomTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for context in (patch.dict(os.environ, SENTINELOPS_DATABASE_URL="", SENTINELOPS_DATA_DIR=temp.name),
                        patch("backend.api.RULES_FILE", str(self.folder / "rules.json"))):
            context.start()
            self.addCleanup(context.stop)
        self.client = signed_client(self)
        self.log = self.folder / "logs.csv"
        self.log.write_text("user_id,location,timestamp,login_success\n"
                            "a,Delhi,2026-01-01 22:02:00,0\n"
                            "b,Delhi,2026-01-01 22:01:00,0\n"
                            "a,Delhi,2026-01-01 22:00:00,0\n"
                            "a,Delhi,2026-01-01 22:02:30,1\n"
                            "a,Mumbai,2026-01-01 22:03:00,1\n")
        self.rule = dict(name="Failures", enabled=True, kind="failures", severity="high", threshold=2, minutes=2)

    def alerts(self):
        return self.client.get("/api/custom-alerts").json

    def test_live_changes(self):
        result = self.client.post("/api/rules", json=self.rule)
        self.assertEqual(result.status_code, 201)
        url = "/api/rules/" + result.json["id"]
        self.assertEqual([r["user_id"] for r in self.alerts()], ["a"])
        self.assertEqual(self.client.post("/api/rules", json=self.rule).status_code, 400)
        self.client.put(url, json=dict(self.rule, minutes=1))
        self.assertEqual(self.alerts(), [])
        with self.log.open("a") as stream:
            stream.write("b,Delhi,2026-01-01 22:02:00,0\n")
        self.assertEqual(self.alerts()[0]["version"], 2)
        self.client.put(url, json=dict(self.rule, enabled=False))
        self.assertFalse(self.alerts())
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get("/api/rules").json, [])

    def test_signals(self):
        rules = [dict(kind="restricted", location="mUmBaI"), dict(kind="hours", start=20, end=6),
                 dict(kind="locations", threshold=2, minutes=1), dict(kind="recovery", threshold=2, minutes=3)]
        for r in rules:
            self.assertEqual(self.client.post("/api/rules", json=dict(
                r, name="Private " + r["kind"], severity="high", enabled=True)).status_code, 201)
        self.assertCountEqual([r["kind"] for r in self.alerts()],
                              ["restricted", "hours", "hours", "locations", "recovery"])
        self.assertTrue(all(a["login_success"] == 1 for a in self.alerts() if a["kind"] == "recovery"))
        item, = self.client.get("/api/incidents").json["items"]
        self.assertEqual(item["priority"], "high")
        self.assertNotIn("Private", str(facts(item)))
        self.assertEqual(len(facts(item)["evidence"]), 4)

    def test_invalid(self):
        for data in (dict(threshold=True), dict(minutes=0), dict(action="execute"), dict(kind="unknown")):
            with self.assertRaises(ValueError):
                validate(dict(self.rule, **data))
