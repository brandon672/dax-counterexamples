"""Check the static deletion controls against the archived 1-minimal witness."""
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class WitnessPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.control_ids = []
        self.data = []
        self.in_states = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and "data-remove" in attrs:
            self.control_ids.append(int(attrs["data-remove"]))
        if tag == "script":
            self.in_states = attrs.get("id") == "witness-data"

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_states = False

    def handle_data(self, data):
        if self.in_states:
            self.data.append(data)


class WitnessPageTests(unittest.TestCase):
    def test_all_single_deletions_use_the_recorded_scope_and_values(self):
        page = WitnessPage()
        page.feed((ROOT / "docs/index.html").read_text("utf-8"))
        states = json.loads("".join(page.data))
        with ZipFile(ROOT / "studies/minimization/evidence.zip") as archive:
            arm = json.loads(archive.read("A-ddmin.json"))
        trace = arm["trace"]
        rows = arm["input"]["rows"]
        self.assertEqual(page.control_ids, trace["minimal"])
        self.assertEqual(set(states), {"full", *map(str, trace["minimal"])})
        freeze = json.loads((ROOT / "studies/cross-model/freeze.json").read_text("utf-8"))
        task = next(t for t in freeze["tasks"] if t["id"] == "07")
        dates = next(l["dates"] for l in task["ledgers"] if l["id"] == "holdout-a")
        for key, display in states.items():
            with self.subTest(state=key):
                remaining = [i for i in trace["minimal"] if str(i) != key]
                verdict = next(e["verdict"] for e in trace["evaluations"] if e["remaining"] == remaining)
                self.assertEqual(display["entities"], verdict["entity_count"])
                subtotals = {entity: [expected, actual] for entity, expected, actual in display["subtotals"]}
                details = {coord: [expected, actual] for coord, expected, actual in display["details"]}
                if "cells" in verdict:
                    total = verdict["total"]
                    self.assertEqual(display["total"], [str(total["expected"]), str(total["actual"])])
                    for cell in verdict["cells"]:
                        if cell["level"] == "subtotal":
                            shown = subtotals[cell["entity"]]
                        elif cell["level"] == "detail":
                            day = date.fromisoformat(cell["date"])
                            shown = details[f"{cell['entity']} · {day.day} Jan"]
                        else:
                            continue
                        self.assertEqual(shown, [str(cell["expected"]), str(cell["actual"])])
                else:
                    self.assertEqual(verdict["reason"], "fewer_than_two_represented_entities")
                    selected = [r for r in rows if r["LineID"] in remaining]
                    prior = {r["Buyer"] for r in selected if r["SaleDate"] < min(dates)}
                    current = [r for r in selected if r["SaleDate"] in dates]
                    self.assertEqual(display["total"], [str(len(prior & {r["Buyer"] for r in current})), "—"])
                    for store, displayed in subtotals.items():
                        buyers = {r["Buyer"] for r in current if r["Store"] == store}
                        self.assertEqual(displayed, [str(len(prior & buyers)) if buyers else "No rows", "—"])
                    self.assertTrue(all(actual == "—" for _, actual in details.values()))


if __name__ == "__main__":
    unittest.main()
