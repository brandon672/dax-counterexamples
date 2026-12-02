"""DAX Counterexample Lab: replay the study or test a new measure on native Tabular."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from lab_paths import SOURCE_DIR
from benchdata.catalog import english_specs, public_specs
from daxlab import read_json, write_json, run_engine
from experiment import (ROOT, ARTIFACTS, SPLITS, assess, checked_generations, dataset, equal, expression,
                        initial_eval, plan_repairs, public_jobs, replay, request_for)
from study import paper, summary


def make_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def save(path, data):
    make_dir(path.parent)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        except (TypeError, ValueError):
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)


def emit(out, report, engine_record=None):
    from bench_report import html_report
    if out.exists():
        raise ValueError(f"Choose a new output directory: {out}")
    make_dir(out.parent)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = make_dir(Path(tmp) / "run")
        write_json(stage/"evaluation.json", report)
        if engine_record is not None:
            write_json(stage/"engine.json", engine_record)
        (stage/"report.html").write_text(html_report(report), encoding="utf-8")
        if report["mode"] == "study":
            (stage/"STUDY.md").write_text(paper(report), encoding="utf-8")
        stage.rename(out)
    print("Report:", (out/"report.html").resolve())


def study_summary(artifacts):
    data, drafts, _, repairs, results, _, record = replay(artifacts)
    return summary(data, drafts, repairs, results, record)


def candidate(args):
    task = next(t for t in dataset() if t["id"] == args.task)
    raw = args.formula.read_text(encoding="utf-8-sig")
    measure = expression(raw)
    if not measure:
        raise ValueError("Supply a single non-empty DAX measure expression")
    g = {"id": "user-"+args.task, "task": args.task, "model": "user", "raw": raw, "expression": measure}
    req = request_for([task], [g], set(SPLITS))
    record = run_engine(req)
    reports = assess(req, record, [g])
    result = summary([task], [g], [], reports, record, mode="candidate")
    emit(args.out, result, record)
    return int(result["formulas"][0]["states"]["all"] != "pass")


def verify_suggestion(task, original, proposed, development):
    from blank_challenge import challenge_cases
    from blank_policy import DEVELOPMENT
    from feedback_transfer import transfer_cases

    extra = challenge_cases()[task["id"]]
    if not extra or any(c["split"] != "challenge" or not c["scopes"] for c in extra):
        raise ValueError("Expected populated v1.3 challenge ledgers")
    cases = [*task["cases"], transfer_cases()[task["id"]], *extra]
    splits = {*SPLITS, "transfer", "challenge"}
    if {c["split"] for c in cases} != splits or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Unexpected case inventory for verification")
    pair = [original, proposed]
    req = request_for([{**task, "cases": cases}], pair, splits)
    record = run_engine(req)
    before, after = assess(req, record, pair)
    # assess traverses the same reference grid for both formulae. Recheck that the
    # development observations used to nominate the patch reproduce in this run.
    repeated = [c for c in before["checks"] if c["split"] in DEVELOPMENT]
    if repeated != development:
        raise ValueError("Original development observations did not reproduce during verification")

    checks = []
    partitions = {}
    for old, new in zip(before["checks"], after["checks"], strict=True):
        original_pass = old["state"] == "pass"
        proposed_pass = new["state"] == "pass"
        intended = (old["state"] == "mismatch" and old["actual"] is None
                    and old["expected"] == 0 and proposed_pass and new["actual"] == 0)
        stable = original_pass and proposed_pass and equal(old["actual"], new["actual"])
        counts = partitions.setdefault(old["split"], dict(cells=0, original_pass=0, proposed_pass=0,
                                                          improvements=0, regressions=0, outside_policy=0))
        counts["cells"] += 1
        counts["original_pass"] += original_pass
        counts["proposed_pass"] += proposed_pass
        counts["improvements"] += not original_pass and proposed_pass
        counts["regressions"] += original_pass and not proposed_pass
        counts["outside_policy"] += not (intended or stable)
        checks.append({"split": old["split"], "case": old["case"], "scope": old["scope"],
                       "expected": old["expected"],
                       "original": {k: old[k] for k in ("actual", "state", "error") if k in old},
                       "proposed": {k: new[k] for k in ("actual", "state", "error") if k in new},
                       "within_policy": intended or stable})
    totals = {key: sum(row[key] for row in partitions.values()) for key in next(iter(partitions.values()))}
    return {**totals, "partitions": partitions, "checks": checks}, record


def suggestion_markdown(report):
    dev = report["development"]
    lines = [f"# {report['task']} · {report['title']}", "", report["reason"], "",
             f"Empty-result policy `{report['policy']}` · Decision `{report['status']}`.", "",
             f"The original measure passed {dev['original_pass']} of {dev['cells']} development cells. "
             f"It returned BLANK where the reference expected zero in {report['decision']['evidence_count']} cells."]
    verification = report["verification"]
    if verification:
        lines += ["", "## Native engine verification", "",
                  "| Split | Cells | Original passes | Revised passes | Improvements | Regressions | Outside policy |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for label, row in verification["partitions"].items():
            lines.append(f"| {label} | {row['cells']} | {row['original_pass']} | {row['proposed_pass']} | "
                         f"{row['improvements']} | {row['regressions']} | {row['outside_policy']} |")
        changes = [c for c in verification["checks"] if c['original']['state'] != 'pass' or not c['within_policy']]
        lines += ["", "### Cell discrepancies", "", "| Ledger | Filter | Expected | Original | Revised |",
                  "| --- | --- | ---: | ---: | ---: |"]

        def displayed(observation):
            if observation["state"] == "error":
                return "Execution error"
            return "BLANK" if observation["actual"] is None else str(observation["actual"])

        for c in changes:
            lines.append(f"| {c['case']} | {c['scope']} | {c['expected'] if c['expected'] is not None else 'BLANK'} "
                         f"| {displayed(c['original'])} | {displayed(c['proposed'])} |")
    else:
        lines += ["", "The decision used the development checks. See `suggestion.json` for each observation."]
    raw = report["input_text"].replace("\r\n", "\n").replace("\r", "\n")
    fence = "`" * max(3, 1 + max((len(run) for run in re.findall(r"`+", raw)), default=0))
    lines += ["", "## Submitted expression", "", fence + "dax", raw.rstrip("\n"), fence, ""]
    return "\n".join(lines)


def suggest_candidate(args):
    from blank_policy import DEVELOPMENT, decide, make_patch, suggestion_message

    if args.out.exists():
        raise ValueError(f"Choose a new output directory: {args.out}")
    task = next(t for t in dataset() if t["id"] == args.task)
    raw = args.formula.read_bytes().decode("utf-8-sig")
    measure = expression(raw)
    if not measure:
        raise ValueError("Supply a single non-empty DAX measure expression")
    original = {"id": "user-" + args.task, "task": args.task, "model": "user", "expression": measure}
    req = request_for([task], [original], DEVELOPMENT)
    dev_record = run_engine(req)
    checks = assess(req, dev_record, [original])[0]["checks"]
    decision = decide(task, checks)
    development = {"cells": len(checks), "original_pass": sum(c["state"] == "pass" for c in checks),
                   "checks": checks}
    title = next(t["title"] for t in english_specs() if t["id"] == args.task)
    report = {"task": args.task, "title": title, "input_text": raw, "original_expression": measure,
              "status": "abstained", "reason": decision["reason"], "policy": decision["policy"],
              "decision": decision, "development": development, "verification": None}
    record = None
    if decision["status"] == "suggest":
        proposed = {**original, "id": "proposed-" + args.task, "expression": make_patch(measure)}
        verified, record = verify_suggestion(task, original, proposed, checks)
        report.update(verification=verified, tested_expression=proposed["expression"])
        if (verified["outside_policy"] == 0 and verified["regressions"] == 0
                and verified["improvements"] > 0 and verified["proposed_pass"] == verified["cells"]):
            report.update(status="verified")
        else:
            report.update(status="withheld")
    report["reason"] = suggestion_message(report)
    make_dir(args.out.parent)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = make_dir(Path(tmp) / "suggestion")
        write_json(stage / "suggestion.json", report)
        write_json(stage / "development-engine.json", dev_record)
        if record is not None:
            write_json(stage / "verification-engine.json", record)
        (stage / "report.md").write_text(suggestion_markdown(report), encoding="utf-8")
        if report["status"] == "verified":
            (stage / "suggested.dax").write_text(report["tested_expression"] + "\n", encoding="utf-8", newline="")
        stage.rename(args.out)
    print(f"{report['status']} · {report['reason']}")
    print((args.out / "report.md").resolve())
    return 0


def generate(jobs, out, runtime):
    if not jobs:
        save(out, [])
        return
    job_path = out.with_name(out.stem+"-jobs.json")
    save(job_path, jobs)
    command = [sys.executable, str(SOURCE_DIR / "inference.py"), "generate", "--jobs", str(job_path),
               "--out", str(out), "--retry-errors"]
    if runtime:
        command.extend(["--runtime-dir", str(runtime)])
    subprocess.run(command, check=True)


def pipeline(out, runtime):
    make_dir(out)
    definitions = dataset()
    generate(public_jobs(definitions), out/"generations.json", runtime)
    development = out/"development.json"
    data, drafts, _, rec, reports = initial_eval(out/"generations.json", development if development.exists() else None)
    if not development.exists():
        save(development, rec)
    jobs = plan_repairs(data, reports, drafts)
    generate(jobs, out/"repairs.json", runtime)
    repairs = checked_generations(read_json(out/"repairs.json"), jobs)
    req = request_for(data, drafts + repairs, set(SPLITS))
    final = out/"final.json"
    if not final.exists():
        record = run_engine(req)
        assess(req, record, drafts + repairs)
        save(final, record)
    return study_summary(out)


def fresh_name(cmd):
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return Path("runs") / (cmd+"-"+now)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="List the twelve independent business tasks")
    prm = sub.add_parser("prompt", help="Export one blind task statement")
    prm.add_argument("--out", type=Path)
    prm.add_argument("--language", choices=("en", "original"), default="en",
                     help="English reading edition (default) or the original Chinese prompt used in the study")
    check = sub.add_parser("check", help="Check a local measure on Power BI Desktop's engine")
    suggest = sub.add_parser("suggest", help="Test an explicit empty-set-zero repair on native Tabular",
                             description="Exit 0 for verified, abstained or withheld. Exit 2 for invalid input or a failed run.")
    for cmd in (check, suggest):
        cmd.add_argument("--formula", type=Path, required=True)
    for cmd in (prm, check, suggest):
        cmd.add_argument("--task", choices=[t["id"] for t in public_specs()], required=True)
    rep = sub.add_parser("reproduce", help="Offline: rebuild the report and study from observed data")
    live = sub.add_parser("verify", help="Live: rerun all archived initial and repaired measures")
    for cmd in (rep, live):
        cmd.add_argument("--artifacts", type=Path, default=ARTIFACTS)
    run = sub.add_parser("experiment", help="Generate, execute, repair once and evaluate from scratch")
    run.add_argument("--runtime-dir", type=Path)
    run.add_argument("--work-dir", type=Path, required=True, help="Resumable directory for raw experiment records")
    for cmd in (rep, live, run, check, suggest):
        cmd.add_argument("--out", type=Path, help="Fresh output directory, defaults to runs/<command>-<time>")
    args = parser.parse_args()
    if args.cmd == "list":
        for t in english_specs():
            print(t["id"], t["family"], t["title"], sep="  ")
        return 0
    if args.cmd == "prompt":
        catalog = english_specs() if args.language == "en" else public_specs()
        prompt = next(t["prompt"] for t in catalog if t["id"] == args.task)
        if args.out:
            args.out.write_text(prompt+"\n", encoding="utf-8")
        else:
            print(prompt)
        return 0
    args.out = args.out or fresh_name(args.cmd)
    if args.out.exists():
        raise ValueError(f"Output directory already exists: {args.out}")
    if args.cmd == "check":
        return candidate(args)
    if args.cmd == "suggest":
        return suggest_candidate(args)
    if args.cmd == "experiment":
        result = pipeline(args.work_dir, args.runtime_dir)
    elif args.cmd == "verify":
        data, drafts, _, repairs, old, _, _ = replay(args.artifacts)
        req = request_for(data, drafts + repairs, set(SPLITS))
        record = run_engine(req)
        new = assess(req, record, drafts + repairs)
        # Error messages vary across engine languages. Compare evidence and classifications.
        def observations(items):
            return {(r["id"], c["case"], c["scope"]): (c["state"], c["actual"])
                    for r in items for c in r["checks"]}
        before, after = observations(old), observations(new)
        if before.keys() != after.keys() or any(
                state != after[k][0] or not equal(v, after[k][1]) for k, (state, v) in before.items()):
            raise ValueError("Fresh native observations differ from the archived experiment")
        result = summary(data, drafts, repairs, new, record)
    else:
        result = study_summary(args.artifacts)
    emit(args.out, result)
    print(json.dumps(result["overview"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print("Error:", error, file=sys.stderr)
        sys.exit(2)
