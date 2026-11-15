"""Check evaluator arithmetic, label integrity and the declared conventional-format gate."""
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).parents[1]
EVAL = runpy.run_path(str(ROOT/'eval/pii/evaluate.py'))


def test_declared_labels_and_split_counts_are_intact():
    cases, manifest = EVAL['load_cases']()
    assert manifest['counts'] == {'development':41, 'holdout':41, 'challenge':12}
    assert {split:sum(c['split']==split for c in cases) for split in manifest['counts']} == manifest['counts']


def test_metrics_count_missed_entities_without_dropping_them(monkeypatch):
    class FixedPredictions:
        def __init__(self, metadata):
            pass

        def _spans(self, text):
            return [(0,14,'EMAIL')] if text=='a@example.test' else []

        def mask_text(self, text):
            return '[MASKED]' if text=='a@example.test' else text

    # Metric arithmetic must not depend on whether a future detector learns these names.
    monkeypatch.setitem(EVAL['evaluate'].__globals__,'EvidenceMasker',FixedPredictions)
    cases=[{'id':'known','split':'development','text':'a@example.test','entities':[
        {'start':0,'end':14,'label':'EMAIL','text':'a@example.test'}]},
        {'id':'miss','split':'development','text':'Arun Shah','entities':[
        {'start':0,'end':9,'label':'PERSON','text':'Arun Shah'}]},
        {'id':'clean','split':'development','text':'Invoice total $250.00.','entities':[]}]
    report=EVAL['evaluate'](cases,split='development')
    assert report['counts']['cases']==3
    assert (report['counts']['tp'],report['counts']['fn'],report['counts']['fp'])==(1,1,0)
    assert report['precision']==1 and report['recall']==.5
    assert report['entity_coverage']==.5 and report['clean_control_preservation']==1


def test_metrics_count_over_redaction_and_no_positive_prediction_explicitly(monkeypatch):
    class FixedPredictions:
        def __init__(self, metadata):
            pass

        def _spans(self, text):
            return [(9,25,'PERSON')]

        def mask_text(self, text):
            return 'Contact: [MASKED].'

    monkeypatch.setitem(EVAL['evaluate'].__globals__,'EvidenceMasker',FixedPredictions)
    cases=[{'id':'false','split':'challenge','text':'Contact: Roof Repair Desk.','entities':[]}]
    report=EVAL['evaluate'](cases,split='challenge')
    assert report['counts']['fp']==1 and report['counts']['extra_masked_chars']>0
    assert report['precision']==0 and report['recall'] is None
    assert report['clean_control_preservation']==0


def test_changed_labels_fail_the_dataset_seal(tmp_path):
    path=tmp_path/'cases.json';path.write_text('{"cases":[]}')
    with pytest.raises(ValueError,match='changed'):
        EVAL['load_cases'](path,ROOT/'eval/pii/manifest.json')


@pytest.mark.parametrize('split',['development','holdout'])
def test_supported_format_completion_gate(split):
    cases,_=EVAL['load_cases']()
    report=EVAL['evaluate'](cases,split=split)
    assert report['counts']['entities']==34
    assert report['counts']['fn']==0 and report['counts']['fp']==0
    assert report['clean_control_preservation']==1


def test_challenge_denominators_include_every_case_regardless_of_detection_quality():
    cases,_=EVAL['load_cases']()
    report=EVAL['evaluate'](cases,split='challenge')
    assert report['counts']['cases']==12
    assert report['counts']['entities']==11 and report['counts']['clean_cases']==1
    assert report['counts']['tp']+report['counts']['fn']==11
    assert len(report['cases'])==12


def test_location_context_does_not_learn_short_integer_as_a_global_identifier():
    from adjudicator.security.evidence import EvidenceMasker,make_masking_metadata
    m=EvidenceMasker(make_masking_metadata(texts=['latitude: 32.']))
    import re
    assert re.fullmatch(r'latitude: \[LOCATION_[a-f0-9]{12}\]\.', m.mask_text('latitude: 32.'))
    assert m.mask_text('Replace 32 shingles for $32.00.')=='Replace 32 shingles for $32.00.'
