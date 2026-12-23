"""Run and replay the paired DAX feedback study with pinned local models."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from bench import generate, save
from benchdata.catalog import public_specs
from daxlab import input_hash, read_json, run_engine
from experiment import (ARTIFACTS, ROOT, SPLITS, assess, checked_generations, initial_eval,
                        plan_repairs, request_for, split_state)
from feedback_report import TARGETED_ARM, build_report
from feedback_rules import analyze
from feedback_transfer import transfer_cases
from inference import GENERATION, SERVER_ARGS, SYSTEM
from prepare_inference import MANIFEST


STUDY = ROOT / "studies" / "feedback"
ARCHIVE = STUDY / "recordings"
PARTITIONS = {"development": {"base", "dev", "probe"}, "heldout": {"heldout"}, "transfer": {"transfer"}}
TARGETED_PARENTS = {"initial-qwen-coder-7b-02", "initial-phi4-mini-02"}


def inputs():
    tasks, drafts, _, _, visible = initial_eval(ARTIFACTS / "generations.json", ARTIFACTS / "development.json")
    requests = [j for j in plan_repairs(tasks, visible, drafts) if j["arm"] == "compiler"]
    if len(requests) != 16 or len({j["feedback"] for j in requests}) != 1:
        raise ValueError("The frozen execution-failure cohort has changed.")
    public = {t["id"]: t for t in public_specs()}
    original = {g["id"]: g for g in drafts}
    notes = read_json(STUDY / "reviewer_notes.json")["notes"]
    extra = {n["parent"]: n["feedback"] for n in notes}
    if len(notes) != 2 or set(extra) != TARGETED_PARENTS or any(not note.strip() for note in extra.values()):
        raise ValueError("Expected two task-specific hints for task 02.")
    jobs, arms = [], []
    for archived in requests:
        parent, task_id = archived["parent"], archived["task"]
        issues = analyze(original[parent]["expression"], public[task_id]["schema"])
        generic = archived["feedback"]
        marker = "\n\n核对反馈：\n" + generic + "\n\n请修改一次"
        if archived["prompt"].count(marker) != 1:
            raise ValueError("The original prompt template has changed.")
        choices = [("generic", ""), ("located", "\n".join(i["message"] for i in issues))]
        if parent in extra:
            choices.append((TARGETED_ARM, extra[parent]))
        for arm, note in choices:
            feedback = generic + ("\n" + note if note else "")
            fallback = arm == "located" and not issues
            key = f"{'generic' if fallback else arm}-{parent}"
            if not fallback:
                prompt = archived["prompt"].replace(marker, "\n\n核对反馈：\n" + feedback + "\n\n请修改一次")
                jobs.append({"id": key, "model": archived["model"], "task": task_id, "prompt": prompt})
            arms.append({"parent": parent, "task": task_id, "model": archived["model"], "arm": arm,
                         "generation_id": key, "shared_control": fallback, "localized": bool(issues),
                         "diagnostics": issues, "feedback": feedback})
    included = {j["task"] for j in requests}
    new = transfer_cases()
    tasks = [t for t in tasks if t["id"] in included]
    for t in tasks:
        case = new[t["id"]]
        if case["split"] != "transfer" or case["id"] in {c["id"] for c in t["cases"]}:
            raise ValueError("Invalid transfer case.")
        t["cases"].append(case)
    plan = {"protocol": 1, "parent_study": "1.0.0", "transfer_sha256": input_hash(new),
            "task_ids": sorted(included), "system_prompt": SYSTEM, "generation": GENERATION,
            "runtime": MANIFEST["runtime"], "models": MANIFEST["models"], "server_args": SERVER_ARGS,
            "jobs": jobs, "arms": arms}
    return tasks, plan


def freeze(work):
    _, plan = inputs()
    work.mkdir(parents=True, exist_ok=True)
    path = work / "plan.json"
    if path.exists():
        if read_json(path) != plan:
            raise ValueError("This directory already contains a different experiment plan.")
    else:
        if any(work.iterdir()):
            raise ValueError("A new experiment requires an empty directory.")
        save(path, plan)
    return plan


def verified_inputs(work):
    tasks, plan = inputs()
    if read_json(work / "plan.json") != plan:
        raise ValueError("Archived plan differs from reconstructed inputs.")
    return tasks, plan


def generation_inputs(work, tasks, plan):
    jobs = plan["jobs"]
    if read_json(work / "responses-jobs.json") != jobs:
        raise ValueError("The inference job list does not match the plan.")
    candidates = checked_generations(read_json(work / "responses.json"), jobs)
    req = request_for(tasks, candidates, set(SPLITS) | {"transfer"})
    return candidates, req


def run(work, runtime):
    freeze(work)
    tasks, plan = verified_inputs(work)
    generate(plan["jobs"], work / "responses.json", runtime)
    candidates, req = generation_inputs(work, tasks, plan)
    path = work / "native.json"
    if path.exists():
        assess(req, read_json(path), candidates)
    else:
        rec = run_engine(req)
        assess(req, rec, candidates)
        save(path, rec)


def scored(work):
    tasks, plan = verified_inputs(work)
    candidates, req = generation_inputs(work, tasks, plan)
    rec = read_json(work / "native.json")
    reports = {r["id"]: r for r in assess(req, rec, candidates)}
    generations = {c["id"]: c for c in candidates}
    rows = []
    for arm in plan["arms"]:
        key = arm["generation_id"]
        checks = reports[key]["checks"]
        if len(checks) == 0 or any(not any(c["split"] in splits for c in checks) for splits in PARTITIONS.values()):
            raise ValueError("Missing scoring partition.")
        outcomes = {k + "_pass": split_state([c for c in checks if c["split"] in splits]) == "pass"
                    for k, splits in PARTITIONS.items()}
        g = generations[key]
        rows.append({**arm, **outcomes, "extracted": bool(g["expression"]),
                     "execution_pass": all(c["state"] in {"pass", "mismatch"} for c in checks),
                     "raw": g["raw"], "expression": g["expression"], "checks": checks,
                     "generation_status": g["status"], "usage": g["usage"]})
    return rows


def export(rows, destination):
    from feedback_view import render_comparison
    from paper_render import to_html
    if destination.exists():
        raise ValueError("Choose a new output directory for the report.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp) / "release"
        stage.mkdir()
        paper = build_report(rows)
        (stage / "REPORT.md").write_text(paper, encoding="utf-8", newline="\n")
        (stage / "report.html").write_text(to_html(paper, language="en"), encoding="utf-8", newline="\n")
        parents = {g["id"]: g["expression"] for g in checked_generations(
            read_json(ARTIFACTS / "generations.json"), read_json(ARTIFACTS / "generations-jobs.json"))}
        (stage / "compare.html").write_text(render_comparison(rows, parents), encoding="utf-8", newline="\n")
        save(stage / "evaluation.json", rows)
        stage.rename(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="cmd", required=True)
    pre = cmds.add_parser("freeze", help="Freeze the full study inputs before generation")
    collect = cmds.add_parser("run", help="Collect or resume model responses and native observations")
    for cmd in (pre, collect):
        cmd.add_argument("--work-dir", required=True, type=Path)
    collect.add_argument("--runtime-dir", type=Path)
    rep = cmds.add_parser("replay", help="Offline replay from archived model and native evidence")
    rep.add_argument("--work-dir", default=ARCHIVE, type=Path)
    rep.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "freeze":
        plan = freeze(args.work_dir)
        print("Frozen requests:", len(plan["jobs"]), "strategy rows:", len(plan["arms"]))
    elif args.cmd == "run":
        run(args.work_dir, args.runtime_dir)
        print("Model responses and native observations are ready:", args.work_dir)
    else:
        rows = scored(args.work_dir)
        export(rows, args.out)
        print("Rebuilt", len(rows), "strategy rows:", args.out)


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        print("Feedback study:", exc, file=sys.stderr)
        sys.exit(2)
