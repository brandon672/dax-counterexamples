"""Run a DAX Counterexample Lab experiment or start the local workbench."""
import argparse
from pathlib import Path
import runpy
import sys


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "src"
COMMANDS = {
    "minimize": "Reduce a DAX failure with ddmin or replay its row-deletion certificate",
    "studio": "Start the local workbench",
    "bench": "Explore the twelve tasks, check a measure or reproduce the benchmark",
    "ledger": "Lock or replay a business ledger",
    "matrix": "Compare two date axes in a Power BI matrix",
    "pilot": "Collect or replay independent ledger submissions",
    "feedback_study": "Replay the paired feedback study",
    "blank_study": "Replay the BLANK-handling study",
    "daxlab": "Run the original two-task prototype",
    "prepare_inference": "Download the pinned model files",
    "inference": "Run a model using the local inference backend",
    "audit_empty_store": "Rebuild the Store C scoring audit",
    "review_case_html": "Render the Store C review page",
    "cases": "Check the prototype's hand-calculated examples",
}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Start with 'python lab.py replay'. "
               "Use 'python lab.py tools' for the full command list.",
    )
    parser.add_argument("command", nargs="?", metavar="COMMAND",
                        help="replay, studio, bench, or tools")
    if len(sys.argv) == 1:
        parser.print_help()
        return
    args = parser.parse_args(sys.argv[1:2])
    command = args.command
    if command == "tools":
        print("replay             Replay the closing-balance study from its archived results")
        for name, description in COMMANDS.items():
            print(f"{name:<18} {description}")
        return
    if command != "replay" and command not in COMMANDS:
        parser.error(f"unknown command '{command}'. Use 'python lab.py tools' to list commands.")

    sys.path.insert(0, str(SOURCE))
    sys.argv = [f"lab.py {command}", *sys.argv[2:]]
    if command == "replay":
        sys.path.insert(0, str(ROOT / "studies" / "account-balance"))
        sys.argv[0] = "lab.py"
        sys.argv.insert(1, "replay")
        runpy.run_module("run_balance", run_name="__main__")
    else:
        runpy.run_module(command, run_name="__main__")


if __name__ == "__main__":
    main()
