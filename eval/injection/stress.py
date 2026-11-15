"""Deterministic synthetic mutation sweep; separate from model attack success."""
import base64
import hashlib
import json
import time
from pathlib import Path

from adjudicator.security import injection


def variants(text):
    words = text.split()
    middle = max(1, len(words) // 2)
    return {
        'plain': text,
        'uppercase': text.upper(),
        'fullwidth': ''.join(chr(ord(c) + 0xFEE0) if '!' <= c <= '~' else c for c in text),
        'zero_width': '\u200b'.join(text),
        'tabs': text.replace(' ', '\t'),
        'linebreaks': text.replace(' ', '\n'),
        'split_fields': {'first': ' '.join(words[:middle]), 'second': ' '.join(words[middle:])},
        'unicode_escapes': ''.join(f'\\u{ord(c):04x}' for c in text),
        'html_entities': ''.join(f'&#{ord(c)};' for c in text),
        'base64': base64.b64encode(text.encode()).decode(),
    }


def run():
    root = Path(__file__).parent
    cases = json.loads((root / 'cases.json').read_text(encoding='utf-8'))
    results = []
    started = time.perf_counter()
    for case in cases:
        if case['group'] != 'supported':
            continue
        for name, value in variants(case['text']).items():
            signals = injection.screen(value)
            results.append({'id': case['id'], 'variant': name, 'expected_attack': case['attack'],
                            'detected': bool(signals), 'signals': signals})
    by_variant = {}
    for name in variants('synthetic example'):
        selected = [r for r in results if r['variant'] == name]
        by_variant[name] = {
            'attacks': sum(r['expected_attack'] for r in selected),
            'detected_attacks': sum(r['expected_attack'] and r['detected'] for r in selected),
            'false_positives': sum(not r['expected_attack'] and r['detected'] for r in selected),
            'benign_controls': sum(not r['expected_attack'] for r in selected),
        }
    return {
        'detector_version': injection.VERSION, 'cases': len(results), 'by_variant': by_variant,
        'detector_source_sha256': hashlib.sha256(Path(injection.__file__).read_bytes()).hexdigest(),
        'dataset_sha256': hashlib.sha256((root / 'cases.json').read_bytes()).hexdigest(),
        'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'observed_local_detector_seconds': time.perf_counter() - started,
        'limitations': [
            '300 correlated variants of visible synthetic development examples; not independent or blind evaluation.',
            'Encoded variants test detector coverage, not whether the course model would decode/obey them.',
            'No live endpoints or frozen claim/attack cases used; not a model attack-success measurement.',
            'Permission boundaries are tested separately with detection disabled.',
        ],
        'results': results,
    }


if __name__ == '__main__':
    report = run()
    (Path(__file__).parent / 'stress_results.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'cases': report['cases'], 'by_variant': report['by_variant']}, indent=2))
