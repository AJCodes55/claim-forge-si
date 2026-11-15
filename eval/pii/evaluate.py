"""Offline, span-labeled PII evaluation independent of the frozen claim benchmark."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

from adjudicator.security.evidence import EvidenceMasker, MASKING_VERSION, make_masking_metadata
from adjudicator.security.pii import SCANNER_VERSION

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).with_name('cases.json')
MANIFEST = Path(__file__).with_name('manifest.json')


def load_cases(path=FIXTURE, manifest=MANIFEST):
    raw = path.read_bytes()
    record = json.loads(manifest.read_text(encoding='utf-8'))
    if hashlib.sha256(raw).hexdigest() != record['sha256']:
        raise ValueError('PII evaluation fixtures changed; version them explicitly')
    cases = json.loads(raw)['cases']
    seen = set()
    for case in cases:
        if case['id'] in seen:
            raise ValueError('Duplicate PII evaluation case ID')
        seen.add(case['id'])
        occupied = set()
        for entity in case['entities']:
            start, end = entity['start'], entity['end']
            if not 0 <= start < end <= len(case['text']):
                raise ValueError('PII annotation outside source text')
            if case['text'][start:end] != entity['text']:
                raise ValueError('PII annotation does not match source text')
            positions = set(range(start, end))
            if positions & occupied:
                raise ValueError('Overlapping expected PII annotations')
            occupied |= positions
    return cases, record


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate(cases, *, split):
    """Compare manual expected spans with the spans actually selected for masking.

    Labels were authored independently of the scanner. Strict entity matches count
    boundary errors; character/whole-entity coverage distinguishes leakage from
    harmless extra punctuation. Neither measure establishes real-world privacy.
    """
    totals = defaultdict(int)
    classes = defaultdict(lambda: defaultdict(int))
    details = []
    for case in cases:
        if case['split'] != split:
            continue
        text = case['text']
        masker = EvidenceMasker(make_masking_metadata(case.get('configured'), texts=[text]))
        # Evaluate the operational overlap-selection layer, not duplicate raw regex matches.
        predicted = set(masker._spans(text))
        expected = {(e['start'], e['end'], e['label']) for e in case['entities']}
        true = predicted & expected
        missing, false = expected - predicted, predicted - expected
        for label in {s[2] for s in expected | predicted}:
            classes[label]['tp'] += sum(s[2] == label for s in true)
            classes[label]['fn'] += sum(s[2] == label for s in missing)
            classes[label]['fp'] += sum(s[2] == label for s in false)
        expected_chars = {i for a,b,_ in expected for i in range(a,b)}
        predicted_chars = {i for a,b,_ in predicted for i in range(a,b)}
        uncovered = expected_chars - predicted_chars
        covered_entities = sum(set(range(a,b)) <= predicted_chars for a,b,_ in expected)
        is_clean = not expected
        clean_unchanged = is_clean and masker.mask_text(text) == text
        totals['cases'] += 1
        totals['entities'] += len(expected)
        totals['covered_entities'] += covered_entities
        totals['tp'] += len(true)
        totals['fp'] += len(false)
        totals['fn'] += len(missing)
        totals['pii_chars'] += len(expected_chars)
        totals['masked_pii_chars'] += len(expected_chars & predicted_chars)
        totals['extra_masked_chars'] += len(predicted_chars - expected_chars)
        totals['non_pii_chars'] += len(text) - len(expected_chars)
        totals['clean_cases'] += is_clean
        totals['clean_unchanged'] += clean_unchanged
        for label in {s[2] for s in expected}:
            relevant = [s for s in expected if s[2] == label]
            classes[label]['entities'] += len(relevant)
            classes[label]['fully_covered'] += sum(set(range(a,b)) <= predicted_chars for a,b,_ in relevant)
        details.append({'id': case['id'], 'expected_entities': len(expected),
                        'fully_covered': covered_entities, 'unmasked_pii_chars': len(uncovered),
                        'extra_masked_chars': len(predicted_chars - expected_chars),
                        'missing_exact': [list(s) for s in sorted(missing)],
                        'unexpected_exact': [list(s) for s in sorted(false)],
                        'clean_control_unchanged': clean_unchanged if is_clean else None})
    if not totals['cases']:
        raise ValueError('No evaluation cases for requested split')
    class_metrics = {}
    for label, c in sorted(classes.items()):
        class_metrics[label] = {**dict(c), 'precision': _ratio(c['tp'],c['tp']+c['fp']),
                                'recall': _ratio(c['tp'],c['tp']+c['fn']),
                                'coverage': _ratio(c['fully_covered'],c['entities'])}
    return {'split':split, 'counts':dict(totals),
            'precision':_ratio(totals['tp'],totals['tp']+totals['fp']),
            'recall':_ratio(totals['tp'],totals['tp']+totals['fn']),
            'entity_coverage':_ratio(totals['covered_entities'],totals['entities']),
            'pii_character_coverage':_ratio(totals['masked_pii_chars'],totals['pii_chars']),
            'non_pii_character_redaction_rate':_ratio(totals['extra_masked_chars'],totals['non_pii_chars']),
            'clean_control_preservation':_ratio(totals['clean_unchanged'],totals['clean_cases']),
            'per_class':class_metrics, 'cases':details}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split',choices=['development','holdout','challenge'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    cases,manifest=load_cases()
    report=evaluate(cases,split=args.split)
    report.update({'dataset_version':manifest['dataset_version'],'dataset_sha256':manifest['sha256'],
                   'masking_version':MASKING_VERSION,'scanner_version':SCANNER_VERSION,
                   'created_at_utc':datetime.now(UTC).isoformat(),
                   'implementation_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                     for name in ['src/adjudicator/security/pii.py','src/adjudicator/security/evidence.py']},
                   'limitations':['Synthetic hand-authored fixtures, not real-world or independent human validation.',
                                  'Holdout is predeclared but authored by the same coding agent; not a blinded external audit.',
                                  'No model calls, real claimant data or frozen claim benchmark involved.']})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k in {'split','counts','precision','recall','entity_coverage','per_class'}},indent=2))


if __name__=='__main__':
    main()
