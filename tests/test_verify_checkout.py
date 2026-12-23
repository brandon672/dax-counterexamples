"""The verification copy must disappear even if a check aborts halfway through."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

if __package__:
    from . import verify_checkout
else:
    import verify_checkout


class CheckoutTests(unittest.TestCase):
    def test_interrupted_export_removes_scratch_before_checkout_yields(self):
        with tempfile.TemporaryDirectory() as root, patch.object(tempfile, "tempdir", root), \
                patch.object(subprocess, "check_output", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt), verify_checkout.checkout(native=True):
                self.fail("An interrupted export must not run any workflow steps.")
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_workflow_discovers_unit_tests_and_replays_without_a_shell(self):
        steps = verify_checkout.commands(verify_checkout.ROOT)
        self.assertEqual(steps[0][2:], ["-m", "unittest", "discover", "-s", "tests", "-v"])
        self.assertIn([sys.executable, "-B", "lab.py", "probe"], steps)
        self.assertTrue(all(len(step) == 4 for step in steps if step[2] == "-c"))

    def test_success_and_failed_child_both_remove_outputs_and_temporary_files(self):
        archive = BytesIO()
        with ZipFile(archive, "w") as bundle:
            bundle.writestr("tracked.txt", "original")
        for status in (0, 7):
            with self.subTest(status=status), redirect_stdout(StringIO()), \
                    patch.object(subprocess, "check_output", return_value=archive.getvalue()):
                try:
                    with verify_checkout.checkout() as (tree, env):
                        scratch = tree.parent / "tmp"
                        self.assertEqual((tree / "tracked.txt").read_text(), "original")
                        for key in ("TEMP", "TMP", "TMPDIR"):
                            self.assertEqual(Path(env[key]), scratch)
                        # Leave both a test result and an unclosed-on-error fixture for cleanup.
                        child = ("import pathlib, tempfile; "
                                 "pathlib.Path('report.html').touch(); "
                                 "pathlib.Path(tempfile.gettempdir(), 'receipt').touch(); "
                                 f"raise SystemExit({status})")
                        subprocess.run([sys.executable, "-B", "-c", child], check=True, cwd=tree, env=env)
                        self.assertTrue((scratch / "receipt").exists())
                except subprocess.CalledProcessError as error:
                    self.assertEqual(error.returncode, status)
                else:
                    self.assertEqual(status, 0)
                self.assertFalse(tree.parent.exists())
