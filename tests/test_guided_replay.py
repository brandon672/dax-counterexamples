"""Check the public walkthrough against its two independent evidence archives."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class GuidedReplayTests(unittest.TestCase):
    def test_walkthrough_uses_the_actual_acceptance_path(self):
        lab = (DOCS / "context-search.html").read_text("utf-8")
        data = json.loads(lab.split('<script id="evidence" type="application/json">')[1].split("</script>")[0])
        example, = [w for w in data["tasks"]["07"]["witnesses"] if "walkthrough" in w]
        with ZipFile(ROOT / "studies/context-search/evidence.zip") as z:
            source, = [row for row in json.loads(z.read("derived/minimal.json"))
                       if (row["task"], row["label"], row["source"]) == ("07", "GPT-4.1 mini", "pool")]
        trace, tour = source["trace"], example["walkthrough"]
        self.assertEqual(tour["rows"], source["initial"]["tables"]["Sales"])
        self.assertEqual([step["id"] for step in tour["path"]],
                         [step["accepted"] for step in trace["rounds"] if step["accepted"] is not None])
        self.assertEqual([len(step["rows"]) for step in tour["path"]], [15, 10, 6, 4, 3, 2])
        for step in tour["path"]:
            trial = trace["evaluations"][step["id"]]
            self.assertTrue(trial["verdict"]["matches"])
            self.assertEqual(step["rows"], [int(item.split("=")[1]) for item in trial["remaining"]
                                             if item.startswith("Sales LineID=")])
            for value, cell in zip(step["outputs"], trial["verdict"]["result"]["cells"], strict=True):
                self.assertEqual((value, step["visible"], False),
                                 (cell["actual"], cell["visible_rows"], cell["error"]))
        self.assertEqual([c["removed"] for c in example["checks"]], [c["removed"] for c in trace["certificate"]])
        self.assertEqual([c["outputs"] for c in example["checks"]], [[0, 0], [0, 0], [], [], []])

    def test_external_case_is_an_exclusion_without_a_semantic_label(self):
        front = (DOCS / "index.html").read_text("utf-8")
        section = front.split('<section id="eligibility"')[1].split("</section>")[0]
        with ZipFile(ROOT / "studies/external-validation/intake.zip") as z:
            model = json.loads(z.read("S02.json"))
            counts = json.loads(z.read("results.json"))
        source, target = model["source"], model["measures"][0]
        self.assertIn(source["repo"] + "/tree/" + source["revision"], section)
        self.assertIn(source["spdx"], section)
        self.assertEqual(target["dependencies"], 0)
        self.assertIn(target["id"], section)
        self.assertEqual(target["issues"], ["ambiguous_axes"])
        self.assertIn(target["issues"][0], section)
        links = model["schema"]["relationships"]
        self.assertTrue(all(r["active"] and r["many_to_one"] and not r["both"] for r in links))
        self.assertEqual(sorted((r["start"][0], r["end"][0]) for r in links), [(4, i) for i in range(4)])
        self.assertEqual((counts["files"], counts["nonempty"], counts["projected"]), (8, 7, 0))
        self.assertIn(f'All {counts["definitions"]} definitions', section)
        self.assertIn("no correctness verdict", section)
        self.assertIn("rates are undefined", section)
        self.assertIn('href="./context-search.html#walkthrough"', front)
        self.assertIn('href="./semantic-audit.pdf"', front)

    @unittest.skipUnless(os.environ.get("DAXLAB_TEST_BROWSER") == "1", "opt in with Node and Playwright")
    def test_guided_replay_offline(self):
        subprocess.run(["node", "tests/guided_replay.cjs"], cwd=ROOT, check=True, timeout=90)
