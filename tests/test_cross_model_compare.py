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

    def test_new_standard_snapshots_share_frozen_public_input(self):
        self.check_in_study("""
import compare
import generate
import study
base = generate.requests_for(study.public_prompts(),study.SYSTEM)
profiles = generate.settings()
for lane, snapshot in compare.STANDARD_MODELS.items():
    for task in generate.IDS:
        identity = compare.identity(lane, task, base, profiles, 'fixture', 'commit')
        request = dict(base['openai'][task])
        request.pop('reasoning')
        request.update(model=snapshot, max_output_tokens=16384, temperature=0)
        assert identity['request'] == request
        assert identity['profile']['model'] == snapshot
        assert identity['profile']['parameters'] == {k: request[k] for k in
            ['max_output_tokens','temperature','store','stream']}
        assert 'reasoning' in base['openai'][task]
""")

    def test_wrong_cells_preserve_type_level_coordinate_and_evidence(self):
        self.check_in_study("""
import compare
cells = [dict(state='pass') for i in range(9)]
cells[3] = dict(entity='A', date='2025-01-01', expected=0, actual=None, state='wrong')
cells[6] = dict(entity='B', date=None, expected=2, actual=3, state='wrong')
cells[8] = dict(entity=None, date=None, expected=None, actual=0, state='wrong')
results = {'setting': {'07': {'classification':'wrong','draft_sha256':'d',
    'native':{'screen':{'cells':cells,'native_sha256':'n'}}},
    '08':{'classification':'compile_error'}}}
errors = compare.counterexamples(results)
assert [e['mismatch'] for e in errors] == ['unexpected_blank','unequal_numbers','unexpected_number']
assert [e['level'] for e in errors] == ['detail','subtotal','grand total']
assert errors[0]['id'] == 'setting/07/screen/3'
assert errors[0]['actual'] is None and errors[0]['expected'] == 0
assert all(e['draft_sha256']=='d' and e['native_sha256']=='n' for e in errors)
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

    def test_matrix_failure_requires_repeated_failure_and_nine_valid_controls(self):
        self.check_in_study("""
from copy import deepcopy
import compare
import study
task = study.task_list()[6]
ledger = task['ledgers'][0]
request = study.native_request(task, ledger, 'COUNTROWS(Sales)')
probe = compare.matrix_diagnostic(request, ledger)
assert request['queries']['dimension']['matrix'] == probe['queries']['dimension']['matrix'][:1]
assert len(probe['queries']['dimension']['matrix']) == 10
assert '[Candidate]' not in probe['queries']['dimension']['scalar'][0]
def errors(indices):
    return {'rows':[], 'errors':[{'batch':i, 'message':'Query failed'} for i in indices]}
def record(req, matrix, controls):
    return {'input_sha256':compare.fingerprint(req), 'result':{
        'engine':'Microsoft Power BI Desktop Tabular (msmdsrv)', 'version':'fixture',
        'definition_error':None, 'axes':{'dimension':{'matrix':matrix,'scalar':controls}}}}
rows=[]
for e,d in study.coordinates(ledger):
    dates = [d] if d else ledger['dates']
    expected=study.advanced_tasks.oracle(task['id'],ledger,e,dates)
    rows.append({'EntityKey':e,'DayKey':d,'ReferenceValue':expected,'CandidateValue':expected,
                 'CandidateError':False,'ScopeValue':11 if d else 10 if e else 0,
                 'EntityCount':1 if e else 2,'DateMembers':','.join(dates)})
raw=record(request,errors([0]),errors([]))
receipt=record(probe,errors(range(10)),{'rows':rows,'errors':[]})
panel=compare.failed_matrix(task,ledger,request,raw,probe,receipt)
assert panel['cells']==[] and panel['diagnostic']['failed_coordinate_indices']==list(range(9))
for field in ('invalid control','missing repeat'):
    bad=deepcopy(receipt)
    if field=='invalid control':
        bad['result']['axes']['dimension']['scalar']['rows'][0]['CandidateValue'] = 999
    else:
        bad['result']['axes']['dimension']['matrix']['errors'].pop(0)
    try:
        compare.failed_matrix(task,ledger,request,raw,probe,bad)
    except ValueError:
        continue
    raise AssertionError('Unverified matrix failure was accepted')
""")
