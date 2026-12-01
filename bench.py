"""DAX Counterexample Lab: replay the study or test a new measure on native Tabular."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from benchdata.catalog import public_specs
from daxlab import read_json, write_json, run_engine
from experiment import (ROOT, ARTIFACTS, SPLITS, assess, checked_generations, dataset, expression,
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


def generate(jobs, out, runtime):
    if not jobs:
        save(out, [])
        return
    job_path = out.with_name(out.stem+"-jobs.json")
    save(job_path, jobs)
    command = [sys.executable, str(ROOT/"inference.py"), "generate", "--jobs", str(job_path),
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
    check = sub.add_parser("check", help="Check a local measure on Power BI Desktop's engine")
    check.add_argument("--formula", type=Path, required=True)
    for cmd in (prm, check):
        cmd.add_argument("--task", choices=[t["id"] for t in public_specs()], required=True)
    rep = sub.add_parser("reproduce", help="Offline: rebuild the report and study from observed data")
    live = sub.add_parser("verify", help="Live: rerun all archived initial and repaired measures")
    for cmd in (rep, live):
        cmd.add_argument("--artifacts", type=Path, default=ARTIFACTS)
    run = sub.add_parser("experiment", help="Generate, execute, repair once and evaluate from scratch")
    run.add_argument("--runtime-dir", type=Path)
    run.add_argument("--work-dir", type=Path, required=True, help="Resumable directory for raw experiment records")
    for cmd in (rep, live, run, check):
        cmd.add_argument("--out", type=Path, help="Fresh output directory, defaults to runs/<command>-<time>")
    args = parser.parse_args()
    if args.cmd == "list":
        for t in public_specs():
            print(t["id"], t["family"], t["title"], sep="  ")
        return 0
    if args.cmd == "prompt":
        prompt = next(t["prompt"] for t in public_specs() if t["id"] == args.task)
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
        from experiment import equal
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
