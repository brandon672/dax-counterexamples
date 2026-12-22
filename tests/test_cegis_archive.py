"""Verify both recorded CEGIS panels and fail closed on altered evidence."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/context-search"))
import cegis_repair as protocol
import cegis_study as audit


class CegisArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = audit._load(audit.ARCHIVE)

    def test_offline_terminal_replay_and_distinct_denominators(self):
        deny = AssertionError("Unexpected live transport.")
        with patch("socket.socket.connect", side_effect=deny), \
                patch("subprocess.Popen", side_effect=deny), \
                patch("sys.stdout", new=io.StringIO()):
            result = audit.replay()
        for panel, drafts in (("commercial", 7), ("qwen", 4)):
            stats = result["public"][panel]
            outcome = result["scores"][panel]
            self.assertEqual(len(outcome["transitions"]), drafts)
            for arm in protocol.ARMS:
                self.assertEqual(stats[arm]["calls"], 2 * drafts)
                if arm != "guarded":
                    self.assertEqual(stats[arm]["rejected"], 0)
                cells = [(x, y) for row in outcome["transitions"].values()
                         for x, y in zip(row["before"], row[arm], strict=True)]
                self.assertEqual(len(cells), 18 * drafts)
                self.assertEqual({x for x, _ in cells}, {"wrong", "pass"})
                totals = outcome["totals"][arm]
                self.assertEqual(totals["gained_cells"], sum(a != "pass" and b == "pass" for a, b in cells))
                self.assertEqual(totals["lost_cells"], sum(a == "pass" and b != "pass" for a, b in cells))
                self.assertEqual(totals["correct_cells"], sum(b == "pass" for _, b in cells))
                self.assertEqual(totals["errors"], sum(b == "error" for _, b in cells))
                self.assertEqual(totals["exact_solved"], sum(r[arm].count("pass") == 18
                                                            for r in outcome["transitions"].values()))

    def test_all_public_requests_are_rebuilt_before_opening_terminal_tape(self):
        denied = AssertionError("Opened terminal data before both panels locked.")
        with patch.object(protocol, "_heldout_evaluator", side_effect=denied):
            for field in ("inventory", "raw", "binding", "decision", "nonce", "lock"):
                docs = deepcopy(self.docs)
                branch = docs["public"]["commercial"]
                first = branch[0]
                if field == "inventory":
                    docs["public"]["qwen"].pop()
                elif field == "raw":
                    first["model"]["raw"]["response"]["choices"][0]["message"]["content"] = "0"
                elif field == "binding":
                    first["decision"]["native"][0]["input_sha256"] = "f" * 64
                elif field == "decision":
                    first["decision"]["event"]["rejected"] = True
                elif field == "nonce":
                    # An identical reduced prompt cannot substitute for a fresh draw.
                    branch[6]["model"]["raw"] = branch[4]["model"]["raw"]
                else:
                    docs["lock"]["panels"]["qwen"]["selection_sha256"] = "a" * 64
                with self.subTest(field=field), patch.object(audit, "_load", return_value=docs):
                    with self.assertRaises(ValueError):
                        audit.replay()

    def test_terminal_results_are_recomputed_and_bound_to_native_requests(self):
        for field in ("receipt", "report", "inventory", "chronology"):
            docs = deepcopy(self.docs)
            if field == "receipt":
                docs["terminal"][0]["input_sha256"] = "0" * 64
            elif field == "inventory":
                docs["terminal"].append(docs["terminal"][0])
            elif field == "chronology":
                docs["terminal"][0]["recorded_utc"] = "2000-01-01T00:00:00+00:00"
            else:
                docs["report"]["scores"]["commercial"]["totals"]["guarded"]["lost_cells"] += 1
            with self.subTest(field=field), patch.object(audit, "_load", return_value=docs):
                with self.assertRaises(ValueError):
                    audit.replay()

    def test_public_proposals_are_local_and_paired(self):
        for records in self.docs["public"].values():
            first = {}
            for record in records:
                model = record["model"]
                query = model["request"]
                self.assertNotIn("holdout", json.dumps(query).lower())
                self.assertEqual((query["model"], query["temperature"]), (protocol.LOCAL, 0))
                if model["turn"] == 1:
                    first[model["key"], model["arm"]] = query
                if model["arm"] == "guarded" and model["turn"] == 1:
                    self.assertEqual(query, first[model["key"], "reduced"])
                self.assertTrue(all(r["result"]["engine"] == protocol.ENGINE
                                    for r in record["decision"]["native"]))

    def test_post_lock_crosscheck_of_public_targets_and_qwen_minima(self):
        panels = audit.unlock(self.docs["public"], self.docs["lock"])
        from context_native import expected_value
        from cegis_qwen import PIN
        with ZipFile(protocol.HERE / "evidence.zip") as bundle:
            witnesses = json.loads(bundle.read("derived/minimal.json"))
        qwen = protocol.pinned(protocol.HERE / "cegis-qwen.json", PIN)
        proofs = {protocol.digest(w): w for w in witnesses if w["label"] == "Qwen2.5-Coder-7B"}
        for label, (jobs, _) in panels.items():
            for job in jobs.values():
                tid = job["task"]["id"]
                for key, case in job["cases"].items():
                    for side in protocol.sides(case):
                        self.assertEqual(job["targets"][key + "." + side], expected_value(tid, case, side))
                    if label == "qwen":
                        source, form = key.split(".")
                        witness = qwen[tid]["witnesses"][source]
                        proof = proofs[witness["proof_sha256"]]
                        self.assertEqual(proof[form], case)
                        self.assertEqual(proof["formula_sha256"], protocol.digest(job["original"]))

    def test_guard_rejection_preserves_the_original_and_explains_the_retry(self):
        panels = audit.unlock(self.docs["public"], self.docs["lock"])
        jobs, trials = panels["qwen"]
        key = "qwen-coder-7b/07"
        guarded = trials[key, "guarded"]
        self.assertEqual(guarded.incumbent, jobs[key]["original"])
        self.assertTrue(all(d["rejected"] for d in guarded.log))
        self.assertEqual(guarded.log[0]["expression"], trials[key, "reduced"].log[0]["expression"])
        second = next(r["model"] for r in self.docs["public"]["qwen"]
                      if (r["model"]["key"], r["model"]["arm"], r["model"]["turn"]) ==
                      (key, "guarded", 2))
        notice = json.loads(second["request"]["input"].splitlines()[-1])["rejected"]
        self.assertEqual([v[0] for v in notice["regressions"]], guarded.log[0]["regressions"])
        self.assertEqual(notice["expression"], guarded.log[0]["expression"])
