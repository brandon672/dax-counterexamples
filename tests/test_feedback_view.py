"""Integrity checks for the standalone per-draft comparison."""
import json
from html.parser import HTMLParser
import unittest

if not __package__:
    import _checkout

from benchdata.catalog import english_specs, public_specs
from feedback_report import TARGETED_ARM
from feedback_view import formula_diff, render_comparison


class RecordsReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.raw = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.active = dict(attrs).get("id") == "records"

    def handle_data(self, data):
        if self.active:
            self.raw.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False


def example_rows():
    parent = "initial-qwen-coder-7b-02"
    c = {"split":"heldout", "case":"ledger", "scope":"all", "state":"error", "expected":2, "actual":None}
    row = {"parent":parent, "arm":"generic", "task":"02", "model":"test", "shared_control":False,
           "extracted":True, "feedback":"检查列", "raw":"</script><b>原文</b> &", "expression":"COUNTROWS(T)",
           "execution_pass":False, "heldout_pass":False, "development_pass":False, "transfer_pass":False,
           "checks":[c]}
    located = dict(row, arm="located", checks=[dict(c, state="mismatch")], execution_pass=True)
    return [row, located], {parent:"COUNTROWS(X)"}


class ComparisonViewTests(unittest.TestCase):
    def test_changed_block_has_stable_line_order(self):
        before = "VAR x = 1\nVAR y = 2\nRETURN x + y"
        after = "VAR x = 3\nVAR y = 4\nRETURN x + y"
        self.assertEqual(formula_diff(before, after), [
            "- VAR x = 1", "- VAR y = 2", "+ VAR x = 3", "+ VAR y = 4", "  RETURN x + y",
        ])

    def test_embedded_text_stays_data_and_preserves_blank_versus_error(self):
        rows, parents = example_rows()
        html = render_comparison(rows, parents)
        self.assertNotIn(rows[0]["raw"], html)
        reader = RecordsReader()
        reader.feed(html)
        data = json.loads("".join(reader.raw))
        item = data["items"][0]
        self.assertEqual(item["original"], parents[data["default"]])
        task_id = item["task"]
        self.assertEqual(item["prompt"], next(t["prompt"] for t in english_specs() if t["id"] == task_id))
        self.assertEqual(item["original_prompt"], next(t["prompt"] for t in public_specs() if t["id"] == task_id))
        self.assertEqual(item["arms"][0]["raw"], rows[0]["raw"])
        self.assertIn("- COUNTROWS(X)", item["arms"][1]["diff"])
        self.assertEqual(item["cells"][0]["values"], [["error", None], ["mismatch", None]])
        self.assertEqual(render_comparison(list(reversed(rows)), parents), html)

    def test_task_specific_hint_keeps_the_recorded_message_and_native_cell(self):
        rows, parents = example_rows()
        hint = dict(rows[1], arm=TARGETED_ARM, feedback="Use the customer column.")
        reader = RecordsReader()
        reader.feed(render_comparison([*rows, hint], parents))
        item = json.loads("".join(reader.raw))["items"][0]
        self.assertEqual([a["arm"] for a in item["arms"]], ["generic", "located", "targeted"])
        self.assertEqual(item["arms"][2]["feedback"], hint["feedback"])
        self.assertEqual(item["cells"][0]["values"][2], ["mismatch", None])
        self.assertEqual(hint["arm"], TARGETED_ARM)

    def test_cross_arm_grids_must_agree(self):
        rows, parents = example_rows()
        rows[1]["checks"][0]["scope"] = "other"
        with self.assertRaisesRegex(ValueError, "grids"):
            render_comparison(rows, parents)
