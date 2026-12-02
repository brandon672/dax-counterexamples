"""Offline regression checks for immutable model evidence and resumed jobs."""

from argparse import Namespace
from contextlib import nullcontext
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

import inference


class InferenceCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.jobs = root / "jobs.json"
        self.out = root / "out.json"
        self.job = {"id": "a", "task": "01", "model": "phi4-mini", "prompt": "原题\n第二行"}
        inference.persist(self.jobs, [self.job])
        self.args = Namespace(runtime_dir=str(root), out=str(self.out),
                              jobs=str(self.jobs), retry_errors=False)
        self.server = patch.object(inference, "checked_server", return_value=root / "llama-server.exe")
        self.server.start()
        self.addCleanup(self.server.stop)
        self.context = patch.object(inference, "model_server", return_value=nullcontext("loopback"))
        self.context.start()
        self.addCleanup(self.context.stop)

    def test_truncated_text_is_retained_without_retry(self):
        raw = "SUM ( '销售'["
        with patch.object(inference, "sample", return_value={
            "raw": raw, "finish_reason": "length", "status": "truncated"
        }) as api:
            self.assertEqual(inference.generate(self.args), 0)
            self.assertEqual(inference.generate(self.args), 0)
        self.assertEqual(api.call_count, 1)
        row = inference.read_json(self.out)[0]
        self.assertEqual(row["raw"], raw)
        self.assertEqual(row["raw_sha256"], hashlib.sha256(raw.encode()).hexdigest())
        self.assertEqual(row["status"], "truncated")
        inference.persist(self.jobs, [{**self.job, "prompt": "改题"}])
        with self.assertRaisesRegex(ValueError, "different prompt"):
            inference.generate(self.args)

    def test_retry_archives_only_transport_errors(self):
        with patch.object(inference, "sample", side_effect=OSError("connection closed")):
            self.assertEqual(inference.generate(self.args), 1)
        prior = inference.read_json(self.out)[0]
        self.assertEqual(prior["status"], "error")
        self.args.retry_errors = True
        with patch.object(inference, "sample", return_value={
            "raw": "0", "finish_reason": "stop", "status": "completed"
        }):
            self.assertEqual(inference.generate(self.args), 0)
        row = inference.read_json(self.out)[0]
        self.assertEqual(row["previous_attempts"], [prior])
        row["raw"] = "1"
        inference.persist(self.out, [row])
        with self.assertRaisesRegex(ValueError, "response hash differs"):
            inference.generate(self.args)


if __name__ == "__main__":
    unittest.main()
