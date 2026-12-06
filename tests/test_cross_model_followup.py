"""Follow-up collection must preserve failures, protect historical responses, and bound cost."""
import importlib.util
from http.client import RemoteDisconnected
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

HERE = Path(__file__).resolve().parents[1] / "studies" / "cross-model"


def load_followup():
    # Other benchmark directories publish a module named study; isolate imports for this runner.
    originals = {name: sys.modules.pop(name, None) for name in ("study", "generate")}
    paths = list(sys.path)
    try:
        sys.path.insert(0, str(HERE))
        spec = importlib.util.spec_from_file_location("cross_model_followup", HERE / "followup.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = paths
        for name, original in originals.items():
            sys.modules.pop(name, None)
            if original is not None:
                sys.modules[name] = original


f = load_followup()


class FollowupTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "07.json"
        self.identity = {"model": "openai-medium-16384", "task": "07", "request": {"input": "public"}}
        self.budget = f.Budget(0)

    def run_answers(self, answers, **kwargs):
        answers = iter(answers)
        def sender(req, key, client_id):
            self.assertEqual(req, self.identity["request"])
            return next(answers)
        return f.collect(self.path, self.identity, "dummy", self.budget,
                         sender=sender, sleep=lambda n: None, **kwargs)

    def test_transport_retries_preserve_attempts_and_do_not_resample(self):
        a = {"status": "transport_error", "reason_class": "TimeoutError"}
        b = {"status": "completed", "raw": "1", "expression": "1",
             "receipt": {"usage": {"input_tokens": 2, "output_tokens": 3}}}
        record = self.run_answers([a, b])
        self.assertEqual([d["status"] for d in record["attempts"]], ["transport_error", "completed"])
        self.assertEqual(record["retry_count"], 1)
        self.assertEqual(f.checked_record(self.path), record)
        self.assertEqual(self.budget.spent, f.exposure(None, f.CAP) + 100)
        self.assertEqual(self.run_answers([]), record)

    def test_incomplete_stops_and_three_errors_exhaust_retries(self):
        self.assertEqual(self.run_answers([{"status": "truncated", "raw": ""}])["retry_count"], 0)
        self.path = self.path.with_name("08.json")
        result = self.run_answers([{"status": "transport_error"}] * 3)
        self.assertEqual((result["status"], result["retry_count"]), ("transport_error", 2))
        self.assertEqual(len({a["client_request_id"] for a in result["attempts"]}), 3)
        self.assertEqual(self.run_answers([]), result)

    def test_pending_is_never_silently_resubmitted(self):
        with self.assertRaises(StopIteration):
            self.run_answers([])
        with self.assertRaisesRegex(RuntimeError, "in flight"):
            self.run_answers([])
        resumed = self.run_answers([{"status": "completed"}], resume_unknown=True)
        self.assertEqual(resumed["attempts"][0]["status"], "interrupted_no_receipt")
        self.assertEqual(resumed["retry_count"], 1)

    def test_insufficient_budget_prevents_post(self):
        self.budget.spent = f.MAX_MICRODOLLARS
        with self.assertRaisesRegex(RuntimeError, "limit"):
            self.run_answers([])
        self.assertFalse(self.path.exists())

    def test_transport_details_contain_no_raw_error_or_credentials(self):
        for error in (URLError("example-sensitive-value"), RemoteDisconnected("example-sensitive-value")):
            with self.subTest(error=type(error).__name__), patch.object(f, "build_opener") as opener:
                opener.return_value.open.side_effect = error
                answer = f.send({"input": "public"}, "example-sensitive-value", "test-id")
                self.assertEqual(answer["status"], "transport_error")
                self.assertNotIn("example-sensitive-value", str(answer))

    def test_http_receipt_and_incomplete_body_do_not_trigger_another_post(self):
        with patch.object(f, "build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(f.ENDPOINT, 429, "quota",
                {"x-request-id": "request-a"}, BytesIO(b"private error body"))
            denied = f.send({"input": "public"}, "dummy", "client-a")
        self.assertEqual(denied, {"status": "http_error", "http_status": 429, "request_id": "request-a"})
        self.assertEqual(self.run_answers([denied])["retry_count"], 0)
        with patch.object(f, "build_opener") as opener:
            response = MagicMock()
            response.headers, response.status = {"x-request-id": "request-b"}, 200
            response.read.side_effect = RemoteDisconnected("private provider details")
            opener.return_value.open.return_value = response
            incomplete = f.send({"input": "public"}, "dummy", "client-b")
        self.assertEqual(incomplete["status"], "invalid_response")
        self.assertEqual(incomplete["request_id"], "request-b")
        self.assertNotIn("private", str(incomplete))

    def test_only_cap_and_effort_change(self):
        frozen = f.generate.requests_for(f.study.public_prompts(), f.study.SYSTEM)["openai"]
        with patch.dict(sys.modules, {"generate": f.generate}), patch.object(f.study, "verify_committed", return_value="fixture"):
            jobs = f.inputs()
        self.assertEqual(len(jobs), 15)
        for (lane, task), identity in jobs.items():
            self.assertEqual(identity["request"], {**frozen[task], "max_output_tokens": 16384,
                                                   "reasoning": {"effort": f.LANES[lane][0]}})


if __name__ == "__main__":
    unittest.main()
