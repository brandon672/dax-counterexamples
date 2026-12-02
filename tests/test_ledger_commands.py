from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from ledger import main, read_file


class LedgerCommandsTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def run_command(self, *args):
        with redirect_stdout(io.StringIO()):
            main([str(arg) for arg in args])

    def test_new_files_preserve_originals(self):
        draft, first = self.root / "draft.json", self.root / "lock.json"
        self.run_command("template", "--task", "05", "--out", draft)
        self.run_command("lock", draft, "--out", first)
        old = first.read_bytes()
        with self.assertRaises(FileExistsError):
            self.run_command("lock", draft, "--out", first)
        self.assertEqual(old, first.read_bytes())
        self.assertEqual(read_file(first)["history"][0]["draft"], read_file(draft))

    def test_explicit_null_cannot_start_a_new_history_or_launch_the_engine(self):
        invalid = self.root / "null.json"
        invalid.write_text("null", encoding="utf-8")
        draft, output = self.root / "draft.json", self.root / "new"
        self.run_command("template", "--task", "07", "--out", draft)
        with self.assertRaises(ValueError):
            self.run_command("lock", draft, "--previous", invalid, "--out", output)
        with patch("ledger_review.run_engine", side_effect=AssertionError), self.assertRaises(ValueError):
            self.run_command("replay", draft, "--recording", invalid, "--out", output)
        self.assertFalse(output.exists())
