import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if not __package__:
    import _checkout

from ledger_model import lock, template, validate_lock
from pilot_intake import HEADER, load_intake


class PilotIntakeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.locks = self.home / "locks"
        self.locks.mkdir()
        self.csv = self.home / "INTAKE.csv"

    def register(self, *rows):
        with self.csv.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, HEADER)
            writer.writeheader()
            writer.writerows(rows)

    def submission(self, person="P01", task="05", *, origin="external", seen="no"):
        draft = template(task)
        draft["author"].update(name=person, origin=origin, seen=seen)
        envelope = lock(draft)
        digest = envelope["history"][0]["digest"]
        row = dict(zip(HEADER, [person, task, "2026-12-01T10:20:00+08:00", digest, digest,
                                origin, "是", "否", "是", "本人填写", "是", "否", "否", "", ""]))
        self.save(digest, envelope)
        return row, envelope

    def save(self, digest, envelope):
        (self.locks / f"{digest}.json").write_text(json.dumps(envelope), encoding="utf-8")

    def run_intake(self, *rows, **kwargs):
        self.register(*rows)
        return load_intake(self.csv, self.locks, **kwargs)

    def test_pair_private_research_and_separate_permissions(self):
        first, _ = self.submission()
        second, _ = self.submission(task="07")
        second.update({"录入方式": "本人核对代录", "最终展示内容确认": "yes"})
        plan, authors = self.run_intake(first, second)
        self.assertEqual([r["group"] for r in plan["rows"]], ["main", "main"])
        self.assertEqual(set(authors["P01"]), {"05", "07"})
        self.assertTrue(plan["rows"][1]["display_confirmed"])
        self.assertFalse(plan["rows"][1]["public_ledger"])
        self.assertFalse(plan["rows"][1]["ledger_share"])

    def test_consent_and_unlisted_files_never_opened(self):
        no, _ = self.submission("P01")
        unknown, _ = self.submission("P02")
        no.update({"研究使用同意": "否"})
        unknown.update({"研究使用同意": "", "许可公开原账本": "是"})
        (self.locks / "unlisted.json").write_text("broken", encoding="utf-8")
        snapshots = self.home / "snapshots"
        snapshots.mkdir()
        with patch("pilot_intake.loads", side_effect=AssertionError("private file opened")):
            plan, authors = self.run_intake(no, unknown, snapshot_dir=snapshots)
        self.assertFalse(authors)
        self.assertEqual([r["group"] for r in plan["rows"]], ["excluded", "excluded"])
        self.assertEqual(list(snapshots.iterdir()), [])
        allowed, _ = self.submission("P03")
        self.assertEqual(set(self.run_intake(allowed)[1]), {"P03"})

    def test_later_refusal_protects_earlier_receipt_and_alias(self):
        first, _ = self.submission()
        no = {**first, "首次收到时间及所在时区": "2026-12-03T08:00:00Z", "研究使用同意": "否"}
        alias = {**first, "参与者代号": "second-code"}
        with patch("pilot_intake.loads", side_effect=AssertionError("withdrawn file opened")):
            plan, authors = self.run_intake(first, alias, no)
        self.assertEqual({r["group"] for r in plan["rows"]}, {"excluded"})
        self.assertFalse(authors)

    def test_first_receipt_by_instant_freezes_a_prefix_and_replays_snapshot(self):
        row, root_lock = self.submission()
        draft = validate_lock(root_lock).copy()
        draft["title"] = "交回前核对"
        frozen = lock(draft, root_lock)
        pin = frozen["history"][-1]["digest"]
        draft["title"] = "揭示后修订"
        later = lock(draft, frozen)
        tail = later["history"][-1]["digest"]
        row.update({"主分析使用的锁定版本摘要": pin, "后续修订摘要": tail})
        self.save(pin, later)
        # This receipt occurs one minute later despite the earlier printed local time.
        repeat = {**row, "首次收到时间及所在时区": "2026-12-01T02:21:00Z",
                  "主分析使用的锁定版本摘要": tail, "后续修订摘要": ""}
        snapshots = self.home / "snapshots"
        snapshots.mkdir()
        plan, authors = self.run_intake(repeat, row, snapshot_dir=snapshots)
        self.assertEqual([r["group"] for r in plan["rows"]], ["duplicate", "supplement"])
        self.assertEqual(plan["rows"][0]["first_row"], 3)
        self.assertEqual(plan["rows"][1]["later_digests"], [tail])
        self.assertEqual(authors["P01"]["05"], frozen)
        self.assertEqual(load_intake(self.csv, snapshots), (plan, authors))
        self.assertEqual({p.stem for p in snapshots.iterdir()}, {pin, row["首次提交根摘要"]})

    def test_root_named_history_and_duplicate_under_other_code(self):
        first, root = self.submission()
        second = lock({**validate_lock(root), "title": "核对后的版本"}, root)
        self.save(first["首次提交根摘要"], second)
        first["主分析使用的锁定版本摘要"] = second["history"][-1]["digest"]
        alias = {**first, "参与者代号": "P02"}
        new_root, _ = self.submission("P03")
        new_root["参与者代号"] = "P01"
        plan, authors = self.run_intake(first, alias, new_root)
        self.assertEqual([r["group"] for r in plan["rows"]], ["supplement", "duplicate", "duplicate"])
        self.assertEqual(authors, {"P01": {"05": second}})

    def test_separate_root_frozen_and_registered_revision_files(self):
        row, start = self.submission()
        freeze = lock({**validate_lock(start), "title": "收到时锁定"}, start)
        pin = freeze["history"][-1]["digest"]
        later = lock({**validate_lock(freeze), "title": "回访后另交"}, freeze)
        revision = later["history"][-1]["digest"]
        self.save(pin, freeze)
        self.save(revision, later)
        row.update({"主分析使用的锁定版本摘要": pin, "后续修订摘要": revision})
        snapshots = self.home / "snapshots"
        snapshots.mkdir()
        plan, authors = self.run_intake(row, snapshot_dir=snapshots)
        self.assertEqual(authors["P01"]["05"], freeze)
        self.assertEqual(plan["rows"][0]["later_digests"], [revision])
        self.assertEqual({p.stem for p in snapshots.iterdir()}, {row["首次提交根摘要"], pin, revision})
        self.assertEqual(load_intake(self.csv, snapshots), (plan, authors))

    def test_pair_has_exposure_or_unconfirmed_transcription_or_internal_origin(self):
        first, _ = self.submission()
        for fields in ({"填写前样例接触": "不确定"}, {"独立作答自报": "否"},
                       {"两题揭示前确认": ""}, {"录入方式": "代录，待本人核对"}):
            with self.subTest(fields=fields):
                second, _ = self.submission(task="07")
                plan, _ = self.run_intake(first, {**second, **fields})
                self.assertEqual([r["group"] for r in plan["rows"]], ["supplement", "supplement"])
        for origin in ("project", "tool"):
            with self.subTest(origin=origin):
                second, _ = self.submission(task="07", origin=origin)
                plan, _ = self.run_intake(first, {**second, "填写来源": "external"})
                self.assertEqual([r["group"] for r in plan["rows"]], ["supplement", "internal"])
                self.assertEqual(plan["rows"][1]["ledger_origin"], origin)

    def test_unknown_or_seen_in_frozen_lock_cannot_enter_main(self):
        first, _ = self.submission()
        second, _ = self.submission(task="07", seen="yes")
        plan, _ = self.run_intake(first, second)
        self.assertEqual({r["group"] for r in plan["rows"]}, {"supplement"})
        self.assertIn("接触", plan["rows"][1]["reason"])

    def test_bad_receipt_fails_without_emitting_partial_snapshot(self):
        first, _ = self.submission()
        second, _ = self.submission(task="07")
        snapshots = self.home / "snapshots"
        snapshots.mkdir()
        for changes in ({"首次收到时间及所在时区": "2026-12-01T12:00"},
                        {"主分析使用的锁定版本摘要": "f" * 64},
                        {"后续修订摘要": "b" * 64}, {"首次提交根摘要": "../alien"},
                        {"题号": "05", "参与者代号": "P03"}, {"研究使用同意": "也许"}):
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(ValueError, "row 3"):
                    self.run_intake(first, {**second, **changes}, snapshot_dir=snapshots)
                self.assertFalse(list(snapshots.iterdir()))

    def test_diverging_histories_are_reported(self):
        row, start = self.submission()
        frozen = lock({**validate_lock(start), "title": "冻结"}, start)
        pin = frozen["history"][-1]["digest"]
        self.save(pin, frozen)
        branch = lock({**validate_lock(start), "title": "另一分支"}, start)
        self.save(row["首次提交根摘要"], branch)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.run_intake({**row, "主分析使用的锁定版本摘要": pin})

    def test_max_three_authors_requires_org_registration_evidence(self):
        rows = [self.submission(f"P{person}", task)[0] for person in range(4) for task in ("05", "07")]
        with self.assertRaisesRegex(ValueError, "intake order"):
            self.run_intake(*rows)
        rows[-1]["入组类别或原因"] = "补充：超出名额"
        plan, authors = self.run_intake(*rows)
        self.assertEqual(len(authors), 4)
        self.assertEqual([r["group"] for r in plan["rows"]], ["main"] * 6 + ["supplement"] * 2)
        for row in rows[-2:]:
            row["入组类别或原因"] = "排除：超出收件窗口"
        plan, authors = self.run_intake(*rows)
        self.assertEqual([r["group"] for r in plan["rows"]][-2:], ["excluded"] * 2)
        self.assertEqual(len(authors), 3)

    def test_official_empty_header_and_invalid_csv(self):
        shipped = Path(__file__).resolve().parents[1] / "studies/external-pilot/INTAKE.csv"
        self.assertEqual(load_intake(shipped, self.locks), ({"rows": []}, {}))
        self.csv.write_text("题号,参与者代号\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "header"):
            load_intake(self.csv, self.locks)
        self.register()
        with self.csv.open("a", encoding="utf-8") as stream:
            stream.write("P01,05\n")
        with self.assertRaisesRegex(ValueError, "field count"):
            load_intake(self.csv, self.locks)
        self.register()
        with self.csv.open("a", encoding="utf-8") as stream:
            stream.write('"unclosed quote')
        with self.assertRaisesRegex(ValueError, "Malformed intake CSV"):
            load_intake(self.csv, self.locks)
