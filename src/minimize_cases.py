"""Source-bound adapters for the returning-buyer and closing-balance reduction cases."""
from collections import defaultdict
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

from daxlab import input_hash
from matrix_queries import _quote, _result_columns

ROOT = Path(__file__).resolve().parents[1]


def _study_module(name, path):
    # Several frozen studies have their own study.py with unrelated interfaces.
    source = ROOT / "studies" / path
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    original_path = sys.path[:]
    try:
        sys.path.insert(0, str(source.parent))
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = original_path
    return module


study = _study_module("minimize_cross_model_study", "cross-model/study.py")
native_balance = _study_module("minimize_original_balance", "account-balance/native_balance.py")
advanced_tasks = study.advanced_tasks

ENGINE = "Microsoft Power BI Desktop Tabular (msmdsrv)"
SIX_SETTINGS = "34c6a88d972f76a84c38ef9c9ff1ed072a367acb8aa7588916f8a6e390b64610"
BALANCE_CANDIDATE = "balance-A-qwen-coder-7b"


def _source(path, digest):
    data = (ROOT / path).read_bytes()
    if hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != digest:
        raise ValueError(f"Original evidence digest mismatch: {path}")
    return json.loads(data)


def _matrix(fact, id_column, entity_column, filters, reference):
    observations = {
        "RowsPresent": f"COUNTROWS('{fact}')",
        "RowIDs": f"""CONCATENATEX(VALUES('{fact}'[{id_column}]), FORMAT('{fact}'[{id_column}], "0"), ",", '{fact}'[{id_column}], ASC)""",
        "ScopeValue": f"10 * ISINSCOPE({entity_column}) + ISINSCOPE('D'[Date])",
        "DateMembers": """CONCATENATEX(VALUES('D'[Date]), FORMAT('D'[Date], "yyyy-MM-dd"), ",", 'D'[Date], ASC)""",
        "ReferenceValue": f"[{reference}]",
        "RawCandidate": "IFERROR([Candidate], TRUE())",
    }
    calculated = ",\n".join(f'"{k}", {v}' if k == "RowsPresent" else f'"{k}", IGNORE({v})'
                             for k, v in observations.items())
    return f"""EVALUATE SELECTCOLUMNS(
      SUMMARIZECOLUMNS(
        ROLLUPADDISSUBTOTAL({entity_column}, "EntityRolled", 'D'[Date], "DateRolled"),
        {filters},
        {calculated}),
      "EntityKey", {entity_column},
      "DayKey", IF(ISBLANK('D'[Date]), BLANK(), FORMAT('D'[Date], "yyyy-MM-dd")),
      "EntityRolled", [EntityRolled], "DateRolled", [DateRolled], {_result_columns(observations)})
      ORDER BY [EntityRolled], [EntityKey], [DateRolled], [DayKey]"""


def _returning_buyers(case, source, rows, entity, day):
    ledger = {"entities": [r["Entity"] for r in case.template["case"]["tables"]["E"]],
              "tables": {"Sales": rows}}
    return advanced_tasks.oracle("07", ledger, entity, [day] if day else case.dates)


def _closing_balance(case, source, rows, entity, day):
    latest = {}
    for row in sorted(source, key=lambda r: r["SnapshotDate"]):
        latest[row["Account"]] = row["Amount"]
    return sum(latest.values()) if latest else None


