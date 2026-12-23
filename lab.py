"""Run a DAX Counterexample Lab experiment or start the local workbench."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "src"
CORE = {
    "replay": "Verify the context study, cross-model scores, single-store outcomes, repairs and balances",
    "probe": "Check DAX measures across filter contexts, partitions and ledger changes",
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
    if not args or args == ["--context"]:
        import context_evidence
        context_evidence.show(context_evidence.replay())
        if args:
            return
    studies = {
        "--cross-model": ("cross-model/compare.py", "--bundle"),
        "--repair": ("repair/repair.py", "replay"),
        "--single-store": ("minimization/single_store.py", "replay"),
    }
    selected = next((name for name in studies if name in args), None)
    if selected and args != [selected]:
        raise SystemExit(f"Use 'python lab.py replay {selected}' on its own.")
    if not args or selected:
        for name, (path, mode) in studies.items():
            if selected is None or name == selected:
                subprocess.run([sys.executable, str(ROOT / "studies" / path), mode], check=True)
        if selected:
            return
    if "--help" in args or "-h" in args:
        print("python lab.py replay                 Verify all five archived studies")
        print("python lab.py replay --context       Rebuild the five integrated context tables")
        print("python lab.py replay --cross-model   Verify the 60 original drafts")
        print("python lab.py replay --repair        Verify paired repair inputs and hidden scores")
        print("python lab.py replay --single-store  Verify two supplementary native evaluations")
        print("\nClosing-balance replay options")
    sys.path.insert(0, str(ROOT / "studies/account-balance"))
    sys.argv = ["lab.py", "replay", *args]
    runpy.run_module("run_balance", run_name="__main__")


def main():
    sys.path.insert(0, str(SOURCE))
    from cli_help import QUICK_START
    parser = argparse.ArgumentParser(
        description=QUICK_START,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Commands\n" + "\n".join(f"  {name:<10} {description}" for name, description in CORE.items())
               + "\n\nUse 'python lab.py probe --help' for your own schema or a saved check."
                 "\nUse 'python lab.py tools' for historical study and collection commands.",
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

    if command == "replay":
        replay(sys.argv[2:])
    else:
        sys.argv = [f"lab.py {command}", *sys.argv[2:]]
        runpy.run_module(command, run_name="__main__")


if __name__ == "__main__":
    main()
