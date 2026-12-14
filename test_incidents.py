from auth_testing import signed_client
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from api import app
from correlation import correlate_alerts


def row(user="alice", minute="14"):
    return dict(user_id=user, timestamp=f"2026-12-01 09:{minute}:00")


class IncidentTests(unittest.TestCase):
    def test_separation(self):
        alerts = {"rule1": [row()], "rule3": [row()], "rule5": [row()],
                  "rule2": [row("bob"), row(minute="15")]}
        self.assertEqual(correlate_alerts(alerts), [])

    def test_success_time_and_weak_pair(self):
        pair = dict(row(), success_timestamp=row(minute="15")["timestamp"])
        alerts = {"rule1": [row(minute="15")], "fail_success": [pair]}
        self.assertEqual(correlate_alerts(alerts), [])
        alerts["rule5"] = [row(minute="15")]
        item, = correlate_alerts(alerts)
        self.assertEqual(item["priority"], "high")
        self.assertEqual(item["window"], "2026-12-01 09:15:00")
        alerts["rule5"].append(row(minute="16"))
        updated, = correlate_alerts(alerts)
        self.assertEqual(updated["id"], item["id"])
        self.assertEqual(updated["evidence"][0]["count"], 2)

    def test_api_paging_and_retraction(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, SENTINELOPS_DATA_DIR=folder):
            path = Path(folder)
            records = [f"user{i},2026-12-01 09:00:00" for i in range(21)]
            header = "user_id,timestamp,time,diff\n"
            for name in ("failed_logins.csv", "failed_rule2.csv"):
                (path / name).write_text(header + "".join(r + ",1,1\n" for r in records))
            client = signed_client(self)
            url = "/api/incidents"
            self.assertEqual(len(client.get(url).json["items"]), 20)
            overview = client.get(url + "?view=overview").json
            self.assertEqual(overview["accounts"], 21)
            self.assertEqual(overview["outputs"], 2)
            self.assertEqual(overview["buckets"][-1]["medium"], 21)
            self.assertEqual(len(overview["recent"]), 6)
            self.assertNotIn("row", overview["recent"][0]["timeline"][0])
            self.assertEqual(client.get(url + "?view=overview&hours=1").status_code, 400)
            self.assertEqual(len(client.get(url + "?page=2").json["items"]), 1)
            self.assertEqual(client.get(url + "?priority=high").json["total"], 0)
            self.assertEqual(client.get(url + "?page=0").status_code, 400)
            with (path / "failed_rule2.csv").open("a") as stream:
                stream.write(records[0] + ",2,-1\n")
            self.assertEqual(client.get(url).json["total"], 20)
            weekly = client.get(url + "?view=overview&hours=168").json
            self.assertEqual(weekly["total"], 20)
            self.assertEqual(len(weekly["buckets"]), 7)
            self.assertEqual(weekly["buckets"][-1]["start"], "2026-12-01T00:00:00")
