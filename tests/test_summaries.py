from tests.auth_testing import signed_client
import os
import unittest
import pandas as pd
from unittest.mock import patch

from backend.api import explain_count


@patch.dict(os.environ, GROQ_API_KEY="test-key")
@patch("groq.Groq")
class SummaryTests(unittest.TestCase):
    def setUp(self):
        explain_count.cache_clear()
        self.addCleanup(explain_count.cache_clear)
        self.client = signed_client(self)

    @patch("backend.api.read_csv_safe", return_value=pd.DataFrame([{"user_id": "private-user", "location": "private-location"}]))
    def test_summary_only_on_click_and_cached(self, read, groq):
        create = groq.return_value.__enter__.return_value.chat.completions.create
        create.return_value.choices.__getitem__.return_value.message.content = "Check sign-in history."
        self.client.get("/api/rule1")
        groq.assert_not_called()
        for _ in range(2):
            response = self.client.post("/api/rule1/explain", headers={"Origin": "http://localhost:3000"})
            self.assertEqual(response.json, dict(count=1, summary="Check sign-in history.", source="Groq"))
        create.assert_called_once()
        self.assertNotIn("private-", str(create.call_args))
        self.assertIn("Matching rows: 1", str(create.call_args))

    @patch("backend.api.read_csv_safe", return_value=pd.DataFrame([{}]))
    def test_provider_failure(self, read, groq):
        groq.side_effect = TimeoutError("secret-value")
        result = self.client.post("/api/rule3/explain")
        self.assertEqual(result.json["source"], "local")
        self.assertNotIn(b"secret-value", result.data)
        self.assertEqual(self.client.get("/api/rule3").status_code, 200)

    @patch("backend.api.read_csv_safe", return_value=[])
    def test_skip_unnecessary_calls(self, read, groq):
        post = self.client.post
        self.assertEqual(post("/api/rule6/explain").json["count"], 0)
        self.assertEqual(post("/api/unknown/explain").status_code, 404)
        self.assertEqual(post("/api/rule1/explain", headers={"Origin": "https://example.org"}).status_code, 403)
        read.return_value = [{}]
        with patch.dict(os.environ, GROQ_API_KEY=""):
            self.assertEqual(post("/api/rule1/explain").json["source"], "local")
        groq.assert_not_called()
