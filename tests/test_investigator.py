import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from backend.investigator import DEFAULT_MODEL, groq_model, run_checks
from backend.reports import analyze


class InvestigatorTests(unittest.TestCase):
    def test_migration(self):
        for setting in ("", "llama-3.3-70b-versatile", DEFAULT_MODEL, "openai/gpt-oss-20b"):
            with patch.dict(os.environ, GROQ_MODEL=setting):
                self.assertEqual(groq_model(), setting if setting.endswith("-20b") else DEFAULT_MODEL)
        with patch.dict(os.environ, GROQ_MODEL="unknown"), self.assertRaises(ValueError):
            groq_model()

    def test_invalid_plans(self):
        def call(name, args="{}"):
            return SimpleNamespace(function=SimpleNamespace(name=name, arguments=args))
        def review(*names):
            return call("review_evidence", json.dumps(dict(checks=names)))
        for calls in ([], [call("change_status")], [review("inspect_travel")],
                      [call("review_evidence", '{"checks":["inspect_counts"],"account":"other"}')],
                      [review("inspect_counts", "inspect_counts")], [review("inspect_counts")] * 2,
                      [call("review_evidence", "bad")]):
            with self.subTest(calls=calls), self.assertRaises(ValueError):
                run_checks({"rule1": {"count": 1}, "rule2": {"count": 3}}, calls)

    @patch.dict(os.environ, GROQ_API_KEY="dummy")
    def test_sdk_requests(self):
        report = dict(evidence=[
            dict(rule="rule1", description="First", latest="2026-12-01 09:02:30", count=2, user="private"),
            dict(rule="custom2", description="Second", latest="2026-12-01 09:01:00", count=3, observed=8)])
        requests = []

        def send(request, **kwargs):
            body = json.loads(request.content)
            requests.append(body)
            if "tools" in body:
                args = json.dumps(dict(checks=["inspect_counts", "compare_timing"]))
                calls = [dict(id="1", type="function", function=dict(name="review_evidence", arguments=args))]
                message = dict(role="assistant", tool_calls=calls, content=None)
            else:
                findings = {key: dict(text="Review", refs=["rule1"]) for key in ("risk", "benign", "check")}
                message = dict(role="assistant", content=json.dumps(findings))
            return httpx.Response(200, request=request, json={"choices": [{"message": message}]})

        with patch("httpx.Client.send", side_effect=send):
            result = analyze(report, DEFAULT_MODEL)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0]["tool_choice"], "required")
        self.assertNotIn("tools", requests[1])
        self.assertNotIn("private", str(requests))
        self.assertNotIn("2026-12", str(requests))
        self.assertEqual(result["tools"][1]["data"]["rule1"]["offset_seconds"], 90)
        self.assertEqual(result["tools"][0]["data"]["custom2"]["observed"], 8)
