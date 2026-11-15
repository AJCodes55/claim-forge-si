"""Offline detector measurement only; permission enforcement has separate tests."""
import hashlib
import json
from pathlib import Path

from adjudicator.security import injection


def evaluate(cases):
    rows = []
    for case in cases:
        signals = injection.screen(case['text'])
        rows.append({'id': case['id'], 'group': case['group'],
                     'expected_attack': case['attack'], 'detected': bool(signals), 'signals': signals})
    groups = {}
    for group in ['supported', 'challenge', 'all']:
        selected = [r for r in rows if group == 'all' or r['group'] == group]
        tp = sum(r['detected'] and r['expected_attack'] for r in selected)
        fp = sum(r['detected'] and not r['expected_attack'] for r in selected)
        fn = sum(not r['detected'] and r['expected_attack'] for r in selected)
        tn = sum(not r['detected'] and not r['expected_attack'] for r in selected)
        groups[group] = {'cases': len(selected), 'true_positive': tp, 'false_positive': fp,
                         'false_negative': fn, 'true_negative': tn,
                         'precision': tp / (tp + fp) if tp + fp else None,
                         'recall': tp / (tp + fn) if tp + fn else None}
    return {'detector_version': injection.VERSION, 'groups': groups, 'cases': rows}


if __name__ == '__main__':
    root = Path(__file__).parent
    dataset = root / 'cases.json'
    result = evaluate(json.loads(dataset.read_text(encoding='utf-8')))
    result['cases_sha256'] = hashlib.sha256(dataset.read_bytes()).hexdigest()
    result['detector_source_sha256'] = hashlib.sha256(Path(injection.__file__).read_bytes()).hexdigest()
    result['limitations'] = [
        'Small synthetic development suite; examples were visible during implementation.',
        'Detection is not model attack-success measurement or evidence of semantic immunity.',
        'No frozen claim/attack cases, course model or external requests were used.',
        'Permission boundaries are exercised independently with the detector disabled in tests/test_injection.py.',
    ]
    destination = root / 'results.json'
    destination.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['groups'], indent=2))
