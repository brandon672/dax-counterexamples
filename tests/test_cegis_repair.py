"""The prospective repair protocol has no network or inference command."""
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
        if Path(args[0]).name not in ("cegis-screens.json", "requests.json"):
            raise AssertionError(args)
sys.addaudithook(audit)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
assert not set(sys.modules).intersection(("study", "context_native", "core_tasks", "advanced_tasks",
                                         "minimize_native", "minimize_cases"))
"""
        with TemporaryDirectory() as tmp:
            cmd = [sys.executable, "-B", "-I", "-c", program, str(script), "dry-run", "--json"]
            result = json.loads(subprocess.check_output(cmd, cwd=tmp))
            self.assertEqual(result, protocol.dry_run())
            bad = subprocess.run(cmd[:-2] + ["send"], capture_output=True, cwd=tmp)
            self.assertEqual(bad.returncode, 2)

    def test_screen_projection_preserves_all_original_planned_prompts(self):
        # Fingerprints from the protocol before the joint proof archive was consolidated.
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
                         "36573cab4a38b4d470b349854b8c3c4c6cae04fefea55cfe87b8fadad90e5020")

    def test_quote_and_caps(self):
        q = protocol.dry_run()
        self.assertEqual([q[a]["calls"] for a in protocol.ARMS], [14, 14, 14])
        self.assertEqual(q["total"], dict(calls=42, estimated_input=29186, estimated_output=4452,
                                          input_limit=418956, output_limit=43008,
                                          estimated_nusd=18797600, reserved_nusd=236395200))
        self.assertEqual(protocol.dry_run(protocol.LOCAL)["total"]["reserved_nusd"], 0)
        self.assertEqual(protocol.dry_run("original")["total"]["estimated_nusd"], 51616800)
        self.assertEqual(protocol.dry_run(protocol.FULL)["total"]["estimated_nusd"], 93988000)
        trial = protocol.Trial(next(iter(self.jobs.values())), "numeric")
        trial.incumbent = "ä" * protocol.INPUT_LIMIT
        with self.assertRaisesRegex(ValueError, "reservation"):
            trial.request()

    def test_three_feedback_conditions_share_only_original_and_screen(self):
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
                data[arm] = json.loads(request["input"].splitlines()[-1])
            self.assertEqual(set(data["numeric"]), {"screen_scope", "errors"})
            self.assertIn("pool.initial", data["unreduced"])
            self.assertIn("screen_tables", data["unreduced"])
            self.assertNotIn("pool.case", data["unreduced"])
            self.assertNotIn("pool.initial", data["guarded"])
            self.assertNotIn("screen_tables", data["guarded"])
            self.assertEqual(data["guarded"]["pool.case"]["law"], job["cases"]["pool.case"]["axiom"])
            if job["task"]["id"] == "09":
                self.assertEqual(len(data["guarded"]["pool.case"]["views"]), 3)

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
        with patch.object(protocol, "_heldout_evaluator", side_effect=AssertionError("Early opening")):
            with self.assertRaisesRegex(ValueError, "complete paired"):
                protocol.final_scores({}, None)
            for trial in trials.values():
                trial.advance("v1", lambda j, _: j["initial"])
            with self.assertRaisesRegex(ValueError, "closed"):
                protocol.final_scores(trials, None)
            for trial in trials.values():
                trial.advance("v2", lambda j, _: j["initial"])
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
