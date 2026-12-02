"""Generate or verify the frozen Chinese wording panel using the pinned local models."""
import argparse
from pathlib import Path
import sys
import tempfile


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[1] / "src"))

import inference
from experiment import MODELS, checked_generations


TASKS = ("revenue", "margin", "customers", "days", "mean_day", "peak_day")
VARIANTS = ("A", "B", "C")


def jobs():
    wording = inference.read_json(HERE / "prompts.json")
    tasks = wording["tasks"]
    if set(tasks) != set(TASKS):
        raise ValueError("Expected the six fixed business measures.")
    batch = []
    for task in TASKS:
        variants = tasks[task]
        if set(variants) != set(VARIANTS) or len(set(variants.values())) != len(VARIANTS):
            raise ValueError(f"Expected three distinct wordings A/B/C for {task}.")
        for variant in VARIANTS:
            prompt = "\n\n".join((wording["schema"], variants[variant], wording["instruction"]))
            for model in MODELS:
                batch.append({"id": f"{task}-{variant}-{model}", "task": task, "model": model, "prompt": prompt})
    return batch


def read_generations(path):
    return checked_generations(inference.read_json(Path(path)), jobs())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    emit = sub.add_parser("jobs", help="Export the 36 compartmentalized generation requests.")
    emit.add_argument("--out", required=True, type=Path)
    run = sub.add_parser("generate", help="Run or resume local inference and verify every record.")
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--runtime-dir")
    run.add_argument("--retry-errors", action="store_true", help="Retry only infrastructure errors and preserve the original attempts.")
    check = sub.add_parser("check", help="Verify prompts, configuration, raw text and extraction without either model.")
    check.add_argument("--input", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "jobs":
        inference.persist(args.out, jobs())
        return 0
    if args.command == "generate":
        with tempfile.TemporaryDirectory() as folder:
            args.jobs = Path(folder) / "jobs.json"
            inference.persist(args.jobs, jobs())
            if inference.generate(args):
                return 1
        source = args.out
    else:
        source = args.input
    verified = read_generations(source)
    print(f"Verified {len(verified)} generations from {len(MODELS)} pinned models.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
