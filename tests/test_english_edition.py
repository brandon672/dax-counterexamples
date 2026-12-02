"""Guard the distinction between the public English edition and the recorded model inputs."""
import subprocess
import sys
import unittest
from pathlib import Path

if not __package__:
    import _checkout

from benchdata.catalog import english_specs, public_specs

ROOT = Path(__file__).resolve().parents[1]


class EnglishEditionTests(unittest.TestCase):
    def test_task_order_and_schema_match_the_original_catalog(self):
        original = public_specs()
        english = english_specs()
        self.assertEqual([t["id"] for t in original], [t["id"] for t in english])
        for source, translated in zip(original, english, strict=True):
            for key in source.keys() - {"title", "prompt", "family"}:
                self.assertEqual(source[key], translated[key], (source["id"], key))
            for field in ("title", "family", "prompt"):
                self.assertTrue(translated[field].strip())
                self.assertNotRegex(translated[field], r"[\u3400-\u9fff]")

    def test_prompt_cli_can_return_the_exact_original(self):
        command = [sys.executable, "lab.py", "bench", "prompt", "--task", "04"]
        for catalog, options in ((english_specs(), []), (public_specs(), ["--language", "original"])):
            completed = subprocess.run(command + options, cwd=ROOT, check=True, capture_output=True,
                                       text=True, encoding="utf-8")
            task = next(t for t in catalog if t["id"] == "04")
            self.assertEqual(completed.stdout.rstrip("\n"), task["prompt"])


if __name__ == "__main__":
    unittest.main()
