"""Exercise the frozen runner with the older engineering ledger and no native process."""
from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from daxlab import input_hash
from ledger import read_file
from matrix import archived_candidate
from pilot import write_json


ROOT = Path(__file__).resolve().parents[1]
GROUP = ROOT / "studies/matrix-context"
spec = importlib.util.spec_from_file_location("frozen_matrix_runner", GROUP / "frozen/study.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class FrozenMatrixRunnerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        quiet = redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        archive = GROUP / "example"
        lock = read_file(archive / "lock.json")
        self.raw = read_file(archive / "native.json")
        domain = read_file(archive / "evaluation.json")["domain"]
        self.protocol = read_file(GROUP / "frozen/protocol.json")
        (self.root / "inputs").mkdir()
        for item in self.protocol["ledgers"]:
            item.update(input_sha256=input_hash(lock), lock_sha256=lock["history"][-1]["digest"],
                        sales_sha256=input_hash(lock["history"][-1]["draft"]["tables"]["Sales"]), domain=domain)
            write_json(self.root / item["input"], lock)
        write_json(self.root / "protocol.json", self.protocol)
        self.out = self.root / "results"

    def test_replay_retains_all_runs_and_ignores_precomputed_scores(self):
        phi = archived_candidate("phi")["expression"]

        def engineering_observation(request):
            if request["formula"] == phi:
                raise OSError("synthetic failure")
            self.assertEqual(input_hash(request), self.raw["input_sha256"])
            return self.raw

        with patch.object(runner, "run_engine", side_effect=engineering_observation) as live:
            runner.execute(self.root, self.out)
            self.assertEqual(live.call_count, 8)
        evidence = self.out / "evidence"
        manifest = read_file(evidence / "manifest.json")
        self.assertEqual(manifest["runs"]["weights-phi"]["status"], "engine_failure")
        self.assertIsNone(read_file(self.out / "evaluations/weights-phi.json"))
        old_score = (self.out / "summary.json").read_bytes()
        published_report = (self.out / "REPORT.md").read_bytes()
        (self.out / "summary.json").write_text("untrusted output", encoding="utf-8")
        rebuilt = self.root / "rebuilt"
        with patch.object(runner, "run_engine", side_effect=AssertionError("Offline replay started an engine")):
            runner.execute(self.root, rebuilt, evidence)
            self.assertEqual(old_score, (rebuilt / "summary.json").read_bytes())
            self.assertEqual(published_report, (rebuilt / "REPORT.md").read_bytes())
            self.assertEqual(read_file(rebuilt / "evaluations/weights-qwen.json"),
                             read_file(GROUP / "example/evaluation.json"))
            with self.assertRaisesRegex(ValueError, "output directory.*already exists"):
                runner.execute(self.root, rebuilt, evidence)
            altered = deepcopy(self.raw)
            altered["result"]["version"] = "999"
            write_json(evidence / "weights-qwen.json", altered)
            with self.assertRaisesRegex(ValueError, "native hash or score status"):
                runner.execute(self.root, self.root / "bad", evidence)
            self.assertFalse((self.root / "bad").exists())

    def test_wrong_engine_version_keeps_original_evidence_and_excludes_its_cells(self):
        raw = deepcopy(self.raw)
        raw["result"]["version"] = "17.0.other"
        with patch.object(runner, "run_engine", return_value=raw):
            runner.execute(self.root, self.out)
        entry = read_file(self.out / "evidence/manifest.json")["runs"]["weights-qwen"]
        self.assertEqual(entry["status"], "invalid_observation")
        self.assertIn("17.0.other", entry["error"])
        self.assertEqual(read_file(self.out / "evidence/weights-qwen.json"), raw)
        self.assertIsNone(read_file(self.out / "evaluations/weights-qwen.json"))
        with patch.object(runner, "run_engine", side_effect=AssertionError("Unexpected native process")):
            runner.execute(self.root, self.root / "offline", self.out / "evidence")

    def test_changed_last_ledger_blocks_all_runs(self):
        last = self.root / "inputs/sparse.json"
        changed = read_file(last)
        changed["history"][-1]["draft"]["title"] = "Edited after the freeze"
        write_json(last, changed)
        with patch.object(runner, "run_engine", side_effect=AssertionError("Invalid plan started a run")):
            with self.assertRaisesRegex(ValueError, "differs from the frozen input"):
                runner.execute(self.root, self.out)
        self.assertFalse(self.out.exists())
