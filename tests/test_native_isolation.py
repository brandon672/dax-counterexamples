"""The public CEGIS guard must be able to load Tabular without a task catalog."""
from pathlib import Path
import subprocess
import sys
import unittest


class NativeIsolationTests(unittest.TestCase):
    def test_worker_keys_match_frozen_request_encoding(self):
        source = Path(__file__).resolve().parents[1] / "src"
        script = r'''
import sys
sys.path.insert(0, sys.argv[1])
import daxlab
from request_identity import input_hash
for value in ({"date": None, "store": "\u69d0\u8857", "amount": -0.5},
              {"z": [{"row": 1, "active": False}], "a": "\nQuote: \""}):
    assert input_hash(value) == daxlab.input_hash(value)
'''
        subprocess.run([sys.executable, "-I", "-B", "-c", script, str(source)], check=True)

    def test_worker_import_never_opens_a_fixture_or_imports_a_task_factory(self):
        # Start outside the test runner, whose other tests may already have
        # imported the private study. Constructing the wrapper starts no engine.
        source = Path(__file__).resolve().parents[1] / "src"
        script = r'''
import hashlib
import sys
sys.path.insert(0, sys.argv[1])
blocked = {"cases", "daxlab", "minimize_cases", "study", "context_native",
           "core_tasks", "advanced_tasks"}

def audit(event, args):
    if event == "import" and args[0].split(".")[-1] in blocked:
        raise AssertionError(args[0])
    if event == "open" and str(args[0]).lower().endswith((".zip", ".json", ".dax", ".csv")):
        raise AssertionError(args[0])
    if event.startswith(("socket.", "subprocess.")):
        raise AssertionError(event)

sys.addaudithook(audit)
from minimize_native import NativeSession, input_hash
assert not blocked.intersection(sys.modules)
assert NativeSession().metrics["engine_starts"] == 0
expected = '{"a":null,"b":"\u00e9"}'.encode("utf-8")
assert input_hash({"b": "\u00e9", "a": None}) == hashlib.sha256(expected).hexdigest()
'''
        subprocess.run([sys.executable, "-I", "-B", "-c", script, str(source)], check=True)
