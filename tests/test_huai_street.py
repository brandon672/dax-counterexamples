from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class HuaiStreetCaseTests(unittest.TestCase):
    def test_archived_observations_rebuild_the_standalone_page_from_another_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "replayed.html"
            script = ROOT / "studies/matrix-context/frozen/showcase.py"
            subprocess.run([sys.executable, "-B", str(script), "--out", str(output)],
                           cwd=folder, check=True, capture_output=True)
            self.assertEqual(output.read_bytes(), (ROOT / "docs/huai-street/index.html").read_bytes())

    def test_case_keeps_zero_blank_and_weighted_total_distinct(self):
        page = (ROOT / "docs/huai-street/index.html").read_text(encoding="utf-8")
        preview, answer = page.split('<details id="reveal">', 1)
        self.assertIn('<html lang="en">', preview)
        self.assertNotRegex(page, r"[\u3400-\u9fff]")
        self.assertNotIn("50.41%", preview)
        self.assertIn('<th scope="row">Mar 8</th><td>0%</td><td>BLANK</td><td>0%</td>', answer)
        self.assertIn('<th scope="row">Grand total</th><td>50.41%</td><td>BLANK</td><td>BLANK</td>', answer)
        self.assertIn('<th scope="row">Total</th><td>4 sales</td><td>242</td><td>120</td>', answer)
