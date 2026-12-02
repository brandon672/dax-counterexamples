"""Replay the independent, single-day store close acceptance example."""
from copy import deepcopy
import unittest

if not __package__:
    import _checkout

from daxlab import read_json
from examples import daily_close


class DailyCloseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.req = daily_close.request()
        cls.record = read_json(daily_close.ARCHIVED)

    def test_only_received_transactions_can_turn_missing_data_into_a_number(self):
        rows = {r["store"]: r for r in daily_close.compare(self.req, self.record)}
        self.assertEqual([rows[k]["transactions_only"] for k in "ABCD"], [2, 0, 0, 1])
        self.assertEqual([rows[k]["status_first"] for k in "ABCD"], [2, 0, None, None])
        self.assertEqual([rows[k]["report_display"] for k in "ABCD"], ["2", "0", "Pending confirmation", "Pending confirmation"])
        self.assertEqual([rows[k]["transactions"] for k in "ABCD"], [3, 0, 0, 1])
        self.assertEqual([rows[k]["complete"] for k in "ABCD"], [True, True, False, False])

    def test_observations_must_match_the_request_and_cover_every_measure_store_pair(self):
        self.assertEqual(len(self.record["result"]["cells"]), 8)
        changed = deepcopy(self.req)
        changed["tasks"][0]["cases"][0]["tables"]["StoreClose"][2]["IsComplete"] = 1
        with self.assertRaisesRegex(ValueError, "Recorded inputs disagree"):
            daily_close.compare(changed, self.record)
        incomplete = deepcopy(self.record)
        incomplete["result"]["cells"].pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            daily_close.compare(self.req, incomplete)

    def test_native_error_or_wrong_value_cannot_count_as_a_pending_store(self):
        key = {"formula": "status-first", "case": daily_close.CASE, "scope": "D"}
        for inject_error in (False, True):
            bad = deepcopy(self.record)
            cell = next(row for row in bad["result"]["cells"] if all(row[k] == v for k, v in key.items()))
            if inject_error:
                bad["result"]["cells"].remove(cell)
                bad["result"]["errors"].append({**key, "message": "Fixture execution failed"})
            else:
                cell["value"] = 0
            with self.assertRaises(ValueError):
                daily_close.compare(self.req, bad)
