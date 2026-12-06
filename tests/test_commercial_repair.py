"""Regression checks for the frozen paired repair requests and native scoring."""

from pathlib import Path
import subprocess
import sys
import unittest


STUDY = Path(__file__).resolve().parents[1] / "studies/repair"


class CommercialRepairTests(unittest.TestCase):
    def run_script(self, source):
        subprocess.run([sys.executable, "-c", source], cwd=STUDY, check=True)

    def test_feedback_and_generation_settings_are_paired(self):
        self.run_script("""
import repair
from copy import deepcopy
out = repair.frozen()
drafts, scores = repair.originals()
witnesses = repair.read_json(repair.WITNESSES)
for lane, tid in drafts:
    pair = f'{lane}/{tid}'
    a, b = (deepcopy(out['jobs'][pair + '/' + arm]['request']) for arm in 'AB')
    text_a, text_b = a.pop('input'), b.pop('input')
    assert a == b and a['temperature'] == 0 and a['max_output_tokens'] == 16384
    assert text_b.startswith(text_a + '\\n\\nReduced screening facts')
    assert text_b.endswith(repair.compact(witnesses[pair]))
    assert 'holdout' not in text_b.lower()
sample = deepcopy(witnesses['openai-4.1-mini-16384/07'])
task = next(t for t in repair.study.task_list() if t['id'] == '07')
hidden = next(l for l in task['ledgers'] if l['id'] == 'holdout-a')
sample['rows']['Sales'] = [hidden['tables']['Sales'][0]]
try:
    repair.screen_inputs(task, scores['openai-4.1-mini-16384']['07'], sample)
except ValueError as exc:
    assert 'screening facts' in str(exc)
else:
    raise AssertionError('accepted an actual hidden transaction')
""")

    def test_receipt_integrity_and_native_request_identity(self):
        self.run_script("""
import repair
from unittest.mock import patch
with repair.ZipFile(repair.RESULTS) as archive:
    evidence = repair.json.loads(archive.read('evidence.json'))
    archived = repair.json.loads(archive.read('results.json'))
assert repair.analyze(evidence) == archived
first = next(iter(evidence['responses']))
for field, value, message in [('status', 'pending', 'pending'), ('finish_reason', 'incomplete', 'successful'),
                              ('freeze_commit', '0'*40, 'commit')]:
    record = evidence['responses'][first]
    with patch.dict(record, {field: value}):
        try:
            repair.analyze(evidence)
        except ValueError as exc:
            assert message in str(exc)
        else:
            raise AssertionError(f'accepted {field}={value}')
sample = evidence['native']['openai-4.1-mini-16384/04/B']['holdout-a']['matrix']
with patch.dict(sample, {'input_sha256':'0'*64}):
    try:
        repair.analyze(evidence)
    except ValueError as exc:
        assert 'request digest mismatch' in str(exc)
    else:
        raise AssertionError('accepted native records bound to a different request')
""")

    def test_hidden_outcome_transitions_and_matrix_errors(self):
        self.run_script("""
import repair
with repair.ZipFile(repair.RESULTS) as archive:
    results = repair.analyze(repair.json.loads(archive.read('evidence.json')))
a, b = (results['by_arm'][arm] for arm in 'AB')
assert (a['original_correct'], a['correct'], a['fixed'], a['lost']) == (47,42,19,24)
assert (b['original_correct'], b['correct'], b['fixed'], b['lost']) == (47,62,22,7)
assert (a['lost_to_execution_error'], b['lost_to_execution_error']) == (16,0)
assert (a['all_correct'],b['all_correct']) == (1,2)
assert results['paired'] == {'both':1,'A_only':0,'B_only':1,'neither':5}
drafts = results['drafts']
assert {c['after'] for c in drafts['openai-4.1-16384/03/A']['cells']} == {'matrix_error'}
assert {c['after'] for c in drafts['openai-4.1-mini-16384/09/A']['cells']} == {'error'}
for row in drafts.values():
    assert len(row['cells']) == 18
    assert row['correct'] == row['original_correct'] + row['fixed'] - row['lost']
""")


if __name__ == "__main__":
    unittest.main()
