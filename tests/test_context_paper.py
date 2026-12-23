"""The report must describe the sealed recordings, including negative results."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location("paper_check", ROOT / "studies/papers/check_context.py")
paper = module_from_spec(SPEC)
SPEC.loader.exec_module(paper)


class ContextPaperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.md = paper.PAPER.with_suffix(".md").read_text(encoding="utf8")
        cls.pdf = paper.PAPER.with_suffix(".pdf").read_bytes()
        cls.mirror = (ROOT / "docs/context-search.pdf").read_bytes()
        cls.tables = paper.evidence_tables()

    def test_recompute_seven_tables_and_verify_public_copy(self):
        self.assertEqual(len(self.tables), 7)
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            paper.verify(self.md, self.pdf, self.mirror)

    def test_reference_destinations_survive_typesetting(self):
        references = re.findall(r"\]\((https://[^)]+)\)", self.md)
        self.assertEqual(len(references), 10)
        self.assertEqual(references[1], "https://learn.microsoft.com/en-us/dax/selectedvalue-function-dax")
        self.assertEqual(references[6], "https://www.st.cs.uni-saarland.de/papers/tse2002/")
        self.assertEqual(references[7], "https://people.eecs.berkeley.edu/~sseshia/pubdir/asplos06-final.pdf")
        # ReportLab writes literal URI actions, one for each wrapped line of a link.
        actions = re.findall(rb"/URI\s*\(([^)]+)\)", self.pdf)
        self.assertEqual(list(dict.fromkeys(actions)), [ref.encode("ascii") for ref in references])

    def test_link_check_rejects_malformed_destinations_and_missing_files(self):
        paper.check_links("[guide](../README.md#typesetting) [report](context-search.pdf)")
        for target in ("https://example.org/`name", "https://example.org/%60name",
                       "https://example.org/a b", "https://example.org/a%20b",
                       "https://example.org/a|b", "https://example.org/%ZZ",
                       "https:///missing-host", "javascript:alert", "../missing-paper.pdf",
                       "../../../../../outside.md", ""):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "link"):
                paper.check_links(f"[citation]({target})")
        with self.assertRaisesRegex(ValueError, "link"):
            paper.verify(self.md.replace("~sseshia", "`sseshia"), self.pdf, self.mirror)

    def test_reject_table_drift_missing_rows_or_unreviewed_copies(self):
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            for index, table in enumerate(self.tables, 1):
                with self.subTest(table=index), self.assertRaisesRegex(ValueError, f"table {index}"):
                    changed = self.md.replace(table, table.replace("| ", "| altered ", 1))
                    paper.verify(changed, self.pdf, self.mirror)
            with self.assertRaisesRegex(ValueError, "inventory"):
                paper.verify(self.md.replace(self.tables[-1], ""), self.pdf, self.mirror)
            with self.assertRaisesRegex(ValueError, "reviewed source"):
                paper.verify(self.md + "Extra claim", self.pdf, self.mirror)
            with self.assertRaisesRegex(ValueError, "Pages PDF"):
                paper.verify(self.md, self.pdf, self.mirror[:-1])
            with self.assertRaisesRegex(ValueError, "reviewed source"):
                paper.verify(self.md, self.pdf + b"x", self.pdf + b"x")
