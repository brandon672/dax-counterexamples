"""Collect or verify first-draft responses to a fixed account-balance task."""
import argparse
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[1] / "src"))

import inference
from experiment import MODELS, checked_generations


def jobs():
    wording = inference.read_json(HERE / "prompts.json")
    variants = wording["wordings"]
    if set(variants) != {"A", "B", "C"} or len(set(variants.values())) != 3:
        raise ValueError("Expected three distinct business descriptions A, B and C.")
    panel = []
    for variant in ("A", "B", "C"):
        prompt = "\n\n".join((wording["schema"], variants[variant], wording["instruction"]))
        for model in MODELS:
            panel.append({"id": f"balance-{variant}-{model}", "task": "balance",
                          "model": model, "prompt": prompt})
    return panel


def read_generations(path):
    return checked_generations(inference.read_json(Path(path)), jobs())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("jobs", help="Export the six frozen requests without calling a model.")
    export.add_argument("--out", type=Path, required=True)
    run = sub.add_parser("generate", help="Run the pinned local models, then verify the full panel.")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--runtime-dir")
    run.add_argument("--retry-errors", action="store_true", help="Retry infrastructure errors only.")
    check = sub.add_parser("check", help="Verify job identities, model metadata and raw response hashes.")
    check.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "jobs":
        inference.persist(args.out, jobs())
        return 0
    if args.action == "generate":
        with tempfile.TemporaryDirectory() as folder:
            args.jobs = Path(folder) / "jobs.json"
            inference.persist(args.jobs, jobs())
            if inference.generate(args):
                return 1
        evidence = args.out
    else:
        evidence = args.input
    panel = read_generations(evidence)
    print(f"Verified {len(panel)} responses from {len(MODELS)} models.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
