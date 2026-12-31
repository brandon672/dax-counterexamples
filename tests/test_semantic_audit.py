"""Ensure publication files and case claims agree with the archived units of analysis."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/papers"))
try:
    import semantic_audit as audit
finally:
    sys.path.pop(0)


def release_claims():
    """Use the same derived tables as the printed article for the public summaries."""
    tables, _, _ = audit.results()
    _, n, point, relation, _, _, _, union, _ = audit.cells(tables[3])[1]
    _, _, _, _, discrepancy, missed, _ = audit.cells(tables[4])[1]
    schedule = {row[0]: row for row in audit.cells(tables[5])[1:]}
    a, r = schedule["Adaptive"], schedule["Round robin"]
    _, scalar, mixed = audit.cells(tables[8])
    _, _, definitions, supported, _, enrolled = audit.cells(tables[13])[1]
    if not (float(a[1]) < float(r[1]) and float(a[3]) > float(r[3])
            and scalar[1] == mixed[1] and supported == enrolled == "0"):
        raise ValueError("Review the release interpretation")
    return [
        f"On archived drafts, scalar checks flagged {point}/{n} known faults and cross-filter relations "
        f"flagged {relation}/{n}. Together they flagged {union}/{n}, yet missed {missed}/{discrepancy} discrepant probes.",
        f"With relations alone, adaptive search averaged {a[1]} probes to a first hit and round robin averaged "
        f"{r[1]}. Rescoring the same orders with both checks reversed the ranking ({a[3]} versus {r[3]}). "
        "Each mean covers reachable drafts only.",
        f"At {scalar[1]} native requests per arm, replacing some filter probes with matrix queries raised "
        f"detection from {scalar[3]} to {mixed[3]} planted faults on a development panel.",
        f"EXT-1 extracted {definitions} measure definitions. None passed the preregistered reconstruction "
        "criteria, so external detection and false-alarm rates remain unknown.",
        "The developer study is a protocol only. No participants have been recruited or measured.",
    ]


class SemanticAuditTests(unittest.TestCase):
    def test_release_findings_and_navigation(self):
        for path in ("README.md", "docs/index.html"):
            page = (ROOT / path).read_text("utf8")
            for statement in release_claims():
                self.assertIn(statement, page, path)
            for item in ("v3.2.0", "2026-12-31", "python studies/papers/semantic_audit.py --replay",
                         "semantic-audit.pdf", "context-search.pdf", "dax-counterexample-lab.pdf"):
                self.assertIn(item, page, path)
        self.assertIn("v3.2.0", (ROOT / "docs/context-search.html").read_text("utf8"))
        self.assertIn("No participant data contributed", self.md)

    @classmethod
    def setUpClass(cls):
        cls.md = audit.PAPER.with_suffix(".md").read_text("utf8")
        cls.pdf = audit.PAPER.with_suffix(".pdf").read_bytes()

    def test_check_printed_paper_and_mirror(self):
        audit.verify(self.md, self.pdf, audit.SITE.read_bytes())
        self.assertEqual(len(audit.results()[0]), 14)

    def test_forbid_unverified_or_moved_results(self):
        for old, changed in (("10 of 11", "11 of 11"), ("190 of 528", "180 of 528"),
                             ("| 112/600 |", "| 222/600 |"), ("| 9/9 |", "| 8/9 |"),
                             ("| All | 49 | 8 |", "| All | 49 | 7 |"),
                             ("| 493 | 0 | 146 |", "| 493 | 1 | 146 |"),
                             ("* 2,", "* 3,"), ("No detector saw", "20 detectors saw")):
            self.assertIn(old, self.md)
            with self.subTest(old=old), self.assertRaises(ValueError):
                audit.check_text(self.md.replace(old, changed, 1))

    def test_free_to_edit_prose_but_rebuild_pdf(self):
        revised = self.md.replace("A fixed set", "A selected set")
        self.assertNotEqual(revised, self.md)
        audit.check_text(revised)
        with self.assertRaisesRegex(ValueError, "body mismatch"):
            audit.verify(revised, self.pdf, self.pdf)
        with self.assertRaisesRegex(ValueError, "Pages copy"):
            audit.verify(self.md, self.pdf, self.pdf[:-1])

    def test_study_is_a_schedule_without_outcomes(self):
        folder = ROOT / "studies/developer-study"
        self.assertEqual(len((folder / "observations.csv").read_text().splitlines()), 1)
        subprocess.run([sys.executable, "-B", str(folder / "design.py"), "--check"],
                       cwd=ROOT, check=True, capture_output=True)