@dataclass
class Case:
    id: str
    title: str
    template: dict
    fact: str
    id_column: str
    entity_column: str
    day_column: str
    dates: tuple
    provenance: dict
    oracle: Callable
    target_output: str
    historical_subtotal_blanks: bool = False

    def __post_init__(self):
        if self.target_output not in {"zero", "blank"} or not callable(self.oracle):
            raise ValueError("A case needs a reference oracle and a zero or blank target class.")

    @property
    def rows(self):
        return self.template["case"]["tables"][self.fact]

    @property
    def ids(self):
        return tuple(r[self.id_column] for r in self.rows)

    def _select(self, ids):
        ids = tuple(ids)
        if (any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)
                or not set(ids) <= set(self.ids)):
            raise ValueError("A subset must contain distinct source row IDs.")
        selected = set(ids)
        return [r for r in self.rows if r[self.id_column] in selected]

    def _coordinates(self, selected):
        members = defaultdict(list)
        for row in selected:
            day = row[self.day_column]
            if day in self.dates:
                entity = row[self.entity_column]
                for key in ((entity, day), (entity, None), (None, None)):
                    members[key].append(row)
        return members

    def precheck(self, ids):
        members = self._coordinates(self._select(ids))
        entities = sorted(e for e, d in members if e and d is None)
        if len(entities) < 2:
            return {"matches": False, "reason": "fewer_than_two_represented_entities",
                    "entity_count": len(entities), "represented_entities": entities}
        return None

    def request(self, ids):
        request = deepcopy(self.template)
        request["case"]["tables"][self.fact] = deepcopy(self._select(ids))
        return request

    def observations(self, ids, recording):
        """Validate the native matrix independently of any structural rejection."""
        ids = tuple(ids)
        native = recording["result"]
        if (recording["input_sha256"] != input_hash(self.request(ids))
                or native["engine"] != ENGINE or not native["version"]):
            raise ValueError("Native receipt does not match the requested subset or engine.")
        selected = self._select(ids)
        members = self._coordinates(selected)
        entities = sorted(e for e, day in members if e and day is None)
        verdict = {"entity_count": len(entities), "represented_entities": entities, "cells": []}
        if native["definition_error"]:
            return {**verdict, "reason": "definition_error"}
        matrix = native["axes"]["dimension"]["matrix"]
        if matrix["errors"]:
            raise ValueError("Unresolved native query failure. Cannot certify this deletion.")
        raw = {(r["EntityKey"], r["DayKey"]): r for r in matrix["rows"]}
        if len(raw) != len(matrix["rows"]) or set(raw) != set(members):
            raise ValueError("Native matrix did not return exactly the occupied coordinates.")
        coordinates = sorted((e, d) for e, d in members if e and d)
        coordinates += [(e, None) for e in entities] + [(None, None)]
        for entity, day in coordinates:
            source = members[entity, day]
            row = raw[entity, day]
            days = [day] if day else self.dates
            expected = self.oracle(self, source, selected, entity, day)
            row_ids = ",".join(str(i) for i in sorted(r[self.id_column] for r in source))
            if (row["EntityRolled"] is not (entity is None) or row["DateRolled"] is not (day is None)
                    or row["ScopeValue"] != (11 if day else 10 if entity else 0)
                    or row["DateMembers"] != ",".join(days) or row["RowsPresent"] != len(source)
                    or row["RowIDs"] != row_ids or not _numeric(row["ReferenceValue"])
                    or expected != row["ReferenceValue"]):
                raise ValueError(f"Native/Python reference or scope disagreement at {(entity, day)}.")
            actual, error = row["CandidateValue"], row["CandidateError"]
            if type(error) is not bool or not _numeric(actual) or (error and actual is not None):
                raise ValueError("Invalid native candidate result.")
            state = "error" if error else "pass" if actual == expected else "wrong"
            level = "detail" if day else "subtotal" if entity else "total"
            verdict["cells"].append({"level": level, "entity": entity, "date": day, "state": state,
                                     "expected": expected, "actual": actual})
        total = verdict["cells"][-1]
        verdict["total"] = {k: total[k] for k in ("expected", "actual")}
        return verdict

    def adjudicate(self, ids, recording, predicate="strict"):
        if predicate != "strict" and not (self.historical_subtotal_blanks and predicate == "historical"):
            raise ValueError(f"Unknown predicate for {self.id}: {predicate}")
        ids = tuple(ids)
        rejection = self.precheck(ids)
        if rejection:
            return rejection
        verdict = self.observations(ids, recording)
        if verdict.get("reason") == "definition_error":
            return {**verdict, "matches": False}
        cells = verdict["cells"]
        total = cells[-1]
        if any(c["state"] == "error" for c in cells):
            reason = "candidate_evaluation_error"
        elif any(c["state"] != "pass" for c in cells if c["level"] == "detail"):
            reason = "detail_mismatch"
        elif predicate == "strict" and any(c["state"] != "pass" for c in cells if c["level"] == "subtotal"):
            reason = "subtotal_mismatch"
        elif predicate == "historical" and any(c["expected"] is None or c["actual"] is not None
                                                for c in cells if c["level"] == "subtotal"):
            reason = "original_subtotal_blank_pattern_lost"
        elif total["expected"] is None or total["expected"] <= 0:
            reason = "grand_total_reference_not_positive"
        elif total["actual"] != (0 if self.target_output == "zero" else None):
            reason = "grand_total_output_class_changed"
        else:
            reason = "signature_preserved"
        return {**verdict, "matches": reason == "signature_preserved", "reason": reason}


def _numeric(value):
    return value is None or type(value) in (int, float) and math.isfinite(value)


