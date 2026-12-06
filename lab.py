"""Run a DAX Counterexample Lab experiment or start the local workbench."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "src"
CORE = {
    "replay": "Verify the six model settings and the original closing-balance study offline",
    "minimize": "Reduce a DAX failure with ddmin or replay its row-deletion certificate",
    "studio": "Start the local workbench",
    "bench": "Explore the twelve tasks, check a measure or reproduce the benchmark",
}
TOOLS = {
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


def replay(args):
    if args == ["--cross-model"] or not args:
        subprocess.run([sys.executable, str(ROOT / "studies/cross-model/compare.py"), "--bundle"], check=True)
        if args:
            return
    if "--cross-model" in args:
        raise SystemExit("Use 'python lab.py replay --cross-model' to replay the bundled six settings.")
    if "--help" in args or "-h" in args:
        print("python lab.py replay                 Verify the six settings and the closing-balance study")
        print("python lab.py replay --cross-model   Verify the six settings alone")
        print("\nClosing-balance replay options")
    sys.path.insert(0, str(ROOT / "studies/account-balance"))
    sys.argv = ["lab.py", "replay", *args]
    runpy.run_module("run_balance", run_name="__main__")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {name:<10} {description}" for name, description in CORE.items())
               + "\n\nUse 'python lab.py tools' for historical study and collection commands.",
    )
    parser.add_argument("command", nargs="?", metavar="COMMAND",
                        help="choose a command below")
    if len(sys.argv) == 1:
        parser.print_help()
        return
    args = parser.parse_args(sys.argv[1:2])
    command = args.command
    if command == "tools":
        for group, commands in (("Core commands", CORE), ("Historical and maintenance commands", TOOLS)):
            print(group)
            for name, description in commands.items():
                print(f"  {name:<18} {description}")
        return
    if command not in CORE and command not in TOOLS:
        parser.error(f"unknown command '{command}'. Use 'python lab.py tools' to list commands.")

    sys.path.insert(0, str(SOURCE))
    if command == "replay":
        replay(sys.argv[2:])
    else:
        sys.argv = [f"lab.py {command}", *sys.argv[2:]]
        runpy.run_module(command, run_name="__main__")


if __name__ == "__main__":
    main()
