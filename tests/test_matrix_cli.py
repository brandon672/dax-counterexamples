import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from daxlab import input_hash
from ledger import read_file
import matrix


EXAMPLE = Path(__file__).resolve().parents[1] / "studies/matrix-context/example"


class MatrixCliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def copy_inputs(self):
        archive = self.root / "inputs"
        archive.mkdir()
        for name in (*matrix.SOURCES, "manifest"):
            (archive / f"{name}.json").write_bytes((EXAMPLE / f"{name}.json").read_bytes())
        return archive

    def test_example_rebuilds_from_primary_inputs_without_engine_or_old_scores(self):
        source = self.copy_inputs()
        dest = self.root / "replay"
        with patch("matrix.run_engine", side_effect=AssertionError("replay called native engine")):
            rebuilt = matrix.replay(source, dest)
        self.assertEqual(read_file(EXAMPLE / "evaluation.json"), rebuilt)
        for filename in ("report.md", "report.html"):
            with self.subTest(filename=filename):
                self.assertEqual((EXAMPLE / filename).read_text(encoding="utf-8"),
                                 (dest / filename).read_text(encoding="utf-8"))
        for axis, expected in (("fact", 2), ("dimension", 6)):
            for view in ("matrix", "scalar"):
                counts = rebuilt["axes"][axis][view]["summary"]
                self.assertEqual((counts["passed"], counts["scored"]), (expected, 9))

    def test_changed_native_or_claimed_layout_rejected_before_output(self):
        source = self.copy_inputs()
        target = self.root / "output"
        native = read_file(source / "native.json")
        native["result"]["version"] = "changed"
        (source / "native.json").write_text(json.dumps(native), encoding="utf-8")
        with self.assertRaises(ValueError):
            matrix.replay(source, target)
        self.assertFalse(target.exists())
        manifest = read_file(source / "manifest.json")
        manifest["sha256"]["native"] = input_hash(native)
        manifest["axes"] = ["fact"]
        (source / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(ValueError):
            matrix.replay(source, target)
        self.assertFalse(target.exists())

    def test_user_file_axis_and_protection_for_existing_results(self):
        source = self.root / "本地公式.dax"
        source.write_bytes(b"\xef\xbb\xbfRate =\r\n DIVIDE(SUM(Sales[Revenue]), 2)\r\n")
        destination = self.root / "new"
        args = ["run", str(EXAMPLE / "lock.json"), "--formula", str(source), "--axis", "fact",
                "--out", str(destination)]
        with patch("matrix.run_engine", side_effect=ValueError("engine unavailable")) as run:
            with self.assertRaisesRegex(ValueError, "engine unavailable"):
                matrix.main(args)
            request = run.call_args.args[0]
            self.assertEqual(list(request["queries"]), ["fact"])
            self.assertEqual(request["formula"], "DIVIDE(SUM(Sales[Revenue]), 2)")
            self.assertFalse(destination.exists())
            destination.mkdir()
            note = destination / "note.txt"
            note.write_text("keep", encoding="utf-8")
            with self.assertRaises(ValueError):
                matrix.main(args)
            self.assertEqual(note.read_text(encoding="utf-8"), "keep")
            self.assertEqual(run.call_count, 1)
