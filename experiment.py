"""Frozen evaluation protocol for a twelve-task DAX generation and repair study."""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import random
import re

from bench_data import reference, tasks
from daxlab import input_hash, read_json, run_engine


ROOT = Path(__file__).resolve().parent
ARTIFACTS = ROOT / "artifacts"
MODELS = ("qwen-coder-7b", "phi4-mini")
SPLITS = ("base", "dev", "probe", "heldout")
TOLERANCE = 1e-8
FEEDBACK_LIMIT = 1100


def expression(raw):
    """Mechanical extraction only. Never repair the model's syntax here."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    raw = raw.strip()
    blocks = re.findall(r"```[^\n`]*\n([\s\S]*?)```", raw)
    if len(blocks) > 1 or ("```" in raw and not blocks):
        return ""
    text = (blocks[0] if blocks else raw).strip()
    # Accept a single conventional 'measure name = expression' declaration.
    named = re.match(r"^(?:\[[^\]\n]+\]|[\w\u3400-\u9fff][\w\u3400-\u9fff \-]{0,70})\s*:?=(?!=)\s*", text)
    if named and not re.match(r"^(VAR|RETURN|IF|SWITCH)\b", text, re.I):
        text = text[named.end():]
    return text.strip()


def public_jobs(definitions):
    return [{"id": f"initial-{model}-{task['id']}", "model": model, "task": task["id"],
             "prompt": task["prompt"]} for model in MODELS for task in definitions]


def checked_generations(raw, jobs):
    from inference import metadata
    by_id = {job["id"]: job for job in jobs}
    if len(by_id) != len(jobs) or len(raw) != len(jobs) or {r["id"] for r in raw} != by_id.keys():
        raise ValueError("Inference output is duplicated, missing jobs or contains unknown jobs")
    ordered = {}
    for row in raw:
        job = by_id[row["id"]]
        if any(row[k] != job[k] for k in ("prompt", "model", "task")):
            raise ValueError(f"Generation does not match the frozen input: {row['id']}")
        if row.get("error") or row.get("status") not in {"completed", "truncated"} or not isinstance(row.get("raw"), str):
            raise ValueError(f"Inference failed for {row['id']}. Retry the job before evaluation.")
        if any(row.get(k) != v for k, v in metadata(job).items()):
            raise ValueError(f"Recorded inference configuration differs for {row['id']}")
        if hashlib.sha256(row["raw"].encode("utf-8")).hexdigest() != row.get("raw_sha256"):
            raise ValueError(f"Recorded response hash differs for {row['id']}")
        completion = row["response"]["choices"][0]
        if completion["message"]["content"] != row["raw"] or completion["finish_reason"] != row["finish_reason"]:
            raise ValueError(f"Raw response disagrees with the backend payload for {row['id']}")
        observed = {k: row[k] for k in ("raw", "status", "finish_reason", "usage", "elapsed_seconds")}
        ordered[row["id"]] = {**job, **observed, "expression": expression(row["raw"])}
    return [ordered[j["id"]] for j in jobs]


def fact_rows(case):
    return {k: v for k, v in case["tables"].items() if k not in {"D", "Cutoff"}}


def row_count(case):
    return sum(map(len, fact_rows(case).values()))


def probe_cases(task):
    """A fixed, label-independent deletion ladder from the first development ledger.

    Keep dimension/parent rows and original scopes. Delete rows of a leaf fact table
    in source order. The last row is retained so each probe remains an observed business event.
    """
    src = next(c for c in task["cases"] if c["split"] == "dev")
    parents = {r["toTable"] for r in task["relationships"]}
    leaves = [k for k, rows in fact_rows(src).items() if k not in parents and len(rows) >= 2]
    if not leaves:
        return []
    table = max(leaves, key=lambda k: len(src["tables"][k]))
    rows = src["tables"][table]
    keep_counts = sorted({max(1, len(rows)-1), max(1, len(rows)//2), 1}, reverse=True)
    probes = []
    for n in keep_counts:
        case = deepcopy(src)
        case.update(id=f"{src['id']}-probe-{n}", split="probe",
                    change=f"从开发账本 {src['id']} 的 {table} 表保留最后 {n}/{len(rows)} 笔",
                    parent=src["id"])
        case["tables"][table] = rows[-n:]
        probes.append(case)
    return probes


def dataset():
    data = tasks()
    if len(data) != 12 or len({r["id"] for r in data}) != 12:
        raise ValueError("Expected twelve distinct task definitions")
    for task in data:
        task["cases"] += probe_cases(task)
        if len({c["id"] for c in task["cases"]}) != len(task["cases"]):
            raise ValueError(f"Duplicate case ID in {task['id']}")
    return data


def request_for(data, generations, splits, include_gold=True):
    wanted = {g["task"] for g in generations} | ({t["id"] for t in data} if include_gold else set())
    serial = []
    formulas = []
    for t in data:
        if t["id"] not in wanted:
            continue
        item = {k: t[k] for k in ("id", "schema", "relationships", "measure_table")}
        item["cases"] = [c for c in t["cases"] if c["split"] in splits]
        serial.append(item)
        if include_gold:
            formulas.append({"id": f"gold-{t['id']}", "task": t["id"], "expression": t["gold"]})
    formulas.extend({"id": g["id"], "task": g["task"], "expression": g["expression"]}
                    for g in generations if g["expression"])
    return {"protocol": 2, "tasks": serial, "formulas": formulas}


def equal(expected, actual):
    if expected is None or actual is None:
        return expected is None and actual is None
    if type(actual) not in (int, float) or not math.isfinite(actual):
        return False
    return math.isclose(expected, actual, rel_tol=TOLERANCE, abs_tol=TOLERANCE)


def index_recording(req, rec):
    if rec["input_sha256"] != input_hash(req):
        raise ValueError("Recorded inputs disagree with current schema, formulas or probes")
    values, errors = {}, {}
    for row in rec["result"]["cells"]:
        key = (row["formula"], row["case"], row["scope"])
        if key in values:
            raise ValueError(f"Duplicate engine cell: {key}")
        value = row["value"]
        if value is not None and (type(value) not in (float, int) or not math.isfinite(value)):
            raise ValueError(f"Expected a finite number or BLANK: {key}")
        values[key] = value
    for row in rec["result"].get("errors", []):
        key = (row["formula"], row["case"]) + ((row["scope"],) if "scope" in row else ())
        if key in errors or not isinstance(row.get("message"), str) or not row["message"].strip():
            raise ValueError(f"Invalid or duplicated engine error: {key}")
        errors[key] = row["message"]
    keys, groups = set(), set()
    for t in req["tasks"]:
        for f in req["formulas"]:
            if f["task"] != t["id"]:
                continue
            for c in t["cases"]:
                grp = (f["id"], c["id"])
                groups.add(grp)
                keys.update((*grp, s["id"]) for s in c["scopes"])
    if not errors.keys() <= (keys | groups) or any(k[:2] in errors for k in errors if len(k) == 3):
        raise ValueError("Engine error inventory is inconsistent")
    expected_values = {k for k in keys if k not in errors and k[:2] not in errors}
    if expected_values != values.keys():
        raise ValueError("Engine observation inventory is incomplete or inconsistent")
    return values, errors


def assess(req, rec, generations):
    values, errors = index_recording(req, rec)
    reports = []
    for t in req["tasks"]:
        cohort = [g for g in generations if g["task"] == t["id"]]
        checked_gold = any(f["id"] == f"gold-{t['id']}" for f in req["formulas"])
        grids = []
        for c in t["cases"]:
            for s in c["scopes"]:
                expected = reference(t["id"], c, s)
                if checked_gold:
                    k = (f"gold-{t['id']}", c["id"], s["id"])
                    if k not in values or not equal(expected, values[k]):
                        raise ValueError(f"Independent reference disagrees with gold DAX: {k}, expected={expected}, actual={values.get(k)}, {errors.get(k, errors.get(k[:2], ''))}")
                grids.append((c, s, expected))
        for g in cohort:
            checks = []
            for c, s, expected in grids:
                key = (g["id"], c["id"], s["id"])
                err = errors.get(key, errors.get(key[:2]))
                if not g["expression"]:
                    err = "无法从原回答提取唯一的 DAX 表达式"
                actual = values.get(key)
                state = "error" if err is not None else ("pass" if equal(expected, actual) else "mismatch")
                checks.append({"case": c["id"], "split": c["split"], "scope": s["id"],
                               "expected": expected, "actual": actual, "state": state,
                               **({"error": err} if err else {})})
            reports.append({"id": g["id"], "task": g["task"], "model": g["model"],
                            "expression": g["expression"], "checks": checks})
    return reports


def split_state(checks):
    if not checks or any(c["state"] not in {"pass", "mismatch", "error"} for c in checks):
        return "unobserved"
    if any(c["state"] == "error" for c in checks):
        return "error"
    return "mismatch" if any(c["state"] == "mismatch" for c in checks) else "pass"


def short_filters(scope):
    result = []
    for f in scope["filters"]:
        values = sorted(f["values"])
        if len(values) > 8:
            from datetime import date
            try:
                days = [date.fromisoformat(v) for v in values]
                if (days[-1]-days[0]).days + 1 == len(days):
                    values = [f"{values[0]} … {values[-1]}（连续 {len(values)} 天）"]
            except (ValueError, TypeError):
                pass
        result.append([f["table"]+"["+f["column"]+"]", values])
    return result


def feedback_text(cell, case, scope, with_rows):
    if cell["split"] == "heldout":
        raise ValueError("Held-out feedback is forbidden")
    payload = {"筛选": short_filters(scope), "应得": cell["expected"], "实得": cell["actual"]}
    if with_rows:
        payload["交易"] = {}
        for table, rows in fact_rows(case).items():
            columns = list(rows[0]) if rows else []
            payload["交易"][table] = [columns, *[[row[k] for k in columns] for row in rows]] if rows else []
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def plan_repairs(data, reports, drafts):
    """Choose eligibility strictly from observable runs, with at most one generation per arm."""
    definitions = {t["id"]: t for t in data}
    record_map = {g["id"]: g for g in drafts}
    jobs = []
    for r in reports:
        if any(c["split"] == "heldout" for c in r["checks"]):
            raise ValueError("Build repair jobs from development-only execution")
        draft = record_map[r["id"]]
        t = definitions[r["task"]]
        cases = {c["id"]: c for c in t["cases"] if c["split"] != "heldout"}
        errors = [c for c in r["checks"] if c["state"] == "error"]
        failures = [c for c in r["checks"] if c["state"] == "mismatch"]
        selections = {}
        if failures:
            pool = []
            for c in failures:
                case = cases[c["case"]]
                scope = next(s for s in case["scopes"] if s["id"] == c["scope"])
                full = feedback_text(c, case, scope, True)
                if len(full) <= FEEDBACK_LIMIT:
                    pool.append((c, case, scope, full))
            if pool:
                seed = int(hashlib.sha256(r["id"].encode()).hexdigest()[:16], 16)
                shortest = min(pool, key=lambda x: (row_count(x[1]), len(x[2]["filters"]), len(x[3]), x[0]["case"], x[0]["scope"]))
                random_case = random.Random(seed).choice(pool)
                selections["ordinary"] = (shortest[0], feedback_text(*shortest[:3], False))
                selections["random"] = (random_case[0], random_case[3])
                selections["compact"] = (shortest[0], shortest[3])
            else:
                raise ValueError(f"No whole counterexample fits the feedback budget for {r['id']}")
        elif errors:
            selections["compiler"] = (errors[0], errors[0]["error"][:FEEDBACK_LIMIT])
        for arm, (cell, evidence) in selections.items():
            original = draft["expression"] or draft["raw"]
            prompt = (t["prompt"] + "\n\n这是上轮返回的 DAX：\n" + original + "\n\n核对反馈：\n" +
                      evidence + "\n\n请修改一次，仅输出一个符合原题业务口径的 DAX 度量表达式。")
            jobs.append({"id": f"{arm}-{r['model']}-{r['task']}", "task": r["task"], "model": r["model"],
                         "prompt": prompt, "arm": arm, "parent": r["id"], "case": cell["case"],
                         "scope": cell["scope"], "feedback": evidence})
    return jobs


def initial_eval(generation_path, record_path=None):
    data = dataset()
    gens = checked_generations(read_json(generation_path), public_jobs(data))
    req = request_for(data, gens, {"base", "dev", "probe"})
    record = read_json(record_path) if record_path else run_engine(req)
    return data, gens, req, record, assess(req, record, gens)


def replay(artifact_dir=ARTIFACTS):
    data, drafts, _, dev_record, dev = initial_eval(artifact_dir/"generations.json", artifact_dir/"development.json")
    jobs = plan_repairs(data, dev, drafts)
    for name, expected in (("generations-jobs.json", public_jobs(data)), ("repairs-jobs.json", jobs)):
        path = artifact_dir / name
        if path.exists() and read_json(path) != expected:
            raise ValueError(f"Archived job inventory disagrees with the reconstructed requests: {name}")
    repairs = checked_generations(read_json(artifact_dir/"repairs.json"), jobs)
    final_req = request_for(data, drafts+repairs, set(SPLITS))
    final_rec = read_json(artifact_dir/"final.json")
    results = assess(final_req, final_rec, drafts + repairs)
    return data, drafts, jobs, repairs, results, dev_record, final_rec
