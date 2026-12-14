from tests.auth_testing import signed_client
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from backend import incident_store
from backend.api import app, persist_current
from backend.detections import RULE_OUTPUTS
from backend.log_generator import events, generate
from backend.replay import replay
from datetime import datetime


@unittest.skipUnless(os.getenv("SENTINELOPS_TEST_DATABASE_URL"), "Requires isolated PostgreSQL test URL")
class StoreTests(unittest.TestCase):
    def setUp(self):
        url = os.environ["SENTINELOPS_TEST_DATABASE_URL"]
        schema = "test_" + uuid4().hex
        env = patch.dict(os.environ, SENTINELOPS_DATABASE_URL=url, SENTINELOPS_SOURCE="one")
        env.start()
        self.addCleanup(env.stop)
        admin = psycopg.connect(url, autocommit=True)
        self.addCleanup(admin.close)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        original = incident_store.connect

        def isolated():
            db = original()
            db.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            db.commit()
            return db

        override = patch.object(incident_store, "connect", isolated)
        override.start()
        self.addCleanup(override.stop)
        incident_store.initialize()
        incident_store.initialize()

    @patch.dict(os.environ, SENTINELOPS_ARCHIVE_LOGS="1")
    def test_login_history(self):
        from backend import event_archive
        from backend import stream_state
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "logs.csv"
            line = b"alex,London,2026-12-01 09:00:00,1"
            path.write_bytes(b"user_id,location,timestamp,login_success\n" + (line + b"\n") * 100 + line)
            cursor, size = event_archive.sync(folder, "one")
            self.assertEqual(size, 100)
            with path.open("ab") as stream:
                stream.write(b"\n")
            self.assertEqual(event_archive.sync(folder, "one", cursor)[1], 1)
            event_archive.sync(folder, "one")
            stream_state.prepare(folder, "topic", 10)
            sink = stream_state.Sink(folder, "logs")
            sink.change("a", dict(user_id="alex", location="London", timestamp="2026-12-01 09:00:00",
                                  login_success=1, event_id="abc", device_id="d", ip_address="192.0.2.1"), 1, True)
            sink.commit(1)
            event_archive.sync(folder, "two")
            event_archive.sync(folder, "two")
        url = "/api/logs/history"
        self.assertEqual(signed_client(self, "viewer").get(url).status_code, 403)
        client = signed_client(self, "analyst")
        self.assertEqual(client.get(url + "?before=-1").status_code, 400)
        first = client.get(url + "?source=one&account=alex").json
        self.assertEqual(len(first["events"]), 100)
        last = client.get(url + "?source=one&before=" + first["next"]).json
        self.assertEqual(len(last["events"]), 1)
        self.assertIsNone(last["next"])
        self.assertEqual(client.get(url + "?account=other").json["events"], [])
        kafka = client.get(url + "?source=two").json["events"]
        self.assertEqual([e["event_id"] for e in kafka], ["abc"])
        with patch.dict(os.environ, SENTINELOPS_ARCHIVE_LOGS="0"):
            self.assertEqual(client.get(url).status_code, 503)

    def test_archive(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            generate(folder / "logs.csv", events(datetime(2026, 12, 1, 9), 42), 500, 0)
            replay(folder)
            version = persist_current(folder)
            self.assertTrue(version)
            client = signed_client(self)
            url = "/api/incidents?view=history"
            first = client.get(url).get_json()
            self.assertGreater(first["total"], 20)
            self.assertEqual(len(first["items"]), 20)
            persist_current(folder)
            self.assertEqual(first, client.get(url).get_json())
            os.environ["SENTINELOPS_SOURCE"] = "two"
            persist_current(folder)
            self.assertEqual(client.get(url).json["total"], 2 * first["total"])
            path = folder / RULE_OUTPUTS["rule1"][0]
            path.write_text("user_id,timestamp")
            self.assertIsNone(persist_current(folder))
            high = client.get(url + "&priority=high&page=2").json
            self.assertTrue(high["items"])
            self.assertTrue(all(i["priority"] == "high" for i in high["items"]))

    @patch.dict(os.environ, SENTINELOPS_ARCHIVE_LOGS="1", GROQ_API_KEY="")
    def test_run_to_review(self):
        import subprocess
        import sys
        from backend import event_archive
        with TemporaryDirectory() as tmp, patch.dict(os.environ, SENTINELOPS_DATA_DIR=tmp), \
                patch("backend.api.RULES_FILE", str(Path(tmp) / "rules.json")):
            folder = Path(tmp)
            (folder / "rules.json").write_text("[]")
            generate(folder / "logs.csv", events(datetime(2026, 12, 1, 9), 42), 500, 0)
            if sys.platform == "linux":
                subprocess.run([sys.executable, "-m", "backend.pipeline", "--mode", "static", "--folder", tmp],
                               timeout=180, check=True)
            else:
                replay(folder)
            self.assertTrue(persist_current(folder))
            self.assertEqual(event_archive.sync(folder, "one")[1], 500)
            client = signed_client(self, "analyst")
            overview = client.get("/api/incidents?view=overview&hours=168").json
            self.assertGreater(overview["total"], 0)
            self.assertEqual(overview["total"], client.get("/api/incidents?view=history").json["total"])
            self.assertEqual(sum(b["high"] + b["medium"] for b in overview["buckets"]), overview["total"])
            item = overview["recent"][0]
            self.assertEqual(item["source"], "one")
            raw = client.get("/api/logs/history", query_string=dict(source="one", account=item["user_id"]))
            self.assertTrue(raw.json["events"])
            root = "/api/incidents/" + item["id"]
            report = root + "/report?source=one&version=" + item["version"]
            saved = client.get(report).json
            self.assertEqual(saved["current"], item["version"])
            self.assertEqual(saved["facts"]["priority"], item["priority"])
            self.assertEqual(client.post(report).status_code, 503)
            self.assertEqual(client.get(report).json, saved)
            case = root + "/case?source=one"
            edit = dict(revision=0, status="Investigating", assignee="Asha")
            self.assertEqual(client.post(case, json=edit).status_code, 200)
            persist_current(folder)
            self.assertEqual(client.get(case).json["assignee"], "Asha")
            self.assertEqual(client.post(case, json=edit).status_code, 409)

    def test_withdrawal_and_reactivation(self):
        item = dict(id="a", priority="high", latest="2026-12-01 09:01:00", evidence=[{"count": 1}])
        def current():
            return incident_store.history("all", 1)["items"][0]
        incident_store.save_snapshot("one", [item])
        created = current()["created_at"]
        incident_store.save_snapshot("one", [])
        self.assertTrue(current()["withdrawn_at"])
        self.assertEqual(current()["evidence"], item["evidence"])
        item.update(priority="medium")
        incident_store.save_snapshot("one", [item])
        self.assertIsNone(current()["withdrawn_at"])
        self.assertEqual(current()["created_at"], created)
        self.assertEqual(current()["priority"], "medium")

    def test_case_workflow(self):
        item = dict(id="abc", priority="high", latest="2026-12-01 09:00:00")
        for source in ("one", "two"):
            incident_store.save_snapshot(source, [item])
        client = signed_client(self)
        url = "/api/incidents/abc/case?source="
        self.assertEqual(client.post(url + "one", json=dict(actor="Bob", revision=0, note="x")).status_code, 400)
        def save(revision, **changes):
            return client.post(url + "one", json=dict(revision=revision, **changes))
        self.assertEqual(client.get(url + "missing").status_code, 404)
        self.assertEqual(client.get(url + "one").json["status"], "Open")
        self.assertEqual(save(0, status="Closed").status_code, 400)
        self.assertEqual(save(0, note=" ").status_code, 400)
        self.assertEqual(save(0, note="a" * 4001).status_code, 400)
        self.assertEqual(save(0, status="Investigating", assignee="Sam").status_code, 200)
        self.assertEqual(save(0, assignee="Bob").status_code, 409)
        self.assertEqual(save(1, status="Resolved").status_code, 400)
        self.assertEqual(save(1, note="Checked login history").json["revision"], 2)
        incident_store.save_snapshot("one", [])
        incident_store.save_snapshot("one", [dict(item, priority="medium")])
        saved = incident_store.history("medium", 1)["items"][0]
        self.assertEqual((saved["assignee"], saved["status"]), ("Sam", "Investigating"))
        self.assertEqual(save(2, status="Resolved", note="Confirmed by user").status_code, 200)
        self.assertEqual(save(3, status="Closed", note="Reviewed").status_code, 200)
        reopened = save(4, status="Investigating", note="New evidence", assignee="").json
        self.assertEqual(reopened["revision"], 5)
        self.assertEqual(reopened["events"][0]["actor"], "Asha")
        self.assertEqual(reopened["events"][0]["previous_status"], "Closed")
        self.assertEqual(reopened["events"][0]["previous_assignee"], "Sam")
        self.assertEqual(reopened["events"][3]["note"], "Checked login history")
        self.assertEqual(client.get(url + "two").json["events"], [])
        self.assertEqual(client.get(url + "one").json, reopened)

    @patch.dict(os.environ, GROQ_API_KEY="test-key")
    @patch("groq.Groq")
    def test_reports(self, groq):
        import json
        from backend.api import auto_reports
        item = dict(id="case1", user_id="secret-user", latest="2026-12-01 09:10:00",
                    priority="high", window="2026-12-01 09:00:00", evidence=[
                        dict(rule="rule6", count=2, latest="2026-12-01 09:10:00",
                             row=dict(location1="private-city", distance_km=4567.4, time_diff_seconds=200))])
        def save():
            incident_store.save_snapshot("one", [item])
        save()
        save()
        with incident_store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sentinel_reports").fetchone()[0], 1)
        url = "/api/incidents/case1/report?source=one"
        viewer = signed_client(self, "viewer")
        report = viewer.get(url).json
        version = report["version"]
        post = url + "&version=" + version
        self.assertEqual(viewer.post(post).status_code, 403)
        groq.assert_not_called()
        analyst = signed_client(self, "analyst")
        create = groq.return_value.__enter__.return_value.chat.completions.create
        answer = create.return_value.choices.__getitem__.return_value.message
        from types import SimpleNamespace
        answer.tool_calls = [SimpleNamespace(function=SimpleNamespace(
            name="review_evidence", arguments='{"checks":["inspect_travel"]}'))]
        def response(rule):
            return json.dumps({k: dict(text="Example", refs=[rule]) for k in ("risk", "benign", "check")})
        answer.content = response("rule1")
        self.assertEqual(analyst.post(post).status_code, 503)
        self.assertIsNone(analyst.get(url).json["analysis"])
        answer.content = response("rule6")
        result = analyst.post(post).json
        self.assertEqual(result["requested_by"], "Asha")
        self.assertEqual(result["analysis"]["risk"]["refs"], ["rule6"])
        self.assertEqual(result["analysis"]["tools"][0]["data"]["rule6"]["distance_km"], 4567)
        prompt = str(create.call_args_list)
        for private in ("secret-user", "private-city", "2026-12-01", "Asha"):
            self.assertNotIn(private, prompt)
        self.assertIn("4567", prompt)
        self.assertEqual(analyst.post(post).json, result)
        self.assertEqual(create.call_count, 4)
        item["evidence"][0]["count"] += 1
        save()
        self.assertEqual(analyst.post(post).status_code, 409)
        self.assertIsNone(analyst.get(url).json["analysis"])
        self.assertEqual(analyst.get(post).json["analysis"], result["analysis"])
        self.assertEqual(len(analyst.get(url).json["versions"]), 2)
        with patch("backend.api.time.sleep"):
            auto_reports(1)
        self.assertEqual(analyst.get(url).json["requested_by"], "system:auto")
        item["evidence"][0]["count"] += 1
        save()
        pending = url + "&version=" + analyst.get(url).json["version"]
        def change_during_analysis(**kwargs):
            item["evidence"][0]["count"] += 1
            save()
            return create.return_value
        create.side_effect = change_during_analysis
        self.assertEqual(analyst.post(pending).status_code, 409)
        self.assertIsNone(analyst.get(pending).json["analysis"])
        self.assertIsNone(analyst.get(url).json["analysis"])
        incident_store.save_snapshot("one", [])
        self.assertEqual(analyst.post(post).status_code, 409)
        self.assertTrue(analyst.get(url).json["withdrawn"])

    def test_remediation_approval(self):
        from backend import auth
        from tests.auth_testing import PASSWORD
        item = dict(id="req", priority="high", latest="2026-12-01 10:01:00")
        incident_store.save_snapshot("one", [item])
        proposer = signed_client(self, "admin")
        def login(name, role):
            auth.set_account(name, role, PASSWORD)
            client = app.test_client()
            client.environ_base["HTTP_X_SENTINEL"] = "1"
            self.assertEqual(client.post("/api/login", json=dict(username=name, password=PASSWORD)).status_code, 200)
            return client
        reviewer = login("Robin", "admin")
        analyst = login("Alex", "analyst")
        viewer = login("Lee", "viewer")
        url = "/api/incidents/req/case?source=one"
        queue = "/api/incidents?view=history&pending=1"
        case = proposer.post(url, json=dict(revision=0, status="Investigating")).json
        def send(client, case, operation, note="Reviewed source logs"):
            review = dict(operation=operation, evidence=case["evidence"])
            if operation == "propose":
                review["action"] = case["actions"][0]
            else:
                review["request_id"] = case["remediation"]["request_id"]
            return client.post(url, json=dict(revision=case["revision"], note=note, review=review))
        self.assertEqual(send(viewer, case, "propose").status_code, 403)
        self.assertEqual(send(proposer, case, "propose", "").status_code, 400)
        pending = send(proposer, case, "propose").json
        self.assertEqual(pending["remediation"]["state"], "Pending")
        self.assertEqual(reviewer.get(queue).json["total"], 1)
        self.assertEqual(reviewer.get(queue + "&priority=medium").json["total"], 0)
        self.assertEqual(reviewer.get(queue + "&priority=high").json["total"], 1)
        self.assertEqual(send(proposer, pending, "approve").status_code, 403)
        self.assertEqual(send(analyst, pending, "reject").status_code, 403)
        self.assertEqual(send(reviewer, pending, "cancel").status_code, 403)
        self.assertEqual(send(analyst, pending, "propose").status_code, 409)
        self.assertEqual(proposer.post(url, json=dict(revision=2, status="Resolved", note="done")).status_code, 400)
        approved = send(reviewer, pending, "approve").json
        self.assertEqual(approved["remediation"]["state"], "Approved")
        self.assertEqual(approved["events"][0]["actor"], "Robin")
        self.assertEqual(approved["status"], "Investigating")
        self.assertEqual(send(reviewer, pending, "reject").status_code, 409)
        self.assertEqual(proposer.get(queue).json["total"], 0)
        pending = send(analyst, approved, "propose").json
        rejected = send(reviewer, pending, "reject").json
        self.assertEqual(rejected["remediation"]["state"], "Rejected")
        pending = send(analyst, rejected, "propose").json
        cancelled = send(analyst, pending, "cancel").json
        self.assertEqual(cancelled["remediation"]["state"], "Cancelled")
        pending = send(analyst, cancelled, "propose").json
        incident_store.save_snapshot("one", [dict(item, priority="medium")])
        self.assertEqual(send(reviewer, pending, "approve").status_code, 409)
        refreshed = reviewer.get(url).json
        self.assertIsNone(refreshed["remediation"])
        self.assertEqual(refreshed["events"][0]["remediation"]["state"], "Pending")
        pending = send(analyst, refreshed, "propose").json
        incident_store.save_snapshot("one", [])
        self.assertEqual(send(reviewer, pending, "approve").status_code, 409)
        self.assertEqual(proposer.get(queue).json["total"], 0)

    def test_custom_policies(self):
        admin = signed_client(self)
        with TemporaryDirectory() as folder, patch.dict(os.environ, SENTINELOPS_DATA_DIR=folder):
            path = Path(folder)
            generate(path / "logs.csv", events(datetime(2026, 12, 1, 9), 42), 500, 0)
            replay(path)
            old = persist_current(path)
            rule = dict(name="Review USA", kind="restricted", location="USA", enabled=True, severity="high")
            result = admin.post("/api/rules", json=rule)
            self.assertEqual(result.status_code, 201)
            self.assertEqual(admin.get("/api/rules").json, [result.json])
            self.assertTrue(admin.get("/api/custom-alerts").json)
            new = persist_current(path, old)
            self.assertNotEqual(old, new)
            with incident_store.connect() as db:
                self.assertTrue(db.execute("SELECT 1 FROM sentinel_incidents WHERE payload::text LIKE '%Review USA%'").fetchone())
            self.assertEqual(admin.delete("/api/rules/" + result.json["id"]).status_code, 204)
            self.assertFalse(admin.get("/api/custom-alerts").json)
            self.assertNotEqual(new, persist_current(path, new))
