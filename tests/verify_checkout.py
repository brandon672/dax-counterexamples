"""Run the local replay workflow on committed HEAD. Pass --native for Power BI tests."""
import argparse
from contextlib import contextmanager
from io import BytesIO
import os
from pathlib import Path
import shlex
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def checkout(*, native=False):
    """Own both the exported tree and all scratch files created by child processes."""
    with TemporaryDirectory(prefix="dax-verify-", ignore_cleanup_errors=False) as folder:
        tree, scratch = Path(folder) / "checkout", Path(folder) / "tmp"
        scratch.mkdir()
        env = dict(os.environ, TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", DAXLAB_TEST_NATIVE=str(int(native)))
        # A local import path could hide a missing file. The workflow uses assert in -c checks.
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONOPTIMIZE", None)
        data = subprocess.check_output(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT, env=env)
        with ZipFile(BytesIO(data)) as archive:
            print(f"Verifying {archive.comment.decode('ascii')} in {tree}", flush=True)
            archive.extractall(tree)
        yield tree, env


def commands(tree):
    """Support the one-line Python steps in replay.yml. Abort on other run syntax."""
    workflow = tree / ".github/workflows/replay.yml"
    steps = []
    for line in workflow.read_text(encoding="utf-8").splitlines():
        step = line.strip().removeprefix("- ")
        if step.startswith("run:"):
            words = shlex.split(step[4:])
            if words[:1] != ["python"]:
                raise ValueError(f"Unsupported workflow step: {step}")
            steps.append([sys.executable, "-B", *words[1:]])
    if not steps or steps[0][2:5] != ["-m", "unittest", "discover"] or len(steps) < 2:
        raise ValueError("Expected unit tests followed by offline replay checks.")
    return steps


def verify(*, native=False):
    with checkout(native=native) as (tree, env):
        steps = commands(tree)
        for i, command in enumerate(steps, 1):
            print(f"[{i}/{len(steps)}] python {' '.join(command[2:])[:96]}", flush=True)
            subprocess.run(command, check=True, cwd=tree, env=env)
    print(f"Unit tests and {len(steps) - 1} offline checks passed. Temporary checkout removed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="Enable Power BI integration tests on Windows.")
    verify(native=parser.parse_args().native)
