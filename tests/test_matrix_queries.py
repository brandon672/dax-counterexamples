import unittest

if not __package__:
    import _checkout

from daxlab import input_hash
from ledger_model import MAX_ROWS, lock, make_case, template
from matrix_queries import SCALAR_BATCH_SIZE, build_request, coordinate_batches


def sale(line, store='东"店', day="2025-05-06"):
    return {"LineID": line, "Store": store, "SaleDate": day, "Revenue": 0, "Cost": 7}


class MatrixQueryTests(unittest.TestCase):
    def test_request_is_bound_to_full_revision_without_inlining_user_formula(self):
        draft = template("07")
        draft["tables"]["Sales"] = [sale(-9), sale(2), sale(5, '南店', "2025-05-07")]
        envelope = lock(draft)
        formula = "DIVIDE(SUM(Sales[Revenue]), 37)"
        request = build_request(envelope, formula, ["dimension", "fact"])
        self.assertEqual(request["formula"], formula)
        self.assertEqual(request["ledger_lock_sha256"], envelope["history"][-1]["digest"])
        self.assertEqual(request["case"], make_case(draft))
        self.assertEqual(request["case"]["tables"]["Sales"], draft["tables"]["Sales"])
        for axis, date_col in (("fact", "'Sales'[SaleDate]"), ("dimension", "'D'[Date]")):
            layout = request["queries"][axis]
            matrix, = layout["matrix"]
            scalar, = layout["scalar"]
            self.assertIn(f"""ROLLUPADDISSUBTOTAL('Sales'[Store], "StoreRolled", {date_col}, "DayRolled")""", matrix)
            self.assertIn(f"KEEPFILTERS({date_col} IN", scalar)
            self.assertIn("'Sales'[Store] IN {" + '"东""店"}', scalar)
            self.assertIn("IGNORE(", matrix)
            self.assertIn("[Candidate]", matrix)
            self.assertNotIn(formula, matrix + scalar)
        draft["scopes"][0]["expect"]["reason"] = "事后解释"
        revised = build_request(lock(draft, envelope), formula, ["dimension", "fact"])
        self.assertEqual(revised["queries"], request["queries"])
        self.assertNotEqual(input_hash(revised), input_hash(request))

    def test_empty_and_no_transaction_members_do_not_enter_the_query_domain(self):
        draft = template("07")
        draft["scopes"][0]["store"] = "无交易店"
        self.assertEqual(build_request(lock(draft), "0", ["fact"])["queries"],
                         {"fact": {"matrix": [], "scalar": []}})
        draft["tables"]["Sales"] = [sale(11), sale(12)]
        self.assertEqual(coordinate_batches(draft["tables"]["Sales"]),
                         [[('东"店', "2025-05-06", False, False),
                           ('东"店', None, False, True), (None, None, True, True)]])
        request = build_request(lock(draft), "0", ["fact"])
        self.assertNotIn("无交易店", request["queries"]["fact"]["scalar"][0])

    def test_batch_limits_and_typed_single_member_tail(self):
        draft = template("07")
        # Twelve stores, each on one day, produce exactly 25 coordinates.
        draft["tables"]["Sales"] = [sale(i, f"店{i}") for i in range(12)]
        scalar = build_request(lock(draft), "1", ["fact"])["queries"]["fact"]["scalar"]
        self.assertEqual(len(scalar), 2)
        self.assertNotIn("UNION(", scalar[-1])
        self.assertIn('"StoreRolled", TRUE(), "DayRolled", TRUE()', scalar[-1])
        draft["tables"]["Sales"] = [sale(i, f"店{i}") for i in range(MAX_ROWS)]
        batches = coordinate_batches(draft["tables"]["Sales"])
        keys = [key for batch in batches for key in batch]
        self.assertEqual(len(set(keys)), MAX_ROWS * 2 + 1)
        self.assertLessEqual(max(map(len, batches)), SCALAR_BATCH_SIZE)
        request = build_request(lock(draft), "1", ["dimension"])
        self.assertEqual(len(request["queries"]["dimension"]["scalar"]), len(batches))

    def test_rejects_tampered_lock_wrong_task_and_unsupported_axes(self):
        envelope = lock(template("07"))
        for axes in ([], ["fact", "fact"], "fact", ["Date"], [None]):
            with self.subTest(axes=axes), self.assertRaises(ValueError):
                build_request(envelope, "1", axes)
        for formula in (None, " ", "😀" * 32769):
            with self.subTest(formula_type=type(formula)), self.assertRaises(ValueError):
                build_request(envelope, formula, ["fact"])
        with self.assertRaises(ValueError):
            build_request(lock(template("05")), "1", ["fact"])
        envelope["history"][-1]["draft"]["title"] = "修改未锁定"
        with self.assertRaises(ValueError):
            build_request(envelope, "1", ["fact"])
