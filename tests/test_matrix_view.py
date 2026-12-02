from html.parser import HTMLParser
import json
from pathlib import Path
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from matrix_score import evaluate, render_markdown
from matrix_view import render


EXAMPLE = Path(__file__).resolve().parents[1] / "studies" / "matrix-context" / "example"


class EmbeddedReport(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.payload = ""
        self.reading = False
        self.scripts = []
        self.feed(html)
        self.data = json.loads(self.payload)

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attributes = dict(attrs)
            self.scripts.append(attributes)
            self.reading = attributes.get("id") == "matrix-data"

    def handle_data(self, data):
        if self.reading:
            self.payload += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False


class MatrixViewTests(unittest.TestCase):
    def setUp(self):
        self.evaluation = read_json(EXAMPLE / "evaluation.json")
        self.lock = read_json(EXAMPLE / "lock.json")
        self.candidate = read_json(EXAMPLE / "candidate.json")

    def report(self):
        return EmbeddedReport(render(self.evaluation, self.lock, self.candidate))

    def test_observed_zero_blank_subtotal_and_scope_remain_distinct(self):
        data = self.report().data
        coords = data["coordinates"]
        i = next(i for i, c in enumerate(coords) if c["ids"] == ["101", "102"])
        fact = data["views"]["fact"]["matrix"]["cells"][i]
        dimension = data["views"]["dimension"]["matrix"]["cells"][i]
        self.assertEqual((fact["value"], fact["visible"], fact["scope"]), ("BLANK", 61, 11))
        self.assertEqual((dimension["value"], dimension["visible"]), ("20%", 1))
        self.assertEqual(data["views"]["dimension"]["scalar"]["cells"][i]["scope"], 0)
        self.assertEqual(coords[i]["expected"], "20%")
        self.assertEqual(data["sales"]["101"][2:], ["120", "90"])
        zero = next(i for i, c in enumerate(coords) if c["ids"] == ["222"])
        self.assertEqual(data["views"]["dimension"]["matrix"]["cells"][zero]["value"], "0%")
        subtotal = next(c for c in coords if c["store"] == "江湾店" and c["level"] == "subtotal")
        self.assertEqual(subtotal["expected"], "44%")

    def test_text_cannot_end_the_data_script_and_exact_amounts_survive(self):
        draft = self.lock["history"][-1]["draft"]
        value = '</ScRiPt><script>alert("quoted")</script> &\u2028原式'
        self.candidate["raw"] = value
        draft["author"]["name"] = "private-author-should-not-be-in-report"
        draft["tables"]["Sales"][0]["Cost"] = 9007199254740991
        self.evaluation["axes"]["fact"]["matrix"]["cells"][0]["revenue"] = 18014398509481982
        # Canonical coordinates use the first layout retained by the scorer.
        self.evaluation["axes"]["fact"]["scalar"]["cells"][0]["revenue"] = 18014398509481982
        doc = self.report()
        self.assertEqual(len(doc.scripts), 2)
        self.assertFalse(any("src" in s for s in doc.scripts))
        self.assertNotIn("private-author-should-not-be-in-report", doc.payload)
        self.assertEqual(doc.data["raw"], value)
        self.assertEqual(doc.data["expression"], self.candidate["expression"])
        self.assertEqual(doc.data["coordinates"][0]["revenue"], "18014398509481982")
        self.assertIn("9007199254740991", doc.data["sales"][str(draft["tables"]["Sales"][0]["LineID"])])

    def test_error_and_missing_output_are_distinct_from_a_returned_blank(self):
        del self.evaluation["axes"]["fact"]
        view = self.evaluation["axes"]["dimension"]["matrix"]
        view["cells"][0]["state"] = "query_error"
        view["cells"][0].pop("native")
        view["cells"][0]["batch"] = 0
        view["query_errors"] = [{"batch": 0, "message": "query failed"}]
        view["cells"][1]["native"]["CandidateError"] = True
        view["cells"][1]["state"] = "candidate_error"
        self.candidate["raw"] = self.candidate["expression"]
        data = self.report().data
        self.assertNotIn("raw", data)
        self.assertEqual(list(data["views"]), ["dimension"])
        result = data["views"]["dimension"]["matrix"]
        self.assertNotIn("value", result["cells"][0])
        self.assertNotIn("reference", result["cells"][0])
        self.assertEqual(result["cells"][0]["batch_number"], 1)
        self.assertEqual(result["errors"][0]["batch_number"], 1)
        self.assertEqual(result["errors"][0]["message"], "query failed")
        self.assertNotIn("value", result["cells"][1])
        self.assertEqual(result["cells"][1]["reference"], "BLANK")
        self.evaluation["definition_error"] = "candidate definition failed"
        doc = self.report().data
        self.assertTrue(all("value" not in cell for cell in doc["views"]["dimension"]["scalar"]["cells"]))

    def test_failed_batch_and_noncanonical_native_row_have_readable_diagnostics(self):
        req, rec = (read_json(EXAMPLE / name) for name in ("request.json", "native.json"))
        raw = rec["result"]["axes"]["fact"]["matrix"]
        extra = dict(raw["rows"][0], Store=None, StoreRolled=True, DayRolled=False)
        raw["rows"] = [extra, extra.copy()]
        raw["errors"] = [{"batch": 0, "message": "fixture query failure"}]
        self.evaluation = evaluate(req, rec)
        view = self.report().data["views"]["fact"]["matrix"]
        self.assertEqual(view["pass_label"], "No scorable cells")
        self.assertEqual(view["cells"][0]["batch_number"], 1)
        self.assertEqual(view["errors"], [{"batch_number": 1, "message": "fixture query failure"}])
        expected = 'Store=null, Day="2026-11-05", StoreRolled=true, DayRolled=false'
        self.assertEqual(view["extra"], [{"coordinate": expected, "row_count": 2}])
        markdown = render_markdown(self.evaluation)
        self.assertIn("Batch 1 failed", markdown)
        self.assertIn("No scorable cells", markdown)
