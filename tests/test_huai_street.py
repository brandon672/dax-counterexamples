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
        self.assertNotIn("50.41%", preview)
        self.assertIn('<th scope="row">3 月 8 日</th><td>0%</td><td>空白</td><td>0%</td>', answer)
        self.assertIn('<th scope="row">公司总计</th><td>50.41%</td><td>空白</td><td>空白</td>', answer)
        self.assertIn('<th scope="row">合计</th><td>4 笔</td><td>242</td><td>120</td>', answer)
