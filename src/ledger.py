"""Create, lock and review user-authored Power BI test ledgers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import lab_paths  # Let this CLI import the task package when run directly.
from ledger_model import loads, lock, template


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def read_file(path):
    return loads(path.read_text(encoding="utf-8-sig"))


def new_json(path, value):
    """Publish fully written JSON without replacing an existing submission."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / "new.json"
        staged.write_text(json_text(value), encoding="utf-8", newline="\n")
        if os.name == "nt":
            os.rename(staged, path)
        else:
            os.link(staged, path)


def review_to_directory(envelope, output, recording=None):
    from ledger_report import render_report
    from ledger_review import review

    if output.exists():
        raise ValueError(f"Choose a new output directory. This directory already exists: {output}")
    evaluation, native = review(envelope, recording)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / "result"
        staged.mkdir()
        for name, value in (("lock.json", envelope), ("evaluation.json", evaluation), ("native.json", native)):
            (staged / name).write_text(json_text(value), encoding="utf-8", newline="\n")
        (staged / "report.html").write_text(render_report(evaluation), encoding="utf-8", newline="\n")
        staged.rename(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    tmpl = subs.add_parser("template", help="Write an answer-free draft")
    tmpl.add_argument("--task", required=True, choices=("05", "07"))
    freeze = subs.add_parser("lock", help="Save a submission before looking at computed results")
    freeze.add_argument("draft", type=Path)
    freeze.add_argument("--previous", type=Path, help="Earlier locked submission for the same task")
    live = subs.add_parser("review", help="Run a saved submission on the native Power BI engine")
    replay = subs.add_parser("replay", help="Rebuild a report from a locked submission and native observations")
    for cmd in (live, replay):
        cmd.add_argument("envelope", metavar="LOCK.json", type=Path)
    replay.add_argument("--recording", required=True, type=Path)
    for cmd in (tmpl, freeze, live, replay):
        cmd.add_argument("--out", required=True, type=Path, help="New file for template/lock, new directory for review/replay")
    args = parser.parse_args(argv)
    if args.command == "template":
        new_json(args.out, template(args.task))
    elif args.command == "lock":
        previous = read_file(args.previous) if args.previous else None
        if args.previous is not None and not isinstance(previous, dict):
            raise ValueError("--previous must point to a valid locked revision.")
        new_json(args.out, lock(read_file(args.draft), previous))
    else:
        recording = read_file(args.recording) if args.command == "replay" else None
        if args.command == "replay" and not isinstance(recording, dict):
            raise ValueError("Replay requires a valid native recording.")
        review_to_directory(read_file(args.envelope), args.out, recording)
    print(args.out.resolve())


if __name__ == "__main__":
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (KeyError, ValueError, OSError, subprocess.SubprocessError, RecursionError) as exc:
        print(f"Ledger review failed: {exc}", file=sys.stderr)
        sys.exit(2)
