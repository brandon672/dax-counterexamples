"""Compare a margin measure in grouped and scalar contexts on a locked ledger."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

import lab_paths  # Let this CLI import the task package when run directly.
from benchdata.catalog import public_specs
from daxlab import input_hash, run_engine
from experiment import ARTIFACTS, checked_generations, expression, public_jobs
from ledger import read_file
from matrix_queries import build_request
from matrix_score import evaluate, render_markdown
from matrix_view import render
from pilot import new_directory, write_json


FORMAT = "dax-matrix-archive/1"
MODELS = {"qwen": "initial-qwen-coder-7b-07", "phi": "initial-phi4-mini-07"}
AXES = ("fact", "dimension")
SOURCES = ("lock", "candidate", "request", "native")


def candidate_input(raw, source):
    measure = expression(raw)
    if not measure:
        raise ValueError("Enter one DAX measure with an extractable expression.")
    return {"source": source, "raw": raw, "raw_sha256": sha256(raw.encode("utf-8")).hexdigest(),
            "expression": measure, "expression_sha256": sha256(measure.encode("utf-8")).hexdigest()}


def archived_candidate(model):
    records = checked_generations(read_file(ARTIFACTS / "generations.json"), public_jobs(public_specs()))
    record = next(g for g in records if g["id"] == MODELS[model])
    return candidate_input(record["raw"], record["id"])


def build(envelope, candidate, axes, output, *, prior=None):
    request = build_request(envelope, candidate["expression"], axes)
    with new_directory(output) as stage:
        if prior is None:
            native = run_engine(request)
        else:
            if request != prior["request"]:
                raise ValueError("The current ledger, measure, and query builder could not reproduce the archived request.")
            native = prior["native"]
        review = evaluate(request, native)
        review["source"] = candidate["source"]
        review["expression_sha256"] = candidate["expression_sha256"]
        documents = {"lock": envelope, "candidate": candidate, "request": request, "native": native}
        manifest = {"format": FORMAT, "axes": axes,
                    "sha256": {name: input_hash(value) for name, value in documents.items()}}
        for name, value in {**documents, "manifest": manifest, "evaluation": review}.items():
            write_json(stage / f"{name}.json", value)
        (stage / "report.md").write_text(render_markdown(review), encoding="utf-8", newline="\n")
        (stage / "report.html").write_text(render(review, envelope, candidate), encoding="utf-8", newline="\n")
    return review


def replay(archive, output):
    manifest = read_file(archive / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ValueError("Unrecognized matrix review archive.")
    axes = manifest.get("axes")
    if axes not in ([AXES[0]], [AXES[1]], list(AXES)):
        raise ValueError("Invalid date axis list in the archive.")
    docs = {name: read_file(archive / f"{name}.json") for name in SOURCES}
    if manifest.get("sha256") != {name: input_hash(doc) for name, doc in docs.items()}:
        raise ValueError("A ledger, candidate, query, or native record digest differs from the archive manifest.")
    candidate = docs["candidate"]
    if not isinstance(candidate, dict) or not isinstance(candidate.get("raw"), str):
        raise ValueError("The archive has no valid candidate measure.")
    source = candidate.get("source")
    if source == "user":
        rebuilt = candidate_input(candidate["raw"], source)
    else:
        model = next((k for k, ident in MODELS.items() if ident == source), None)
        if model is None:
            raise ValueError("Unrecognized source for the archived model draft.")
        rebuilt = archived_candidate(model)
    if rebuilt != candidate or not isinstance(docs["native"], dict):
        raise ValueError("The archived model draft, expression, or native record is invalid.")
    return build(docs["lock"], rebuilt, axes, output, prior=docs)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare a gross margin measure across matrix and single-cell queries on a locked ledger.")
    subs = parser.add_subparsers(dest="command", required=True)
    live = subs.add_parser("run", help="Run both query layouts and save the results for offline replay")
    live.add_argument("lock", type=Path, help="Locked ledger JSON for task 07")
    choice = live.add_mutually_exclusive_group(required=True)
    choice.add_argument("--formula", type=Path, help="UTF-8 file containing one DAX measure")
    choice.add_argument("--model", choices=MODELS, help="Use a recorded initial model draft for task 07")
    live.add_argument("--axis", choices=(*AXES, "both"), default="both",
                      help="Group by the fact date, the date dimension, or both (default)")
    offline = subs.add_parser("replay", help="Rebuild the report from the archive with Python alone")
    offline.add_argument("archive", type=Path)
    for cmd in (live, offline):
        cmd.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args(argv)
    if args.command == "run":
        candidate = (candidate_input(args.formula.read_bytes().decode("utf-8-sig"), "user")
                     if args.formula is not None else archived_candidate(args.model))
        axes = list(AXES) if args.axis == "both" else [args.axis]
        review = build(read_file(args.lock), candidate, axes, args.out)
    else:
        review = replay(args.archive, args.out)
    for axis, views in review["axes"].items():
        for view in ("matrix", "scalar"):
            counts = views[view]["summary"]
            result = f"{counts['passed']} / {counts['scored']} passed" if counts["scored"] else "No scorable cells"
            print(f"{axis} {view} {result} · {counts['expected_cells']} expected cells")
    print((args.out / "report.html").resolve())
    print((args.out / "report.md").resolve())


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, KeyError, OSError, RecursionError, subprocess.SubprocessError) as exc:
        print(f"Matrix review failed: {exc}", file=sys.stderr)
        sys.exit(2)
