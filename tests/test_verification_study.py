"""Offline checks on actual Tabular batches, failure subtypes and deletion proofs."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from axiom_study import Receipts
from bounded_native import _panel_request, audit_panel
from context_evidence import component
from context_bounded import ledgers, selections
import context_native
from context_reduce import components, failure_signature, restrict
from daxlab import input_hash
import verification_study as evidence


class NativeCertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bounded = component("bounded", index=evidence.BOUNDED)
        cls.minimal = component("minimal", index=evidence.BUNDLE)
        cls.formulas = {(f["task"], f["label"]): f for f in evidence.search_study.formulas()}

    def test_real_batch_disallows_lost_selection_or_moved_row(self):
        choices = selections("07")
        view = {"tables": ledgers("07", 3)[0], **{f"v{i:03d}": c for i, c in enumerate(choices)}}
        panel = [f for f in self.formulas.values() if f["task"] == "07"]
        key = input_hash(_panel_request("07", panel, view))
        for change in ("remove", "swap", "formula"):
            receipt = deepcopy(self.bounded["receipts"][key])
            rows = receipt["result"]["axes"]["dimension"]["matrix"]["rows"]
            self.assertEqual(len(rows), 9 * len(panel))
            if change == "remove":
                rows.pop()
            elif change == "formula":
                rows[0], rows[9] = rows[9], rows[0]
            else:
                rows[0], rows[1] = rows[1], rows[0]
            altered = {**self.bounded["receipts"], key: receipt}
            with self.assertRaises(ValueError):
                audit_panel("07", panel, Receipts(recorded=altered))

    def test_reference_scope_and_digest_are_reconstructed(self):
        sample = next(r for r in self.bounded["results"] if r["task"] == "03" and r["group"] == "reference")
        panel = [f for f in self.formulas.values() if f["task"] == "03"]
        observed = Receipts(recorded=self.bounded["receipts"])
        row = audit_panel("03", panel, observed)[0]
        self.assertEqual(row["certificate"], sample["certificate"])
        self.assertEqual(row["certificate"]["counts"]["laws"], 823)
        self.assertEqual(row["certificate"]["scope"]["raw_ledgers"], 455)
        self.assertEqual(row["certificate"]["scope"]["canonical_ledgers"], 131)
        self.assertTrue(row["certificate"]["scope"]["nullable_customer"])
        first = next(iter(observed.used))
        altered = observed.used.copy()
        altered[first] = dict(altered[first], recorded_utc="changed")
        modified = audit_panel("03", panel, Receipts(recorded=altered))[0]
        self.assertNotEqual(modified["certificate"]["receipts_sha256"],
                            row["certificate"]["receipts_sha256"])

    def test_real_draft_missed_by_laws_is_rescued_and_reduced(self):
        f = self.formulas["03", "GPT-4.1"]
        self.assertEqual((Path(evidence.ROOT) / "examples/empty-paid-set.dax").read_text("utf8").strip(),
                         f["expression"].strip())
        rows = {r["source"]: r for r in self.minimal["results"]
                if r["task"] == "03" and r["label"] == f["label"]}
        self.assertEqual(rows["pool"]["signature"]["state"], "oracle_only_discrepancy")
        bounded = rows["bounded"]
        self.assertEqual(bounded["signature"]["state"], "metamorphic_violation")
        self.assertEqual(bounded["signature"]["axiom"], "irrelevant_row_invariance")
        self.assertEqual([c["actual"] for c in bounded["after"]["cells"]], [0, None])
        deny = AssertionError("A law-only reduction consulted a reference")
        with patch.object(context_native, "_reference", side_effect=deny), \
                patch.object(context_native, "expected_value", side_effect=deny):
            job = evidence._job(f, "bounded", bounded["initial"], "metamorphic_violation")
            replayed = evidence._prove(job, Receipts(recorded=self.minimal["receipts"]))
        self.assertEqual(replayed, bounded)

    def test_unselected_store_breaks_daily_weight_identity_in_bounded_triad(self):
        rows = {r["source"]: r for r in self.minimal["results"]
                if r["task"] == "04" and r["label"] == "GPT-4.1 mini"}
        self.assertEqual(rows["pool"]["signature"]["state"], "oracle_only_discrepancy")
        witness = rows["bounded"]
        self.assertEqual(witness["signature"], dict(state="metamorphic_violation",
                                                     axiom="weighted_partition_identity", kind="above"))
        after, case = witness["after"], witness["case"]
        self.assertEqual(case["union"]["entities"], ["A"])
        self.assertEqual([(r["Entity"], r["Revenue"]) for r in case["tables"]["Sales"]],
                         [("A", -1), ("A", -1), ("B", 0)])
        self.assertEqual(after["weights"], [1, 1])
        a, b, combined = [c["actual"] for c in after["cells"]]
        self.assertEqual((a, b), (-1, -0.5))
        self.assertAlmostEqual(combined, -2 / 3)
        self.assertLessEqual(a, combined)
        self.assertLessEqual(combined, b)
        self.assertGreater(combined, (a + b) / 2)
        self.assertEqual(len(witness["trace"]["certificate"]), 7)

    def test_every_certificate_excludes_each_single_deletion(self):
        kinds = Counter()
        for row in self.minimal["results"]:
            trace = row["trace"]
            self.assertEqual(failure_signature(row["before"]), failure_signature(row["after"]))
            self.assertEqual(trace["minimal"], components(row["case"]))
            self.assertEqual([slot["removed"] for slot in trace["certificate"]], trace["minimal"])
            kinds["triad" if "union" in row["case"] else "pair"] += 1
            kinds["multi"] += len(row["case"]["tables"]) > 3
            for slot in trace["certificate"]:
                trial = trace["evaluations"][slot["evaluation"]]
                keep = [k for k in trace["minimal"] if k != slot["removed"]]
                self.assertEqual(keep, trial["remaining"])
                self.assertFalse(slot["matches"] or trial["verdict"]["matches"])
                case = restrict(row["case"], keep)
                if trial["verdict"]["reason"] == "contract_precondition_lost":
                    with self.assertRaises(ValueError):
                        context_native.validate_case(row["task"], case)
                else:
                    context_native.validate_case(row["task"], case)
                    self.assertNotEqual(failure_signature(trial["verdict"]["result"]), row["signature"])
        self.assertTrue(all(kinds[k] for k in ("triad", "pair", "multi")))
