"""Prepare and replay transaction witnesses for the screening-only repair feedback."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from daxlab import input_hash
from ddmin import reduce_rows, replay_rows
from minimize_cases import SIX_SETTINGS, study

SOURCES = ROOT / "studies/cross-model"
FEEDBACK = HERE / "screen-feedback.json"
RECORDING = HERE / "screen-witnesses.zip"
COHORT = {
    "openai-4.1-16384": ("03", "05", "09"),
    "openai-4.1-mini-16384": ("02", "04", "07", "09"),
}
FROZEN_STUDY = "9a4db81fbdc596cceeac9bcc7338fd53355ff84358d1ac3d3c004b52f7a75fc3"


def numeric_class(value):
    if value is None:
        return "BLANK"
    if value == 0:
        return "zero"
    return "positive" if value > 0 else "negative"


def signature(expected, actual):
    kinds = [numeric_class(expected), numeric_class(actual)]
    if expected is not None and actual is not None:
        kinds.append(numeric_class(actual - expected))
    return kinds


def inputs():
    """The roster is fixed. Scoring and witness selection access only the screen split."""
    six = SOURCES / "six-settings.zip"
    if hashlib.sha256(six.read_bytes()).hexdigest() != SIX_SETTINGS:
        raise ValueError("Unexpected cross-model evidence")
    frozen = json.loads((SOURCES / "freeze.json").read_bytes())
    if input_hash(frozen) != FROZEN_STUDY:
        raise ValueError("Unexpected frozen study")
    with ZipFile(six) as archive:
        summary = json.loads(archive.read("six-settings/summary.json"))
        for lane, task_ids in COHORT.items():
            for tid in task_ids:
                key = f"{lane}/{tid}"
                source = next(t for t in frozen["tasks"] if t["id"] == tid)
                screen = next(ledger for ledger in source["ledgers"] if ledger["id"] == "screen")
                task = {k: v for k, v in source.items() if k != "ledgers"}
                draft = json.loads(archive.read(key + ".json"))
                archived = summary["tasks"][lane][tid]["native"]["screen"]
                request = study.native_request(task, screen, draft["expression"])
                if input_hash(request) != archived["request_sha256"]:
                    raise ValueError("Original screen request mismatch")
                yield key, task, screen, draft["expression"], archived["cells"]


class ScreeningTarget:
    def __init__(self, task, screen, expression, cells):
        self.task = task
        self.screen = screen
        self.formula = expression
        self.original = cells
        # Prefer the grand total when it fails, otherwise take the first failing
        # coordinate in the original entity-major matrix, before inspecting any subsets.
        wrong_indices = [i for i, cell in enumerate(cells) if cell["state"] == "wrong"]
        self.index = 8 if 8 in wrong_indices else wrong_indices[0]
        self.target = cells[self.index]
        self.fact, = [k for k in screen["tables"] if k not in ("D", "E")]
        self.rows = screen["tables"][self.fact]
        self.id_field = {"Sales": "LineID", "Orders": "LineID", "Payments": "PaymentID"}[self.fact]
        self.ids = [r[self.id_field] for r in self.rows]

    def subset(self, ids):
        chosen = set(ids)
        if len(ids) != len(chosen) or not chosen <= set(self.ids):
            raise ValueError("Non-source or repeated screen row ID")
        rows = [r for r in self.rows if r[self.id_field] in chosen]
        return {**self.screen, "tables": {**self.screen["tables"], self.fact: rows}}

    def feedback(self, ids):
        return {
            "coordinate": {k: self.target[k] for k in ("entity", "date")},
            "rows": {self.fact: self.subset(ids)["tables"][self.fact]},
        }

    def assess(self, ids, native, capture):
        ledger = self.subset(ids)
        if self.task["id"] == "07":
            stores = {
                row["Store"] for row in ledger["tables"][self.fact]
                if row["SaleDate"] in ledger["dates"]
            }
            if len(stores) < 2:
                return {"matches": False, "reason": "fewer_than_two_in_period_stores"}
        request = study.native_request(self.task, ledger, self.formula)
        digest = input_hash(request)
        if capture:
            if digest in native:
                raise ValueError("Duplicate native screen receipt")
            native[digest] = capture.evaluate(request)
        receipt = native[digest]
        states = study.score(self.task, ledger, self.formula, receipt)
        rows = receipt["result"]["axes"]["dimension"]["matrix"]["rows"]
        by_coord = {(r["EntityKey"], r["DayKey"]): r for r in rows}
        if list(ids) == self.ids:
            for cell in self.original:
                row = by_coord[cell["entity"], cell["date"]]
                if (row["ReferenceValue"], row["CandidateValue"]) != (cell["expected"], cell["actual"]):
                    raise ValueError("Original screening matrix differs from the frozen recording")
        target = by_coord[self.target["entity"], self.target["date"]]
        expected, actual = target["ReferenceValue"], target["CandidateValue"]
        if "error" in states:
            reason = "execution_error"
        elif states[self.index] != "wrong":
            reason = "target_now_correct"
        elif signature(expected, actual) != signature(self.target["expected"], self.target["actual"]):
            reason = "target_mismatch_class_changed"
        elif self.task["id"] == "07" and states[:8] != ["pass"] * 8:
            reason = "returning_buyer_detail_or_subtotal_changed"
        else:
            reason = "screen_error_preserved"
        return {
            "matches": reason == "screen_error_preserved", "reason": reason,
            "expected": expected, "actual": actual, "native_request_sha256": digest,
        }


def capture_all():
    from minimize_native import NativeSession
    traces = {}
    public = {}
    with NativeSession() as engine:
        for key, *source in inputs():
            case = ScreeningTarget(*source)
            native = {}
            trace = reduce_rows(case.ids, lambda batch: [case.assess(ids, native, engine) for ids in batch])
            traces[key] = {"trace": trace, "native": native}
            public[key] = case.feedback(trace["minimal"])
            print(f"{key}: {len(case.rows)} -> {len(trace['minimal'])} rows {trace['minimal']}", flush=True)
    return traces, public


def replay(traces, public):
    results = {}
    for key, *source in inputs():
        case = ScreeningTarget(*source)
        entry = traces[key]
        trace = entry["trace"]
        if trace["initial"] != case.ids or trace["method"] != "ddmin":
            raise ValueError("The trace did not start from the original screen facts")
        replay_rows(trace)
        used = set()
        for trial in trace["evaluations"]:
            verdict = case.assess(trial["remaining"], entry["native"], None)
            if verdict != trial["verdict"]:
                raise ValueError("Screen witness verdict differs from native evidence")
            if "native_request_sha256" in verdict:
                used.add(verdict["native_request_sha256"])
        if used != set(entry["native"]):
            raise ValueError("Unexpected screen receipt inventory")
        if not trace["one_minimal"] or len(trace["certificate"]) != len(trace["minimal"]):
            raise ValueError("Incomplete single-deletion certificate")
        if case.task["id"] == "07" and len(trace["minimal"]) != 3:
            raise ValueError("Expected a three-transaction screen-only returning buyer witness")
        results[key] = case.feedback(trace["minimal"])
    if set(traces) != set(results) or public != results:
        raise ValueError("Published screening feedback differs from replay")
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("capture", "replay"))
    args = cli.parse_args()
    if args.action == "capture":
        traces, public = capture_all()
        replay(traces, public)
        interim = RECORDING.with_suffix(".partial")
        with ZipFile(interim, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("traces.json", json.dumps(traces, ensure_ascii=False, allow_nan=False,
                                                       separators=(",", ":")).encode("utf-8"))
        interim.replace(RECORDING)
        text = json.dumps(public, indent=2, ensure_ascii=False, allow_nan=False)
        FEEDBACK.write_bytes((text + "\n").encode("utf-8"))
    else:
        with ZipFile(RECORDING) as archive:
            traces = json.loads(archive.read("traces.json"))
        replay(traces, json.loads(FEEDBACK.read_bytes()))
    print("Verified seven screening-only feedback records and their single-row deletion certificates.")


if __name__ == "__main__":
    main()
