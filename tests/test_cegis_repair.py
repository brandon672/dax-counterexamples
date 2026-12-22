"""Public-only tests for the four-arm protocol, budget and selection barrier."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/context-search"))
import cegis_repair as protocol


class RepairProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = protocol.panel()

    def test_offline_subprocess_allows_only_public_data(self):
        script = Path(protocol.__file__)
        program = """
import sys, runpy
from pathlib import Path
def audit(event, args):
    if event.startswith(("socket.", "subprocess.")):
        raise AssertionError(event)
    if event == "open" and str(args[0]).lower().endswith((".json", ".zip", ".dax")):
        allowed = {"cegis-screens.json", "requests.json"}
        if "qwen" in sys.argv:
            allowed.add("cegis-qwen.json")
        if Path(args[0]).name not in allowed:
            raise AssertionError(args)
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
# Match normal script execution while keeping the isolated process free of user paths.
sys.path.insert(0, str(Path(sys.argv[0]).parent))
runpy.run_path(sys.argv[0], run_name="__main__")
assert not set(sys.modules).intersection(("study", "context_native", "core_tasks", "advanced_tasks",
                                         "minimize_native", "minimize_cases", "cases", "daxlab"))
"""
        with TemporaryDirectory() as tmp:
            cmd = [sys.executable, "-B", "-I", "-c", program, str(script), "dry-run", "--json"]
            result = json.loads(subprocess.check_output(cmd, cwd=tmp))
            self.assertEqual(result, protocol.dry_run())
            qwen = json.loads(subprocess.check_output(
                [*cmd, "--panel", "qwen", "--model", protocol.LOCAL], cwd=tmp))
            self.assertEqual(qwen["total"]["calls"], 32)
            self.assertEqual(qwen["total"]["reserved_nusd"], 0)
            bad = subprocess.run(cmd[:-2] + ["send"], capture_output=True, cwd=tmp)
            self.assertEqual(bad.returncode, 2)

    def test_frozen_drafts_and_four_arm_identity_prompts(self):
        # The seven inputs are unchanged. Use an identity proposal for the second turn.
        planned = []
        for arm in protocol.ARMS:
            for job in self.jobs.values():
                trial = protocol.Trial(job, arm, protocol.MINI)
                for _ in range(protocol.ROUNDS):
                    planned.append(trial.request())
                    trial.advance(job["original"], lambda j, _: j["initial"])
        self.assertEqual(protocol.digest(self.jobs),
                         "38edf0723db7b983258c7283f9f107782074f12ab4591b6b2e6f923611ed1d75")
        self.assertEqual(protocol.digest(planned),
                         "60602cb267b3e5af2d609492c99c2264846b033c6c262f66becc24a5abf7fd88")

    def test_public_qwen_supplement_keeps_its_own_denominator(self):
        from cegis_qwen import jobs
        supplemental = jobs()
        self.assertEqual(set(supplemental), {"qwen-coder-7b/" + task for task in ("02", "03", "07", "09")})
        self.assertTrue(supplemental.keys().isdisjoint(self.jobs))
        for job in supplemental.values():
            self.assertEqual(job["model"], protocol.LOCAL)
            self.assertEqual(len(job["coords"]), 9)
            self.assertEqual(job["task"]["screen"]["id"], "screen")
            self.assertEqual(set(job["initial"]), set(job["targets"]))
            self.assertNotIn(protocol.ERROR, job["initial"].values())
            self.assertTrue(protocol.feedback(job, "numeric", job["initial"])["errors"])
            self.assertEqual(protocol.Trial(job, "reduced", protocol.LOCAL).request(),
                             protocol.Trial(job, "guarded", protocol.LOCAL).request())

    def test_quote_and_caps(self):
        q = protocol.dry_run()
        self.assertEqual(protocol.ARMS, ("numeric", "unreduced", "reduced", "guarded"))
        self.assertEqual([q[a]["calls"] for a in protocol.ARMS], [14] * 4)
        self.assertEqual(q["reduced"], q["guarded"])
        self.assertEqual(q["total"], dict(calls=56, estimated_input=36320, estimated_output=5936,
                                          input_limit=553856, output_limit=57344,
                                          estimated_nusd=24025600, reserved_nusd=313292800))
        self.assertEqual(protocol.check_budget(protocol.LOCAL, self.jobs)["reserved_nusd"], 0)
        self.assertEqual(protocol.check_budget(protocol.MINI, self.jobs), q["total"])
        self.assertEqual(protocol.BUDGET_NUSD, 800_000_000)
        for model in ("original", protocol.FULL):
            quote = protocol.dry_run(model)["total"]
            self.assertLess(quote["estimated_nusd"], protocol.BUDGET_NUSD)
            self.assertGreater(quote["reserved_nusd"], protocol.BUDGET_NUSD)
            with self.assertRaisesRegex(ValueError, "ceiling"):
                protocol.check_budget(model, self.jobs)
        trial = protocol.Trial(next(iter(self.jobs.values())), "numeric")
        trial.incumbent = "ä" * protocol.INPUT_LIMIT
        with self.assertRaisesRegex(ValueError, "reservation"):
            trial.request()

    def test_four_feedback_conditions_isolate_synthetic_ledger_size(self):
        self.assertEqual(len(self.jobs), 7)
        for job in self.jobs.values():
            self.assertEqual(job["task"]["screen"]["id"], "screen")
            data = {}
            for arm in protocol.ARMS:
                request = protocol.Trial(job, arm).request()
                self.assertEqual((request["model"], request["temperature"]), (protocol.MINI, 0))
                self.assertNotIn("holdout", request["input"].lower())
                self.assertNotIn("StudyReference", request["input"])
                self.assertIn(job["original"], request["input"])
                self.assertEqual(request["max_output_tokens"], protocol.OUTPUT_LIMIT)
                self.assertFalse(request["store"])
                data[arm] = json.loads(request["input"].splitlines()[-1])
            self.assertEqual(set(data["numeric"]), {"screen_scope", "errors"})
            self.assertEqual(data["guarded"], data["reduced"])
            screen = [e for e in data["numeric"]["errors"] if e[0].startswith("screen.")]
            self.assertTrue(all(len(e) == 4 and e[2] != e[3] for e in data["numeric"]["errors"]))
            labels = {name.split(".")[0] for name in job["cases"]}
            for arm, form in (("unreduced", "initial"), ("reduced", "case")):
                self.assertEqual(data[arm]["screen_scope"], data["numeric"]["screen_scope"])
                self.assertEqual(data[arm]["errors"], screen)
                self.assertEqual(set(data[arm]), labels | {"screen_scope", "errors"})
                for label in labels:
                    name = f"{label}.{form}"
                    case = job["cases"][name]
                    evidence = data[arm][label]
                    self.assertEqual(evidence["law"], case["axiom"])
                    self.assertEqual(evidence["tables"], protocol._ledger(case["tables"]))
                    self.assertEqual("right_tables" in evidence, "right_tables" in case)
                    if "right_tables" in case:
                        self.assertEqual(evidence["right_tables"], protocol._ledger(case["right_tables"]))
                    expected = [[f"{label}.{side}", case[side], job["targets"][f"{name}.{side}"],
                                 job["initial"][f"{name}.{side}"]] for side in protocol.sides(case)]
                    self.assertEqual(evidence["views"], expected)
            failed = [e for label in sorted(labels) for e in data["unreduced"][label]["views"]
                      if e[2] != e[3]]
            self.assertCountEqual(data["numeric"]["errors"], screen + failed)

    def test_guard_changes_no_prompt_until_a_proposal_is_rejected(self):
        for job in self.jobs.values():
            reduced, guarded = [protocol.Trial(job, arm) for arm in ("reduced", "guarded")]
            self.assertEqual(reduced.request(), guarded.request())
            for trial in (reduced, guarded):
                trial.advance("publicly solved", lambda j, _: j["targets"])
                self.assertFalse(trial.log[0]["rejected"])
            self.assertEqual(reduced.request(), guarded.request())
            self.assertEqual(reduced.log, guarded.log)

    def test_first_rejection_is_explained_to_next_round(self):
        job = self.jobs["openai-4.1-16384/03"]
        values = dict(job["targets"])
        values["screen.0"] = None
        for arm in protocol.ARMS:
            t = protocol.Trial(job, arm)
            t.advance("new", lambda *_: values)
            guarded = arm == "guarded"
            self.assertEqual(t.incumbent, job["original"] if guarded else "new")
            self.assertEqual(t.log[0]["rejected"], guarded)
            feedback = json.loads(t.request()["input"].splitlines()[-1])
            self.assertEqual("rejected" in feedback, guarded)
            if guarded:
                self.assertEqual(feedback["rejected"]["regressions"][0][0], "screen.0")

    def test_newly_solved_triad_and_blank_are_protected(self):
        job = self.jobs["openai-4.1-mini-16384/09"]
        trial = protocol.Trial(job, "guarded")
        trial.advance("solved", lambda *_: job["targets"])
        self.assertIn("pool.case.law", trial.protected)
        regressed = dict(job["targets"])
        regressed["pool.case.union"] = None
        trial.advance("changed", lambda *_: regressed)
        self.assertEqual(trial.incumbent, "solved")
        self.assertEqual(trial.log[-1]["regressions"], ["pool.case.law", "pool.case.union"])
        with self.assertRaisesRegex(ValueError, "closed"):
            trial.request()

    def test_fail_closed_on_runtime_error_and_incomplete_records(self):
        job = self.jobs["openai-4.1-16384/05"]
        t = protocol.Trial(job, "guarded")
        self.assertFalse(t.protected)
        t.advance("", lambda *_: self.fail("No formula was provided."))
        self.assertTrue(t.regression["execution_error"])
        with self.assertRaisesRegex(ValueError, "complete"):
            t.advance("bad", lambda *_: {})

    def test_screen_and_bank_are_native_candidate_only(self):
        job = self.jobs["openai-4.1-16384/03"]
        requests = []
        targets = list(job["targets"].values())

        class Fixture:
            def evaluate(self, request):
                requests.append(request)
                items = []
                if len(requests) == 1:
                    for e, day in job["coords"]:
                        items.append(dict(EntityKey=e, DayKey=day, EntityRolled=e is None,
                                          DateRolled=day is None, CandidateError=False,
                                          CandidateValue=targets.pop(0)))
                    items.reverse()
                else:
                    items.append(dict(CandidateError=False, CandidateValue=targets.pop(0)))
                return dict(input_sha256=protocol.digest(request),
                            result=dict(engine=protocol.ENGINE, version="fixture", definition_error=None,
                                        axes={"dimension": {"matrix": {"rows": items, "errors": []}}}))

        trial = protocol.Trial(job, "guarded")
        trial.advance_native("fixture proposal", Fixture())
        self.assertFalse(targets)
        self.assertEqual(trial.actual, job["targets"])
        self.assertTrue(all(r["reference"] is None and "IFERROR([Candidate]" in str(r) for r in requests))
        self.assertIn("ROLLUPADDISSUBTOTAL", str(requests[0]))
        self.assertEqual(requests[-2]["case"]["tables"]["Sales"], [])
        self.assertEqual(requests[-1]["case"]["tables"]["Sales"][0]["Status"], "Void")

    def test_closed_panel_required_before_private_scores(self):
        trials = {(key, a): protocol.Trial(j, a) for key, j in self.jobs.items() for a in protocol.ARMS}
        self.assertEqual(len(trials), 28)
        with patch.object(protocol, "_heldout_evaluator", side_effect=AssertionError("Early opening")):
            with self.assertRaisesRegex(ValueError, "complete paired"):
                protocol.final_scores({}, None)
            for trial in trials.values():
                trial.advance("v1", lambda j, _: j["initial"])
            with self.assertRaisesRegex(ValueError, "closed"):
                protocol.final_scores(trials, None)
            for trial in trials.values():
                trial.advance("v2", lambda j, _: j["initial"])
            without_reduced = {key: t for key, t in trials.items() if key[1] != "reduced"}
            with self.assertRaisesRegex(ValueError, "complete paired"):
                protocol.final_scores(without_reduced, None)
            with patch.object(trial, "model", protocol.LOCAL):
                with self.assertRaisesRegex(ValueError, "Unpaired"):
                    protocol.final_scores(trials, None)
            with patch.dict(trial.log[-1], rejected=True):
                with self.assertRaisesRegex(ValueError, "changed"):
                    protocol.final_scores(trials, None)
            trial.incumbent = "unlogged"
            with self.assertRaisesRegex(ValueError, "changed"):
                protocol.final_scores(trials, None)
            trial.incumbent = "v2"

        def mock_score(tid, formula):
            if formula != "v2":
                return ["pass"] * 10 + ["wrong"] * 8
            return ["error" if tid == "03" else "pass"] + ["pass"] * 17

        with patch.object(protocol, "_heldout_evaluator", return_value=mock_score):
            report = protocol.final_scores(trials, None)
        self.assertEqual(set(report["transitions"]), set(self.jobs))
        for cells in report["transitions"].values():
            self.assertEqual(set(cells), {"before", *protocol.ARMS})
            self.assertTrue(all(len(row) == 18 for row in cells.values()))
        for arm in protocol.ARMS:
            self.assertEqual(report["totals"][arm], dict(exact_solved=6, gained_cells=56,
                                                         lost_cells=1, correct_cells=125, errors=1))

    def test_infrastructure_and_invalid_values_abort_instead_of_grading(self):
        session = Mock()
        request = {"fixture": True}
        session.evaluate.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            protocol._matrix(request, session)
        session.evaluate.side_effect = None
        matrix = {"rows": [], "errors": [{"batch": 0}]}
        session.evaluate.return_value = {
            "input_sha256": protocol.digest(request),
            "result": dict(engine=protocol.ENGINE, version="fixture", definition_error=None,
                           axes={"dimension": {"matrix": matrix}})}
        self.assertIsNone(protocol._matrix(request, session)[1])
        for value, err in ((True, False), (float("inf"), False), ("0", False), (1, True), (None, 1)):
            matrix.update(errors=[], rows=[{"CandidateValue": value, "CandidateError": err}])
            with self.assertRaisesRegex(ValueError, "native value"):
                protocol._matrix(request, session)
