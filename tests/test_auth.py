import unittest
from backend.api import app
from backend import auth
from tests.auth_testing import signed_client, PASSWORD


class AccessTests(unittest.TestCase):
    def test_anonymous(self):
        client = app.test_client()
        for url in ("/api/session", "/api/incidents", "/api/logs", "/api/rule1", "/api/rules"):
            self.assertEqual(client.get(url).status_code, 401)
        self.assertEqual(client.post("/api/login", json={}).status_code, 403)

    def test_viewer(self):
        client = signed_client(self, "viewer")
        self.assertEqual(client.get("/api/session").json["role"], "viewer")
        self.assertEqual(client.get("/api/rule1").status_code, 200)
        for path in ("rules", "notifications", "logs"):
            self.assertEqual(client.get("/api/" + path).status_code, 403)
        for path in ("rule1/explain", "incidents/a/case", "rules", "notifications"):
            self.assertEqual(client.post("/api/" + path, json={}).status_code, 403)
        self.assertEqual(client.post("/api/logout").status_code, 200)
        self.assertEqual(client.get("/api/session").status_code, 401)

    def test_analyst(self):
        client = signed_client(self, "analyst")
        self.assertEqual(client.get("/api/logs").status_code, 200)
        self.assertEqual(client.delete("/api/rules/example").status_code, 403)
        self.assertEqual(client.put("/api/notifications/example").status_code, 403)
        auth.set_account("Asha", "viewer", PASSWORD)
        self.assertEqual(client.get("/api/session").status_code, 401)

    def test_admin_and_expiration(self):
        client = signed_client(self)
        self.assertEqual(client.get("/api/rules").status_code, 200)
        self.assertEqual(client.get("/api/notifications").status_code, 200)
        with auth.database() as db:
            db.execute("UPDATE sessions SET expires=0")
        self.assertEqual(client.get("/api/session").status_code, 401)
        self.assertEqual(client.post("/api/login", json=dict(username="Asha", password="wrong")).status_code, 401)
        self.assertEqual(client.post("/api/login", headers={"Origin": "https://example.org"}).status_code, 403)

    def test_cli_bootstrap_and_disable(self):
        import os
        import runpy
        import sys
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        def command(*args):
            with patch.object(sys, "argv", ["auth.py", *args]), patch(
                "builtins.input", return_value="first-admin"
            ), patch("getpass.getpass", return_value=PASSWORD):
                try:
                    runpy.run_path(auth.__file__, run_name="__main__")
                except SystemExit as exc:
                    self.assertFalse(exc.code)

        with TemporaryDirectory() as tmp, patch.dict(os.environ, SENTINELOPS_AUTH_DIR=tmp):
            command("bootstrap")
            command("bootstrap")
            client = app.test_client()
            headers = {"Origin": "http://localhost:3000", "X-Sentinel": "1"}
            body = dict(username="first-admin", password=PASSWORD)
            result = client.post("/api/login", json=body, headers=headers)
            self.assertEqual(result.json["role"], "admin")
            self.assertIn("HttpOnly", result.headers["Set-Cookie"])
            self.assertIn("SameSite=Strict", result.headers["Set-Cookie"])
            self.assertEqual(result.headers["Access-Control-Allow-Credentials"], "true")
            command("disable", "first-admin")
            self.assertEqual(client.get("/api/session").status_code, 401)
            self.assertEqual(client.post("/api/login", json=body, headers=headers).status_code, 401)
