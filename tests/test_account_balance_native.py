from copy import deepcopy
import importlib.util
from pathlib import Path
import unittest

if not __package__:
    import _checkout

from daxlab import input_hash


HERE = Path(__file__).resolve().parents[1] / "studies/account-balance/native_balance.py"
SPEC = importlib.util.spec_from_file_location("account_native_fixture", HERE)
balance = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(balance)

# Engineering fixture, unrelated to any study ledger. The dormant account never reports in the window.
LEDGER = {"start": "2003-01-01", "end": "2003-01-19", "rows": [
    {"SnapshotID": i, "Account": a, "SnapshotDate": d, "Amount": v}
    for i, a, d, v in [(1, "Outside", "2002-12-21", 13), (2, 'Q"1', "2003-01-02", 40),
                        (3, 'Q"1', "2003-01-05", 9), (4, 'Q"1', "2003-01-07", -7),
                        (5, "Q2", "2003-01-02", 12), (6, "Q2", "2003-01-05", 2),
                        (7, "Q2", "2003-01-11", 0), (8, "Q2", "2002-12-19", 500)] ]}
ANSWERS = {
    ('Q"1', "2003-01-02"): (40,[2]), ('Q"1', "2003-01-05"): (9,[3]),
    ('Q"1', "2003-01-07"): (-7,[4]), ('Q"1', None): (-7,[2,3,4]),
    ("Q2", "2003-01-02"): (12,[5]), ("Q2", "2003-01-05"): (2,[6]),
    ("Q2", "2003-01-11"): (0,[7]), ("Q2", None): (0,[5,6,7]),
    (None, None): (-7,[2,3,4,5,6,7]),
}


def fake_record():
    rows = []
    for (account, day), (value, ids) in ANSWERS.items():
        rows.append({"Account": account, "Day": day, "AccountRolled": account is None,
                     "DayRolled": day is None, "RowsPresent": len(ids), "SnapshotIDs": ",".join(map(str, ids)),
                     "VisibleDays": 1 if day else 19, "FirstVisible": day or LEDGER["start"],
                     "LastVisible": day or LEDGER["end"], "ScopeValue": 10*bool(account)+bool(day),
                     "ReferenceValue": value, "CandidateValue": value, "CandidateError": False})
    probe = {"Account": "Outside", "RowsPresent": None, "SnapshotIDs": None, "VisibleDays": 19,
             "FirstVisible": LEDGER["start"], "LastVisible": LEDGER["end"], "ScopeValue": 0,
             "ReferenceValue": None, "CandidateValue": None, "CandidateError": False}
    return {"input_sha256": input_hash(balance.build_request(LEDGER, "1")), "recorded_utc":"2003-02-01",
            "result": {"engine": balance.ENGINE, "version": "engineering", "definition_error": None,
                       "axes":{"dimension":{"matrix":{"rows":rows, "errors":[]},
                                            "scalar":{"rows":[probe],"errors":[]}}}}}


class AccountBalanceTests(unittest.TestCase):
    def test_hand_checked_values_and_window(self):
        native = fake_record()
        evaluation = balance.score(LEDGER, "1", native)
        self.assertEqual({(r["account"],r["day"]):r["expected"] for r in evaluation["cells"]},
                         {k:v[0] for k,v in ANSWERS.items()})
        self.assertTrue(all(c["state"] == "pass" for c in [*evaluation["cells"], evaluation["boundary"]]))
        self.assertIsNone(evaluation["boundary"]["expected"])
        views = native["result"]["axes"]["dimension"]
        views["scalar"]["rows"][0]["CandidateValue"] = 0
        views["matrix"]["rows"][0].update(CandidateValue=None, CandidateError=True)
        scored = balance.score(LEDGER, "1", native)
        self.assertEqual(scored["boundary"]["state"], "wrong")
        self.assertEqual(scored["cells"][0]["state"], "candidate_error")

    def test_native_evidence_cannot_drift(self):
        for change in (
            lambda v:v["scalar"]["rows"][0].update(Account="other"),
            lambda v:v["matrix"]["rows"][0].update(SnapshotIDs="2,8"),
            lambda v:v["matrix"]["rows"][0].update(FirstVisible="2003-01-01"),
            lambda v:v["matrix"]["rows"][0].update(VisibleDays=9),
            lambda v:v["matrix"]["rows"][0].update(ScopeValue=0),
            lambda v:v["matrix"]["rows"][-1].update(ReferenceValue=0),
            lambda v:v["matrix"]["rows"].append(v["matrix"]["rows"][0]),
            lambda v:v["matrix"]["rows"].pop(),
            lambda v:v["scalar"]["errors"].append({"batch": 0}),
        ):
            native = fake_record()
            change(native["result"]["axes"]["dimension"])
            with self.assertRaises(ValueError):
                balance.score(LEDGER, "1", native)
        with self.assertRaises(ValueError):
            balance.score(LEDGER, "2", fake_record())
        ledger = deepcopy(LEDGER)
        ledger["rows"].append(dict(ledger["rows"][1], SnapshotID=100))
        with self.assertRaises(ValueError):
            balance.build_request(ledger,"1")
