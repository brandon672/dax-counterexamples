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
        self.assertGreaterEqual(len(references), 10)
        self.assertIn("https://learn.microsoft.com/en-us/dax/selectedvalue-function-dax", references)
        self.assertIn("https://www.st.cs.uni-saarland.de/papers/tse2002/", references)
        self.assertIn("https://people.eecs.berkeley.edu/~sseshia/pubdir/asplos06-final.pdf", references)
        # ReportLab writes literal URI actions, one for each wrapped line of a link.
        actions = re.findall(rb"/URI\s*\(([^)]+)\)", self.pdf)
        self.assertEqual(list(dict.fromkeys(actions)), [ref.encode("ascii") for ref in references])

    def test_link_check_rejects_malformed_destinations_and_missing_files(self):
        paper.check_links("[guide](../README.md#research-papers) [report](context-search.pdf)")
        for target in ("https://example.org/`name", "https://example.org/%60name",
                       "https://example.org/a b", "https://example.org/a%20b",
                       "https://example.org/a|b", "https://example.org/%ZZ",
                       "https:///missing-host", "javascript:alert", "../missing-paper.pdf",
                       "../README.md#missing-heading", "../../../../../outside.md", ""):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "link"):
                paper.check_links(f"[citation]({target})")
        with self.assertRaisesRegex(ValueError, "link"):
            paper.verify(self.md.replace("~sseshia", "`sseshia"), self.pdf, self.mirror)

    def test_editorial_changes_do_not_require_a_new_digest(self):
        changed = self.md + "\nA reviewer can inspect the ledger behind each result.\n"
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            paper.verify(changed, self.pdf, self.mirror)

    def test_prose_figures_are_checked_even_when_tables_are_unchanged(self):
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            for page, values in paper.figures(self.tables).items():
                for value in values:
                    sections = self.md.split("\n---\n")
                    # Change only numbers in the prose. Do not pin the surrounding sentences.
                    parts = sections[page-1].splitlines(keepends=True)
                    pattern = rf"(?<![\w.]){re.escape(str(value))}(?![\w%]|\.\d)"
                    sections[page-1] = "".join(
                        line if line.startswith("|") else
                        re.sub(pattern, "999", re.sub(r"(?<=\d),(?=\d{3}\b)", "", line))
                        for line in parts)
                    with self.subTest(page=page, value=value), self.assertRaisesRegex(ValueError, "figures"):
                        paper.verify("\n---\n".join(sections), self.pdf, self.mirror)

    def test_archived_dax_must_match_both_the_text_and_the_printed_listing(self):
        title = self.md.splitlines()[0][2:]
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            for page, lines in paper.dax_excerpts().items():
                line = next(s for s in lines if "ALL(E)" in s or "SELECTEDVALUE" in s)
                with self.subTest(page=page), self.assertRaisesRegex(ValueError, "DAX excerpt"):
                    paper.verify(self.md.replace(line, line + " + 1"), self.pdf, self.mirror)
                pages = paper.pdf_pages(self.pdf, title)
                pages[page-1].remove(line)
                with self.subTest(page=page), patch.object(paper, "pdf_pages", return_value=pages), \
                        self.assertRaisesRegex(ValueError, "PDF DAX excerpt"):
                    paper.verify(self.md, self.pdf, self.mirror)

    def test_reject_table_drift_and_missing_rows(self):
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            for index, table in enumerate(self.tables, 1):
                with self.subTest(table=index), self.assertRaisesRegex(ValueError, f"table {index}"):
                    changed = self.md.replace(table, table.replace("| ", "| altered ", 1))
                    paper.verify(changed, self.pdf, self.mirror)
            with self.assertRaisesRegex(ValueError, "inventory"):
                paper.verify(self.md.replace(self.tables[-1], ""), self.pdf, self.mirror)

    def test_reject_invalid_stale_or_mismatched_pdf(self):
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            with self.assertRaisesRegex(ValueError, "Pages PDF"):
                paper.verify(self.md, self.pdf, self.mirror[:-1])
            with self.assertRaisesRegex(ValueError, "PDF title"):
                paper.verify("# New title\n" + self.md.split("\n", 1)[1], self.pdf, self.mirror)
            with self.assertRaisesRegex(ValueError, "PDF links"):
                paper.verify(self.md.replace("~sseshia", "~another"), self.pdf, self.mirror)
            for invalid in (b"%PDF-1.4\n%%EOF", self.pdf[:-100], self.pdf + b"x",
                            self.pdf.replace(b"/Count 9 /Kids", b"/Count 8 /Kids"),
                            self.pdf.replace(b"/Author (Hongyu", b"/Author (Nobody")):
                with self.subTest(size=len(invalid)), self.assertRaisesRegex(ValueError, "PDF"):
                    paper.verify(self.md, invalid, invalid)

    def test_read_printed_headers_cells_and_figures_independently_of_markdown(self):
        title = self.md.splitlines()[0][2:]
        with patch.object(paper, "evidence_tables", return_value=self.tables):
            for n, old, new in [(1, "Slots", "Tasks"), (4, "0.9601", "0.9602"),
                                (5, "34,141", "34,142")]:
                pages = paper.pdf_pages(self.pdf, title)
                page = pages[n - 1]
                i = next(i for i, run in enumerate(page) if old in run)
                page[i] = page[i].replace(old, new)
                with self.subTest(run=old), patch.object(paper, "pdf_pages", return_value=pages), \
                        self.assertRaisesRegex(ValueError, "PDF (table|page)"):
                    paper.verify(self.md, self.pdf, self.mirror)
