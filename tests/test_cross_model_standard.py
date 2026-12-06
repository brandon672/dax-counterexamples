"""Budget and response checks for the two fixed non-reasoning snapshots."""
from pathlib import Path
import subprocess
import sys
import unittest

STUDY = Path(__file__).resolve().parents[1] / "studies/cross-model"


class StandardSnapshotTests(unittest.TestCase):
    def check(self, source):
        subprocess.run([sys.executable, "-c", source], cwd=STUDY, check=True)

    def test_served_id_and_partial_response_classification(self):
        self.check("""
import standard as s
full, mini = s.MODELS.values()
base = {'status':'completed','model':full,'id':'resp_example','output':[
        {'type':'message','role':'assistant','content':[{'type':'output_text','text':'BLANK()'}]}]}
r = s.decode(base, {'x-request-id':'abc'}, full)
assert (r['status'],r['expression'],r['receipt']['served_model']) == ('completed','BLANK()',full)
assert s.decode(base, {}, mini)['status'] == 'model_mismatch'
for status, extra, expected in [
    ('completed', {}, 'empty'),
    ('incomplete', {'incomplete_details': {'reason':'max_output_tokens'}}, 'truncated'),
    ('completed', {'output':[{'type':'message','role':'assistant','content':[{'type':'refusal','refusal':'r'}]}]}, 'refused')]:
    assert s.decode(dict(base,output=[],status=status)|extra, {}, full)['status'] == expected
""")

    def test_joint_budget_accounts_for_unknown_attempts(self):
        self.check("""
import standard as s
full, mini = s.MODELS
assert sum(s.exposure(k)*10 for k in s.MODELS)==1_671_168_000
shared=s.Budget(s.LIMIT - s.exposure(full))
a,b=s.LaneBudget(shared,full),s.LaneBudget(shared,mini)
a.reserve()
a.settle(None)
try:b.reserve()
except RuntimeError:pass
else:raise AssertionError('lost-receipt reserve must block the other snapshot')
a.settle({'usage':{'input_tokens':10,'output_tokens':5}})
b.reserve()
assert shared.spent == s.LIMIT - s.exposure(full) + 60_000 + s.exposure(mini)
""")
