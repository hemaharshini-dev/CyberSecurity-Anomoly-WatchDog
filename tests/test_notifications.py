from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from backend import api
from backend import notifications as notices
from tests.auth_testing import signed_client

ITEM = dict(id="incident1", user_id="alice", latest="2026-12-14 10:00:00",
            signals=["Failures", "After hours"], priority="high")
ROUTE = dict(id="route1", type="Email", recipient="test@example.test", enabled=True,
             message_template="{priority} {incident_id} {timestamp}", priority="high")


class Notifications(TestCase):
    def setUp(self):
        self.client = signed_client(self, "viewer")
        notices.initialize()
        env = patch.dict("os.environ", SENTINELOPS_SMTP_HOST="127.0.0.1",
                         SENTINELOPS_SMTP_FROM="test@example.test", SENTINELOPS_SMTP_USER="",
                         SENTINELOPS_SMTP_PORT="1025")
        env.start()
        self.addCleanup(env.stop)

    def test_inbox_and_stream(self):
        self.assertEqual(self.client.get("/api/notifications/status").status_code, 403)
        response = self.client.get("/api/inbox/stream", buffered=False)
        try:
            stream = iter(response.response)
            self.assertIn(b"refresh", next(stream))
            notices.publish("run", [dict(ITEM, priority="medium")], [ROUTE])
            self.assertIn(b"refresh", next(stream))
        finally:
            response.close()
        self.assertEqual(notices.delivery_history(), [])
        self.assertEqual(notices.publish("run", [ITEM], [ROUTE]), 1)
        self.assertEqual(notices.publish("run", [ITEM], [ROUTE]), 0)
        self.assertEqual(self.client.get("/api/inbox").json["unread"], 2)
        self.client.post("/api/inbox/read", json={"id": 1})
        self.assertEqual(self.client.get("/api/inbox").json["unread"], 1)
        self.assertEqual(notices.inbox("second")["unread"], 2)
        notices.publish("second", [ITEM], [])
        self.client.post("/api/inbox/read", json={"id": 2, "through": True})
        self.assertEqual(self.client.get("/api/inbox").json["unread"], 1)
        self.assertEqual(notices.publish("second", [dict(ITEM, priority="medium")], []), 0)

    @patch("backend.notifications.smtplib.SMTP")
    def test_retry_and_cancellation(self, smtp):
        notices.publish("old", [ITEM], [ROUTE], baseline=True)
        self.assertFalse(notices.deliver_one([ROUTE]))
        notices.publish("run", [ITEM], [ROUTE])
        send = smtp.return_value.__enter__.return_value.send_message
        send.side_effect = [OSError("offline"), None]
        self.assertTrue(notices.deliver_one([ROUTE]))
        self.assertEqual(notices.delivery_history()[0]["state"], "retry")
        self.assertFalse(notices.deliver_one([ROUTE]))
        with patch("backend.notifications.time.time", return_value=5000000000):
            self.assertTrue(notices.deliver_one([ROUTE]))
        self.assertEqual(notices.delivery_history()[0]["state"], "sent")
        self.assertIn("high incident1", send.call_args.args[0].get_content())
        notices.publish("other", [ITEM], [ROUTE])
        notices.deliver_one([dict(ROUTE, enabled=False)])
        self.assertEqual(notices.delivery_history()[0]["state"], "cancelled")
        self.assertEqual(send.call_count, 2)

    def test_config_and_pagination(self):
        admin = signed_client(self)
        notices.initialize()
        with TemporaryDirectory() as tmp, patch.object(api, "NOTIFICATIONS_FILE", Path(tmp)/"routes.json"):
            url = "/api/notifications"
            self.assertEqual(admin.post(url, json=dict(ROUTE, recipient="invalid")).status_code, 400)
            created = admin.post(url, json=ROUTE)
            self.assertEqual(created.status_code, 201)
            self.assertEqual(admin.post(url, json=ROUTE).status_code, 400)
            self.assertEqual(admin.delete(url + "/" + created.json["id"]).status_code, 204)
            self.assertEqual(admin.get(url).json, [])
        notices.publish("run", [dict(ITEM, id=str(i)) for i in range(32)], [])
        first = admin.get("/api/inbox").json
        self.assertTrue(first["more"])
        self.assertEqual(len(notices.inbox("Asha", first["items"][-1]["id"])["items"]), 2)

    def test_scan_real_snapshot(self):
        from datetime import datetime
        from backend.log_generator import events, generate
        from backend.replay import replay
        with TemporaryDirectory() as tmp, patch.dict("os.environ", SENTINELOPS_DATABASE_URL=""):
            folder = Path(tmp)
            generate(folder / "logs.csv", events(datetime(2026, 12, 1, 9), 42), 500, 0)
            replay(folder)
            with patch("backend.notifications.time.sleep", side_effect=StopIteration), self.assertRaises(StopIteration):
                notices.scan_loop(folder, "replay", api.notification_key, api.incident_snapshot, lambda: [ROUTE])
            self.assertEqual(notices.inbox("Asha")["unread"], 36)
            self.assertFalse(notices.delivery_history())