def load_cases():
    base = "studies/cross-model/"
    bundle = ROOT / base / "six-settings.zip"
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != SIX_SETTINGS:
        raise ValueError("Six-setting archive does not match the original study commit.")
    freeze = _source(base+"freeze.json", "658aeaacbacd87471448daa859d72d74c8ed7cfc187a7410ca4125af6edcbaa9")
    task = next(t for t in freeze["tasks"] if t["id"] == "07")
    ledger = next(l for l in task["ledgers"] if l["id"] == "holdout-a")
    lane = "openai-4.1-mini-16384"
    with ZipFile(bundle) as z:
        draft = json.loads(z.read(lane + "/07.json"))
        summary = json.loads(z.read("six-settings/summary.json"))
    archived = summary["tasks"][lane]["07"]["native"]["holdout-a"]
    request = study.native_request(task, ledger, draft["expression"])
    if input_hash(request) != archived["request_sha256"]:
        raise ValueError("Original native request no longer matches the source recording.")
    receipt = {"ledger": "holdout-a", "source": base+"six-settings.zip",
               "archive_sha256": SIX_SETTINGS, "draft": lane+"/07.json",
               "draft_sha256": draft["record_sha256"], "formula_sha256": input_hash(request["formula"]),
               "ledger_sha256": input_hash(ledger), "original_request_sha256": input_hash(request),
               "original_native_sha256": archived["native_sha256"], "original_cells": archived["cells"],
               "freeze_commit": draft["freeze_commit"], "freeze_sha256": draft["freeze_sha256"]}
    entities = ", ".join(map(_quote, ledger["entities"]))
    selected = ", ".join(f'dt"{d}"' for d in ledger["dates"])
    filters = f"TREATAS({{{entities}}}, 'E'[Entity]), TREATAS({{{selected}}}, 'D'[Date])"
    matrix = _matrix("Sales", "LineID", "'E'[Entity]", filters, "StudyReference")
    request["queries"] = {"dimension": {"matrix": [matrix], "scalar": []}}
    fields = ("Sales","LineID","Store","SaleDate",tuple(ledger["dates"]))
    a = Case("A", "Returning buyers on holdout A", request, *fields, receipt,
             oracle=_returning_buyers, target_output="zero")

    stress = deepcopy(request)
    sales = stress["case"]["tables"]["Sales"]
    days = [r["Date"] for r in ledger["tables"]["D"]]
    for n in range(18):
        sales.append({"LineID": n+11, "Store": ledger["entities"][n % 2], "SaleDate": days[n % len(days)],
                      "Buyer": f"single-visit-{n+1:02d}"})
    sales.sort(key=lambda row: (row["SaleDate"], row["LineID"]))
    stress_source = {k: receipt[k] for k in ("source", "archive_sha256", "draft", "draft_sha256",
                                             "formula_sha256", "freeze_commit", "freeze_sha256")}
    stress_source.update(ledger="synthetic-stress", parent_ledger_sha256=receipt["ledger_sha256"],
                         ledger_sha256=input_hash({**ledger, "tables": stress["case"]["tables"]}),
                         construction="Holdout A plus 18 distinct one-visit buyers cycling across both stores "
                                      "and the five original dates. Ordered by sale date, then source line ID.")
    b = Case("B", "Returning buyers on a 28-transaction stress ledger", stress, *fields, stress_source,
             oracle=_returning_buyers, target_output="zero")

    base = "studies/account-balance/"
    balance = _source(base+"inputs.json","0576df11247f2e98a5c4e9258f4868afac13ae76325988a844c1d848056a6a07")["screen"]
    drafts = _source(base+"evidence/generations.json","b301e1c722f90ff997dea207ac4f5568d7f71ced0e257c8da4a85800adcf6ceb")
    original = _source(base+"evidence/native.json","9279c3c11c621f4ee88b900f17e23273aafbe02510de0fcc7a2878e697b02c28")
    draft = next(d for d in drafts if d["id"] == BALANCE_CANDIDATE)
    digest = original["assignments"][BALANCE_CANDIDATE]["screen"]
    native = original["observations"][digest]
    request = native_balance.build_request(balance, draft["raw"].strip())
    if input_hash(request) != digest:
        raise ValueError("Balance request differs from the archived Qwen A evaluation.")
    cells = native_balance.score(balance, request["formula"], native)["cells"]
    provenance = {"ledger": "screen", "source": base+"inputs.json", "ledger_sha256": input_hash(balance),
                  "draft": base+"evidence/generations.json#"+BALANCE_CANDIDATE, "draft_sha256": input_hash(draft),
                  "formula_sha256": input_hash(request["formula"]), "native_source": base+"evidence/native.json",
                  "original_native_sha256": input_hash(native), "original_request_sha256": digest,
                  "original_cells": cells}
    dates = tuple(r["Date"] for r in request["case"]["tables"]["D"] if balance["start"] <= r["Date"] <= balance["end"])
    filters = f"""DATESBETWEEN('D'[Date], dt"{balance['start']}", dt"{balance['end']}")"""
    matrix = _matrix("Balances", "SnapshotID", "'Balances'[Account]", filters, "BalanceReference")
    request["queries"] = {"dimension": {"matrix": [matrix], "scalar": []}}
    c = Case("C", "Qwen A closing balance on the screening ledger", request,
             "Balances", "SnapshotID", "Account", "SnapshotDate", dates, provenance,
             oracle=_closing_balance, target_output="blank", historical_subtotal_blanks=True)
    return {case.id: case for case in (a,b,c)}
