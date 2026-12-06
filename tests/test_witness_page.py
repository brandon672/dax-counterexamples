"""Check the static deletion controls against the archived 1-minimal witness."""
from datetime import date
from html.parser import HTMLParser
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("single_store", ROOT / "studies/minimization/single_store.py")
single_store = module_from_spec(SPEC)
SPEC.loader.exec_module(single_store)


class WitnessPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.control_ids = []
        self.data = []
        self.in_states = False
        self.in_formula = False
        self.in_highlight = False
        self.formula = []
        self.highlight = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and "data-remove" in attrs:
            self.control_ids.append(int(attrs["data-remove"]))
        if tag == "script":
            self.in_states = attrs.get("id") == "witness-data"
        if tag == "code":
            self.in_formula = attrs.get("id") == "mini-dax"
        if tag == "mark" and self.in_formula:
            self.in_highlight = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_states = False
        if tag == "code":
            self.in_formula = False
        if tag == "mark":
            self.in_highlight = False

    def handle_data(self, data):
        if self.in_states:
            self.data.append(data)
        if self.in_formula:
            self.formula.append(data)
        if self.in_highlight:
            self.highlight.append(data)


class WitnessPageTests(unittest.TestCase):
    def test_all_single_deletions_use_the_recorded_scope_and_values(self):
        page = WitnessPage()
        page.feed((ROOT / "docs/index.html").read_text("utf-8"))
        states = json.loads("".join(page.data))
        with ZipFile(ROOT / "studies/minimization/evidence.zip") as archive:
            arm = json.loads(archive.read("A-ddmin.json"))
        trace = arm["trace"]
        self.assertEqual(page.control_ids, trace["minimal"])
        self.assertEqual(set(states), {"full", *map(str, trace["minimal"])})
        extra = single_store.replay(json.loads(single_store.ARCHIVE.read_text("utf-8")))
        for key, display in states.items():
            with self.subTest(state=key):
                remaining = [i for i in trace["minimal"] if str(i) != key]
                verdict = next(e["verdict"] for e in trace["evaluations"] if e["remaining"] == remaining)
                self.assertEqual(display["entities"], verdict["entity_count"])
                if "cells" not in verdict:
                    self.assertEqual(verdict["reason"], "fewer_than_two_represented_entities")
                    verdict = extra[int(key)]
                total = verdict["total"]
                self.assertEqual(display["total"], [str(total["expected"]), str(total["actual"])])
                subtotals = {entity: ["No rows", "No rows"] for entity in ("Cedar", "Juniper")}
                details = []
                for cell in verdict["cells"]:
                    values = [str(cell["expected"]), str(cell["actual"])]
                    if cell["level"] == "subtotal":
                        subtotals[cell["entity"]] = values
                    elif cell["level"] == "detail":
                        day = date.fromisoformat(cell["date"])
                        details.append([f"{cell['entity']} · {day.day} Jan", *values])
                self.assertEqual(display["subtotals"], [[k, *v] for k, v in subtotals.items()])
                self.assertEqual(display["details"], details)

    def test_disclosure_is_the_complete_raw_draft_with_one_highlight(self):
        page = WitnessPage()
        page.feed((ROOT / "docs/index.html").read_text("utf-8"))
        with ZipFile(ROOT / "studies/cross-model/six-settings.zip") as archive:
            draft = json.loads(archive.read("openai-4.1-mini-16384/07.json"))
        self.assertEqual("".join(page.formula), draft["raw"])
        self.assertEqual(page.highlight, ["SELECTEDVALUE(E[Entity])"])


if __name__ == "__main__":
    unittest.main()
