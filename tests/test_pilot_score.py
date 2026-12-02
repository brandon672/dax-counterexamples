from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from bench_data import reference
from daxlab import input_hash, read_json
from experiment import ROOT
from ledger_model import lock
from pilot_score import COHORT, STRATEGIES, aggregate, evaluate


def fixture_recording(request):
    cells = []
    for task in request["tasks"]:
        case, = task["cases"]
        for formula in request["formulas"]:
            if formula["task"] == task["id"]:
                for scope in case["scopes"]:
                    cells.append({"case": case["id"], "scope": scope["id"], "formula": formula["id"],
                                  "value": reference(task["id"], case, scope)})
    return {"input_sha256": input_hash(request), "recorded_utc": "fixture",
            "result": {"engine": "test fixture", "version": "test", "cells": cells, "errors": []}}


class PilotScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calibration = read_json(COHORT.parent / "internal-check.json")
        cls.locks = {k: read_json(ROOT / "examples" / "ledgers" / name / "lock.json")
                     for k, name in (("07", "margin"), ("05", "receipts"))}
        cls.scored, _ = evaluate(cls.locks, cls.calibration["native"])

    def test_internal_cells_reproduce_frozen_request_and_observations(self):
        with patch("pilot_score.run_engine", return_value=self.calibration["native"]) as native:
            result, _ = evaluate(self.locks)
        native.assert_called_once_with(self.calibration["request"])
        self.assertEqual(result, self.scored)
        actual = []
        for ledger in result["ledgers"]:
            for cell in ledger["cells"]:
                for sample, arms in cell["candidates"].items():
                    actual.append({"task": ledger["task"], "scope": cell["id"], "sample": sample,
                                   "state": cell["state"], "python": cell["python"], "gold": cell["gold"],
                                   "expected": cell["expect"], "statuses": {a: v["score"] for a, v in arms.items()},
                                   "values": {a: {k: x for k, x in v.items() if k != "score"}
                                              for a, v in arms.items()}})
        self.assertEqual(actual, self.calibration["paired_cells"])

    def test_paired_denominators_and_whole_ledger_passes(self):
        ledgers = self.scored["ledgers"]
        overall = aggregate(ledgers)
        for arm, correct, gained, lost, all_pass, gained_all, lost_all in (
                ("original", 4, 0, 0, 1, 0, 0), ("all_zero", 4, 2, 2, 1, 1, 1),
                ("guarded", 5, 1, 0, 2, 1, 0)):
            stats = overall[arm]
            self.assertEqual([stats[k] for k in ("eligible", "pass", "error", "original_pass",
                                                 "original_fail", "newly_pass", "newly_fail", "evaluable_pairs",
                                                 "all_pass", "gained_all", "lost_all")],
                             [8, correct, 2, 4, 4, gained, lost, 4, all_pass, gained_all, lost_all])
        sample = "initial-qwen-coder-7b-05"
        individual = aggregate(ledgers, sample)
        expected = self.calibration["summary"]["by_formula"][sample]
        for arm in STRATEGIES:
            self.assertEqual({k: individual[arm][k] for k in expected[arm]}, expected[arm])
            self.assertEqual(individual[arm]["evaluable_pairs"], 1)

    def test_repeated_filter_ids_retain_original_reasons_and_reference_decisions(self):
        draft = deepcopy(self.locks["05"]["history"][-1]["draft"])
        first, _, second = draft["scopes"]
        repeat = {**first, "id": "same-answer", "expect": {**first["expect"], "reason": "Different reason"}}
        changed = {**second, "id": "changed-answer",
                   "expect": {"kind": "number", "value": second["expect"]["value"] + 1, "reason": "Recount"}}
        draft["scopes"] = [first, second, repeat, changed]
        with patch("pilot_score.run_engine", side_effect=fixture_recording) as native:
            result, rec = evaluate({"05": lock(draft)})
        self.assertEqual({f["task"] for f in native.call_args.args[0]["formulas"]}, {"05"})
        ledger, = result["ledgers"]
        cells = ledger["cells"]
        self.assertEqual([c["state"] for c in cells], ["eligible", "duplicate_conflict", "duplicate", "duplicate"])
        self.assertEqual([c["initial_state"] for c in cells], ["eligible"] * 3 + ["human_disagreement"])
        self.assertEqual([c["duplicate_of"] for c in cells], [None, None, first["id"], second["id"]])
        self.assertEqual([c["expect"] for c in cells], [s["expect"] for s in draft["scopes"]])
        self.assertEqual(cells[2]["rows"], cells[0]["rows"])
        self.assertTrue(all(o["score"] == "excluded" for c in cells[1:]
                            for arms in c["candidates"].values() for o in arms.values()))
        self.assertEqual(aggregate([ledger])["original"]["eligible"], 2)
        self.assertEqual(result, evaluate({"05": lock(draft)}, rec)[0])

    def test_no_evaluable_filter_has_no_pass_or_rate(self):
        draft = deepcopy(self.locks["07"]["history"][-1]["draft"])
        one = draft["scopes"][0]
        # A number and explicit BLANK are distinct expectations for the same month and store.
        expected = {"kind": "blank", "value": None, "reason": "Blank"}
        numeric = {"kind": "number", "value": 0, "reason": "Zero"}
        draft["scopes"] = [{**one, "expect": expected}, {**one, "id": "other", "expect": numeric}]
        with patch("pilot_score.run_engine", side_effect=fixture_recording):
            result, _ = evaluate({"07": lock(draft)})
        for rows in ([], result["ledgers"]):
            for stats in aggregate(rows).values():
                self.assertEqual([stats[k] for k in ("eligible", "pass", "evaluable_pairs", "all_pass",
                                                      "gained_all", "lost_all")], [0] * 6)
                for k in ("pass_rate", "gain_rate_on_previously_failed", "harm_rate_on_previously_passed"):
                    self.assertIsNone(stats[k])

    def test_replay_rejects_another_lock_incomplete_or_malformed_recording(self):
        prior = self.locks["05"]
        draft = deepcopy(prior["history"][-1]["draft"])
        draft["scopes"][0]["expect"]["reason"] = "New reasoning, same transactions"
        new_locks = {**self.locks, "05": lock(draft, prior)}
        with self.assertRaisesRegex(ValueError, "inputs"):
            evaluate(new_locks, self.calibration["native"])
        rec = deepcopy(self.calibration["native"])
        rec["result"]["cells"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            evaluate(self.locks, rec)
        with self.assertRaises(ValueError):
            evaluate(self.locks, {})
        with self.assertRaises(ValueError):
            evaluate({"07": prior})

    def test_changed_frozen_manifest_rejected_before_native_execution(self):
        import json
        manifest = read_json(COHORT)
        entry = manifest["entries"][0]
        entry["guarded"] = entry["original"]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cohort.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with patch("pilot_score.COHORT", path), patch("pilot_score.run_engine") as native:
                with self.assertRaisesRegex(ValueError, "cohort digest"):
                    evaluate(self.locks)
                native.assert_not_called()
