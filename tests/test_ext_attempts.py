"""Only made-up worker replies and isolated child processes, never native or LLM calls."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/external-validation"))
try:
    import attempts as a
finally:
    sys.path.pop(0)


class Fake:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = self.closed = 0

    def call(self, request, timeout):
        self.calls += 1
        event = self.outcomes.pop(0) if self.outcomes else "ok"
        if isinstance(event, BaseException):
            raise event
        return dict(input_sha256=a.digest(request) if event != "wrong" else "bad",
                    result=dict(engine=a.ENGINE, version=a.VERSION, output=None)), 0 if event == "draft" else 3

    def close(self):
        self.closed += 1


class AttemptTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "calls.jsonl"
        self.plan = dict(planned=20, drafts=1, lock="toy-precommit")
        self.req = {"title": "a fake request"}

    def journal(self):
        return a.Journal(self.path, **self.plan)

    def test_resume_and_transport_cap(self):
        worker = Fake(a.TransportError(), "ok", a.TransportError())
        with self.journal() as j:
            receipt = j.run("first", self.req, worker)
            self.assertEqual(worker.closed, 1)
            receipt["result"]["output"] = 13
            self.assertIsNone(j.run("first", self.req, worker)["result"]["output"])
        with self.journal() as j:
            self.assertIsNone(j.run("first", self.req, worker)["result"]["output"])
            with self.assertRaisesRegex(a.SlotError, "transport"):
                j.run("other", self.req, worker)
        self.assertEqual(worker.calls, 3)
        report = a.verify(self.path, **self.plan)
        self.assertEqual((report["attempts"], report["retries"], report["query_batches"]), (3, 1, 3))
        self.assertEqual(report["unknown_batch_attempts"], 2)
        self.assertEqual(report["remaining"]["native"], 18)
        with self.assertRaises(a.IntegrityError):
            a.verify(self.path, **dict(self.plan, lock="other"))

    def test_identity_halts_and_modified_chain_fails(self):
        with self.journal() as j:
            j.run("first", self.req, Fake())
            with self.assertRaises(a.IntegrityError):
                j.run("first", {"changed": True}, Fake())
        with self.assertRaises(a.IntegrityError), self.journal():
            pass
        self.path.write_bytes(self.path.read_bytes().replace(b'"batches":3', b'"batches":4'))
        with self.assertRaises(a.IntegrityError):
            a.verify(self.path, **self.plan)

    def test_wrong_receipt_halts_before_reuse(self):
        with self.journal() as j:
            with self.assertRaises(a.IntegrityError):
                j.run("first", self.req, Fake("wrong"))
        with self.assertRaises(a.IntegrityError), self.journal():
            pass

    def test_no_redraw_for_timeout_semantic_failure_or_generation(self):
        worker = Fake(TimeoutError(), a.SlotError(), a.TransportError())
        for _ in range(2):
            with self.journal() as j:
                for slot, kind, outcome in (("a", "native", "timeout"), ("b", "native", "runtime"),
                                            ("d", "draft", "transport")):
                    with self.assertRaisesRegex(a.SlotError, outcome):
                        j.run(slot, self.req, worker, kind=kind)
        self.assertEqual(worker.calls, 3)
        report = a.verify(self.path, **self.plan)
        self.assertGreaterEqual(report["seconds"], 60)
        self.assertEqual(report["retries"], 0)

    def test_pending_crash_charged_once(self):
        with self.assertRaises(KeyboardInterrupt), self.journal() as j:
            j.run("a", self.req, Fake(KeyboardInterrupt()))
        with self.assertRaises(a.IntegrityError):
            a.verify(self.path, **self.plan)
        with self.journal() as j:
            j.run("a", self.req, Fake())
        summary = a.verify(self.path, **self.plan)
        self.assertEqual(summary["retries"], 1)
        self.assertGreaterEqual(summary["seconds"], 60)

    def test_draft_and_hard_caps(self):
        with self.journal() as j:
            j.run("d", self.req, Fake("draft"), kind="draft")
            with self.assertRaises(a.IntegrityError):
                j.run("d2", self.req, Fake("draft"), kind="draft")
            with patch.object(a, "HOURS", 0), self.assertRaises(a.IntegrityError):
                j.run("a", self.req, Fake())

    def test_small_disk_refuses_dispatch(self):
        worker = Fake()
        with self.journal() as j, patch.object(a.shutil, "disk_usage") as capacity:
            capacity.return_value.free = 1
            with self.assertRaises(a.IntegrityError):
                j.run("a", self.req, worker)
        self.assertEqual(worker.calls, 0)

    def test_full_scratch_halts_before_success(self):
        worker = Fake()
        with self.journal() as j, patch.object(a, "_space", side_effect=[True, False]):
            with self.assertRaises(a.IntegrityError):
                j.run("a", self.req, worker)
        self.assertEqual(worker.calls, 1)
        with self.assertRaises(a.IntegrityError), self.journal():
            pass

    def test_private_tree_terminates_including_grandchild(self):
        destination = self.path.with_name("late")
        ready = self.path.with_name("ready")
        payload = ("import pathlib,sys,time; pathlib.Path(sys.argv[1]).touch(); "
                   "time.sleep(1.4); pathlib.Path(sys.argv[2]).touch()")
        fake = ("import sys,json,subprocess,time\n"
                "for line in sys.stdin:\n"
                " if json.loads(line).get('hang'):\n"
                "  subprocess.Popen([sys.executable,'-B','-c',*sys.argv[1:]])\n"
                "  time.sleep(10)\n"
                " print(json.dumps(dict(receipt='made up',batches=1)),flush=True)")
        worker = a.Worker([sys.executable, "-B", "-c", fake, payload, str(ready), str(destination)],
                          self.path.parent)
        try:
            self.assertEqual(worker.call({}, 5), ("made up", 1))
            with self.assertRaises(TimeoutError):
                worker.call({"hang": True}, 0.9)
            self.assertTrue(ready.is_file())
            sleep(1)
            self.assertFalse(destination.exists())
            self.assertFalse(list(self.path.parent.glob("ext-worker-*")))
        finally:
            worker.close()
