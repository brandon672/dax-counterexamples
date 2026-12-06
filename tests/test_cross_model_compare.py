"""The budget follow-up must preserve task provenance and executable-only denominators."""
from pathlib import Path
import subprocess
import sys
import unittest

STUDY = Path(__file__).resolve().parents[1] / "studies/cross-model"


class CrossModelComparisonTests(unittest.TestCase):
    def check_in_study(self, code):
        subprocess.run([sys.executable, "-c", code], cwd=STUDY, check=True)

    def test_requests_keep_only_two_permitted_followup_changes(self):
        self.check_in_study("""
import compare
import generate
import study
jobs = generate.requests_for(study.public_prompts(), study.SYSTEM)
profiles = generate.settings()
for lane in compare.LANES:
    for tid in generate.IDS:
        source = compare.source_lane(lane, tid)
        ident = compare.identity(source, tid, jobs, profiles, 'fixture', 'commit')
        base = 'openai' if lane in ('medium', 'low') else source
        req = dict(ident['request'])
        if source.endswith('-16384'):
            assert req.pop('max_output_tokens') == 16384
            assert req.pop('reasoning') == {'effort': lane}
            req.update(max_output_tokens=4096, reasoning={'effort':'medium'})
        assert req == jobs[base][tid]
assert [i for i in generate.IDS if compare.source_lane('medium',i)=='openai'] == ['02','03','04','05','09']
""")

    def test_hidden_miss_denominator_excludes_errors_and_screen_only_mismatch(self):
        self.check_in_study("""
import compare
def result(task, classification, executable, hidden_wrong, detail, mixed):
    return {'task':task, 'classification':classification, 'executable':executable,
            'hidden_wrong':hidden_wrong, 'generation_status':'completed', 'native':{},
            'formula_present':True, 'all_27_correct':False,
            'detail_screen':detail, 'mixed_screen':mixed}
rows = [result('01','wrong',True,True,True,False), result('02','compile_error',False,None,False,False),
        result('03','wrong',True,False,False,True)]
summary = compare.summarize(rows)
assert summary['executable'] == 2 and summary['screen_miss_denominator'] == 1
assert summary['false_accepts'] == {'detail_screen':1,'mixed_screen':0}
assert summary['screen_disagreements_on_hidden_wrong'] == ['01']
assert compare.summarize(rows[1:])['screen_miss_denominator'] == 0
""")

    def test_rehashed_record_cannot_change_the_requested_prompt_or_expression(self):
        self.check_in_study("""
import tempfile
from pathlib import Path
import compare
import generate
import study
from inference import persist, fingerprint
jobs = generate.requests_for(study.public_prompts(), study.SYSTEM)
ident = compare.identity('qwen-coder-7b', '01', jobs, generate.settings(), 'freeze', 'commit')
record = dict(ident, **generate.received('qwen-coder-7b', {
    'model':'qwen-coder-7b','choices':[{'message':{'role':'assistant','content':'1'},'finish_reason':'stop'}]},{}))
with tempfile.TemporaryDirectory() as folder:
    p = Path(folder) / '01.json'
    generate.checkpoint(p, record)
    assert compare.read_candidate(p, ident)['expression'] == '1'
    modified = dict(record, request=dict(record['request'],messages=[]))
    modified['request_sha256'] = fingerprint(modified['request'])
    for bad in [modified, dict(record, expression='999'), dict(record, raw='2')]:
        generate.checkpoint(p, bad)
        try:
            compare.read_candidate(p, ident)
        except ValueError:
            continue
        raise AssertionError('Untrusted draft was accepted')
""")
