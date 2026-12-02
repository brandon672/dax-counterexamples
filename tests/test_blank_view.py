"""Check the standalone reader against the frozen cells and underlying challenge tables."""
from datetime import date, timedelta
import json
import re
import unittest

if not __package__:
    import _checkout

from blank_challenge import challenge_cases
from blank_study import evaluate
from blank_view import STRATEGIES, render


def unpack(html):
    match = re.search(r'<script type="application/json" id="records">(.*?)</script>', html, re.S)
    return json.loads(match[1])


class BlankViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = evaluate()
        cls.payload = unpack(render(cls.archive))

    def test_every_visible_value_and_verdict_matches_the_recording(self):
        data = self.payload
        samples = {s["id"]: s for s in data["samples"]}
        self.assertEqual(set(samples), {r["sample"] for r in self.archive["rows"]})
        for r in self.archive["rows"]:
            s = samples[r["sample"]]
            self.assertEqual(s["rule"], r["decision"]["status"])
            self.assertEqual(s["reason"], r["decision"]["reason"])
            cases = data["tasks"][s["task"]]["cases"]
            grid = [(c["id"], v["id"], v["expected"]) for c in cases for v in c["scopes"]]
            for i, name in enumerate(STRATEGIES):
                records = {(c["case"], c["scope"]): c for c in self.archive["observations"][r[name]]}
                vector = data["vectors"][s["results"][i]]
                for (cid, sid, expected), observation in zip(grid, vector, strict=True):
                    with self.subTest(sample=s["id"], strategy=name, case=cid, scope=sid):
                        frozen = records[cid, sid]
                        self.assertEqual(expected, frozen["expected"])
                        self.assertEqual(observation, [frozen["state"], frozen["actual"]])

    def test_every_displayed_ledger_roundtrips_to_original_rows(self):
        for key, originals in challenge_cases().items():
            for actual, original in zip(self.payload["tasks"][key]["cases"], originals, strict=True):
                self.assertEqual(actual["note"], original["change"])
                self.assertTrue(actual["note_en"])
                self.assertNotEqual(actual["note_en"], actual["note"])
                self.assertEqual(set(actual["tables"]), set(original["tables"]))
                for name, packed in actual["tables"].items():
                    if name == "D":
                        start = date.fromisoformat(packed["start"])
                        rows = [{"Date": (start + timedelta(days=i)).isoformat()} for i in range(packed["length"])]
                    else:
                        rows = [dict(zip(packed["columns"], r, strict=True)) for r in packed["rows"]]
                    with self.subTest(case=original["id"], table=name):
                        self.assertEqual(rows, original["tables"][name])

    def test_data_text_cannot_end_embedded_script(self):
        row = self.archive["rows"][0]
        decision = {**row["decision"], "reason": "</script><script>bad()</script>"}
        rows = [{**row, "decision": decision}, *self.archive["rows"][1:]]
        html = render({**self.archive, "rows": rows})
        self.assertNotIn(decision["reason"], html)
        self.assertEqual(unpack(html)["samples"][0]["reason"], decision["reason"])
