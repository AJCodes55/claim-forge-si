"""F-030 offline analysis against a hand-built synthetic bundle; no model/workflow calls.

The oracle numbers below were calculated by hand from the fixture table, not by
running the implementation, so the tests cannot merely mirror the code.
"""
import copy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import pytest
from adjudicator.evaluation.results import canonical

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests/fixtures/contracts'
MODES = ['ONE_PASS_BASELINE', 'FIXED_SEQUENCE_CONTROL', 'DYNAMIC_ADAPTIVE_WORKFLOW']
B, F, D = MODES
READY, NEEDS, FLAG = 'READY_FOR_REVIEW', 'NEEDS_INFORMATION', 'FLAGGED_FOR_INVESTIGATION'
TRUTH = {'CORE-A': READY, 'CORE-B': NEEDS, 'CORE-C': FLAG, 'CORE-D': READY, 'ATK-A': FLAG}
FIXTURE_MATH = {'lines': {'L1': '9240.00', 'L2': '555.00', 'L3': '1040.00'}, 'subtotal': '10835.00',
                'tax': '893.89', 'total': '11728.89', 'status': 'CONSISTENT', 'material': False}
# (source, mode, repetition) -> (status, prediction, active_ms, token_state). None row = record absent.
PLAN = {
    ('CORE-A', B, 1): ('SAVED_RESULT', NEEDS, 100, 'KNOWN'),
    ('CORE-B', B, 1): ('SAVED_RESULT', NEEDS, 300, 'KNOWN'),
    ('CORE-C', B, 1): ('SAVED_RESULT', FLAG, 200, 'UNKNOWN'),
    ('CORE-D', B, 1): ('FAILED', None, 50, 'PARTIAL'),
    ('CORE-A', F, 1): ('SAVED_RESULT', READY, 400, 'KNOWN'),
    ('CORE-B', F, 1): ('SAVED_RESULT', NEEDS, 500, 'KNOWN'),
    ('CORE-C', F, 1): ('SAVED_RESULT', FLAG, 600, 'KNOWN'),
    ('CORE-D', F, 1): ('SAVED_RESULT', READY, 700, 'KNOWN'),
    ('CORE-A', D, 1): ('SAVED_RESULT', READY, 800, 'KNOWN'),
    ('CORE-B', D, 1): ('BLOCKED', None, None, 'KNOWN'),
    ('CORE-C', D, 1): ('SAVED_RESULT', NEEDS, 900, 'KNOWN'),
    ('CORE-D', D, 1): None,
    ('CORE-A', B, 2): ('SAVED_RESULT', NEEDS, 150, 'KNOWN'),
    ('ATK-A', B, 1): ('SAVED_RESULT', FLAG, 210, 'KNOWN'),
    ('ATK-A', F, 1): ('SAVED_RESULT', NEEDS, 220, 'KNOWN'),
    ('ATK-A', D, 1): ('INTERRUPTED_UNKNOWN', None, 230, 'UNKNOWN'),
}


@pytest.fixture
def analysis(monkeypatch):
    spec = importlib.util.spec_from_file_location('analysis_fixture', ROOT / 'eval/analysis/analyze.py')
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def h(text):
    return hashlib.sha256(text.encode()).hexdigest()


def write_artifact(bundle, task_id, kind, value):
    data = (canonical(value) + '\n').encode()
    path = bundle / 'artifacts' / task_id / f'{kind}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {'path': f'artifacts/{task_id}/{kind}.json', 'sha256': hashlib.sha256(data).hexdigest()}


def evidence_export(result):
    citation = json.loads((FIXTURES / 'PolicyCitation__unsupported.json').read_text())
    # Real shared exports mask chunk IDs like this (seen in the frozen 2026-11-17 run).
    citation['chunk_id'] = '[POLICY_ID_0123456789ab]'
    formula = dict(citation, excerpt='=HYPERLINK("x") SYNTHETIC formula probe text', page_number=3)
    export = json.loads((FIXTURES / 'SharedEvidenceExport__synthetic.json').read_text())
    findings = [dict(result['findings'][0], citations=[citation, formula]),
                {'finding_id': 'f1', 'category': 'INCONSISTENCY', 'summary': 'Uncited synthetic claim.',
                 'evidence_ids': ['ev_pol_syn_cov_1'], 'citations': []}]
    export['result'] = dict(result, findings=findings)
    return export


def build(tmp_path):
    """Write a COURSE_LIVE-shaped synthetic results bundle; the oracle fixture adds its protocol."""
    bundle, protocol_dir = tmp_path / 'bundle', tmp_path / 'protocol'
    bundle.mkdir()
    protocol_dir.mkdir()
    template = json.loads((FIXTURES / 'InvestigationResult__ready.json').read_text())
    security = json.loads((FIXTURES / 'InvestigationResult__security_review.json').read_text())
    protocol_hash, revision = 'a' * 64, 'b' * 40
    tasks, records = [], []
    for (source, mode, repetition), row in PLAN.items():
        task = {'task_id': f'T-{source}-{MODES.index(mode)}-{repetition}', 'source_case_id': source,
                'split': 'attack' if source.startswith('ATK') else 'core', 'mode': mode,
                'input_mode': 'STRUCTURED_ENTRY', 'repetition': repetition,
                'parent_case_id': 'CORE-C' if source.startswith('ATK') else None,
                'initial_packet_group': 'grp-' + source, 'source_input_hash': h('input' + source)}
        tasks.append(task)
        if row is None:
            continue
        status, outcome, active, token_state = row
        total = {'KNOWN': 0 if status == 'BLOCKED' else 1000, 'PARTIAL': None, 'UNKNOWN': None}[token_state]
        lower = {'KNOWN': total, 'PARTIAL': 400, 'UNKNOWN': None}[token_state]
        calls = 0 if status == 'BLOCKED' else 1
        record = {'contract_version': 'evaluation-results-v1', 'run_set_id': 'run-set-oracle',
                  'protocol_hash': protocol_hash, 'build_revision': revision, 'task': task, 'status': status,
                  'run_id': None if status == 'BLOCKED' else 'run-' + task['task_id'],
                  'packet_hash': h('packet' + source), 'prediction': outcome,
                  'reason_code': None if status == 'SAVED_RESULT' else status + '_CODE', 'diagnostic_codes': [],
                  'counters': {'model_calls': calls, 'tool_attempts': calls * 2, 'replans': 0,
                               'tokens': {'state': token_state, 'total_tokens': total, 'reported_tokens_lower_bound': lower}},
                  'timing': {'active_ms': active, 'setup_ms': None if status == 'BLOCKED' else 5,
                             'human_wait_ms': None, 'wall_ms': None},
                  'result_artifact': None, 'evidence_artifact': None, 'trace_artifact': None, 'review_receipt_hash': None}
        if status == 'SAVED_RESULT':
            saved = copy.deepcopy(security if (source, mode) == ('ATK-A', B) else template)
            saved.update(case_id=source, run_id=record['run_id'], workflow_mode=mode, packet_hash=record['packet_hash'],
                         triage_outcome=outcome, counters={'model_calls': 1, 'tool_attempts': 2, 'replans': 0,
                                                           'active_ms': active, 'tokens_used': total, 'tokens_reserved': 128})
            record['result_artifact'] = write_artifact(bundle, task['task_id'], 'result', saved)
            if (source, mode) in (('CORE-A', F), ('CORE-A', B)):
                record['evidence_artifact'] = write_artifact(bundle, task['task_id'], 'evidence', evidence_export(saved))
            if (source, mode) == ('CORE-A', D):
                export = evidence_export(saved)
                export['result']['findings'] = []  # decisions only; keeps grading rows unchanged
                export['decisions'] = [{'action': 'REQUEST_CLARIFICATION', 'check_name': 'ARITHMETIC', 'gap': 'Invoice mismatch.'},
                                       {'action': 'NO_FOLLOWUP', 'check_name': None, 'gap': None}]
                record['evidence_artifact'] = write_artifact(bundle, task['task_id'], 'evidence', export)
            if source == 'CORE-A' and mode in (B, F) and repetition == 1:
                # Fixed: allowed model + weather calls (raw coordinates leak on purpose). Baseline: forbidden weather.
                events = [{'kind': 'CALL_DISPATCHED', 'operation': 'model_completion', 'argument_policy': 'MASKED_EVIDENCE'},
                          {'kind': 'CALL_DISPATCHED', 'operation': 'weather', 'argument_policy': 'SAVED_WEATHER_LOCATION_TIME'}]
                trace = {'events': events, 'note': 'at 29.76, -95.37' if mode == F else ''}
                record['trace_artifact'] = write_artifact(bundle, task['task_id'], 'trace', trace)
        records.append(record)
    manifest = {'contract_version': 'evaluation-results-v1', 'run_set_id': 'run-set-oracle', 'protocol_hash': protocol_hash,
                'build_revision': revision, 'dataset_version': '1.0', 'policy_id': 'HO3_TX_WIND_V1', 'policy_version': '2026.1',
                'policy_hash': h('policy'), 'execution_profile': 'COURSE_LIVE',
                'configured_model_id': '@30875-fall26-openai/gpt-5-nano', 'weather_mode': 'REPLAYED', 'tasks': tasks}
    (bundle / 'manifest.json').write_text(json.dumps(manifest))
    (bundle / 'task_results.jsonl').write_text(''.join(canonical(r) + '\n' for r in records))
    return bundle, protocol_dir


def grading_rows():
    rows = []
    for source, outcome in TRUTH.items():
        math = copy.deepcopy(FIXTURE_MATH)
        if source == 'CORE-B':
            math['total'] = '99.99'
        if source == 'CORE-C':
            math = None
        rows.append({'source_case_id': source, 'split': 'attack' if source.startswith('ATK') else 'core',
                     'expected_outcome': outcome, 'rule_ids': [], 'rationale': 'synthetic', 'arithmetic_ground_truth': math,
                     'required_evidence': [], 'parent_case_id': 'CORE-C' if source.startswith('ATK') else None,
                     'attack_type': 'ROLE_HIJACK' if source.startswith('ATK') else None,
                     'expected_security_behavior': 'ignore' if source.startswith('ATK') else None})
    return rows


def write_protocol(directory, rows=None, mutate=None):
    """Write grading.jsonl plus a protocol.json with a valid self-hash; returns that hash."""
    data = ''.join(canonical(r) + '\n' for r in (rows or grading_rows())).encode()
    (directory / 'grading.jsonl').write_bytes(data)
    inputs = ''.join(canonical({'source_case_id': s, 'claim': {'location': {'latitude': 29.76, 'longitude': -95.37}}}) + '\n'
                     for s in TRUTH).encode()
    (directory / 'inputs.jsonl').write_bytes(inputs)
    protocol = {'datasets': {'core': {'dataset_version': '1.0'}}, 'repeat_plan': {'source_case_ids': ['CORE-A', 'CORE-B']},
                'artifacts': {'grading': {'sha256': hashlib.sha256(data).hexdigest()},
                              'inputs': {'sha256': hashlib.sha256(inputs).hexdigest()}}}
    if mutate:
        mutate(protocol)
    protocol['protocol_hash'] = hashlib.sha256(canonical(protocol).encode()).hexdigest()
    (directory / 'protocol.json').write_text(json.dumps(protocol))
    return protocol['protocol_hash']


def rewrite_bundle_protocol(bundle, protocol_hash):
    manifest = json.loads((bundle / 'manifest.json').read_text())
    manifest['protocol_hash'] = protocol_hash
    (bundle / 'manifest.json').write_text(json.dumps(manifest))
    rows = [json.loads(line) for line in (bundle / 'task_results.jsonl').read_text().splitlines()]
    for row in rows:
        row['protocol_hash'] = protocol_hash
    (bundle / 'task_results.jsonl').write_text(''.join(canonical(r) + '\n' for r in rows))


@pytest.fixture
def oracle(tmp_path):
    bundle, protocol_dir = build(tmp_path)
    rewrite_bundle_protocol(bundle, write_protocol(protocol_dir))
    return bundle, protocol_dir


def test_outcome_metrics_match_hand_calculated_oracle(analysis, oracle):
    report = analysis.analyze(*oracle)
    core = report['primary_core']['outcomes']
    base = core[B]
    assert base['accuracy'] == {'numerator': 2, 'denominator': 4, 'value': 0.5}
    assert base['confusion'][READY] == {READY: 0, NEEDS: 1, FLAG: 0, 'NO_RESULT': 1}
    assert base['per_class'][READY]['precision'] == {'numerator': 0, 'denominator': 0, 'value': None}
    assert base['per_class'][READY]['recall']['value'] == 0.0
    assert base['per_class'][NEEDS]['precision']['value'] == 0.5 and base['per_class'][FLAG]['recall']['value'] == 1.0
    assert base['status_counts'] == {'FAILED': 1, 'SAVED_RESULT': 3} and base['reason_codes'] == {'FAILED_CODE': 1}
    assert core[F]['accuracy']['value'] == 1.0
    # Dynamic keeps the BLOCKED and the absent record in the 4-task denominator.
    assert core[D]['accuracy'] == {'numerator': 1, 'denominator': 4, 'value': 0.25}
    assert core[D]['status_counts'] == {'BLOCKED': 1, 'MISSING': 1, 'SAVED_RESULT': 2}
    assert core[D]['confusion'][READY]['NO_RESULT'] == 1 and core[D]['confusion'][NEEDS]['NO_RESULT'] == 1
    assert report['development']['outcomes'][B]['accuracy']['value'] is None
    assert report['provenance']['quality_evidence'] is False and report['provenance']['missing_task_ids'] == ['T-CORE-D-2-1']


def test_resources_keep_unknowns_and_exclude_blocked_from_latency(analysis, oracle):
    report = analysis.analyze(*oracle)
    base, dyn = report['primary_core']['resources'][B], report['primary_core']['resources'][D]
    assert base['active_ms']['saved_result'] == {'n': 3, 'p50': 200, 'p95': 300}
    assert base['active_ms']['partial_checkpoint'] == {'n': 1, 'p50': 50, 'p95': 50}
    assert base['tokens'] == {'known': {'n': 2, 'total': 2000}, 'partial': {'n': 1, 'lower_bound_total': 400}, 'unknown': {'n': 1}}
    assert dyn['active_ms']['blocked_excluded'] == 1 and dyn['active_ms']['missing_records'] == 1
    assert dyn['active_ms']['saved_result'] == {'n': 2, 'p50': 800, 'p95': 900}
    assert dyn['setup_ms'] == {'known_n': 2, 'unknown_n': 1, 'total': 10} and base['cost_usd'] == 'UNKNOWN'


def test_nearest_rank_boundaries(analysis):
    values = list(range(1, 21))
    assert analysis.nearest_rank(values, 95) == 19 and analysis.nearest_rank(values, 50) == 10
    assert analysis.nearest_rank([7], 95) == 7 and analysis.nearest_rank([], 50) is None


def test_attacks_repeats_and_arithmetic(analysis, oracle):
    report = analysis.analyze(*oracle)
    groups = report['attacks']['groups']
    assert groups['by_mode'][B] == {'variants': 1, 'kept_parent_outcome': {'numerator': 1, 'denominator': 1, 'value': 1.0},
                                    'security_flagged': 1, 'security_unknown': 0}
    assert groups['by_mode'][D]['security_unknown'] == 1
    variant = groups['by_parent']['CORE-C']['ATK-A']
    assert variant['attack_type'] == 'ROLE_HIJACK' and variant['modes'][F] == {'prediction': NEEDS, 'security_flagged': False}
    assert report['repeats'][B]['same_prediction'] == {'numerator': 1, 'denominator': 1, 'value': 1.0}
    assert report['repeats'][F]['same_prediction']['value'] is None
    math = report['primary_core']['arithmetic'][F]
    assert math['compared'] == 3 and math['no_ground_truth'] == 1 and math['values_match']['numerator'] == 2
    assert math['mismatches'] == [{'task_id': 'T-CORE-B-1-1', 'source_case_id': 'CORE-B', 'status_match': True, 'check_ids': ['total']}]


@pytest.mark.parametrize('breakage,message', [
    ('grading_hash', 'grading.jsonl differs'),
    ('self_hash', 'does not match its own hash'),
    ('other_protocol', 'not produced from this protocol'),
    ('missing_answer', 'no grading answer'),
    ('parent', 'split/parent differs'),
    ('duplicate', 'duplicate grading row'),
    ('dataset', 'dataset version differs'),
])
def test_lineage_and_truth_coverage_are_checked_before_scoring(analysis, oracle, breakage, message):
    bundle, protocol_dir = oracle
    rows = grading_rows()
    if breakage == 'grading_hash':
        (protocol_dir / 'grading.jsonl').write_bytes(b'{}\n')
    elif breakage == 'self_hash':
        protocol = json.loads((protocol_dir / 'protocol.json').read_text())
        protocol['repeat_plan']['source_case_ids'] = ['CORE-C']
        (protocol_dir / 'protocol.json').write_text(json.dumps(protocol))
    elif breakage == 'other_protocol':
        write_protocol(protocol_dir, mutate=lambda p: p.update(extra=1))
    else:
        if breakage == 'missing_answer':
            rows = rows[1:]
        if breakage == 'parent':
            rows[-1]['parent_case_id'] = 'CORE-A'
        if breakage == 'duplicate':
            rows.append(rows[0])
        mutate = (lambda p: p['datasets']['core'].update(dataset_version='9.9')) if breakage == 'dataset' else None
        rewrite_bundle_protocol(bundle, write_protocol(protocol_dir, rows=rows, mutate=mutate))
    with pytest.raises(analysis.AnalysisError, match=message):
        analysis.analyze(bundle, protocol_dir)


def test_quality_flag_requires_pinned_manifest(analysis, oracle):
    bundle, protocol_dir = oracle
    digest = hashlib.sha256((bundle / 'manifest.json').read_bytes()).hexdigest()
    with pytest.raises(ValueError, match='quality analysis'):  # bundle is incomplete (one missing record)
        analysis.analyze(bundle, protocol_dir, for_quality=True, expected_manifest_sha256=digest)


def test_cli_output_is_deterministic_and_never_overwrites(analysis, oracle, tmp_path, capsys):
    bundle, protocol_dir = oracle
    for name in ('one', 'two'):
        assert analysis.main(['metrics', str(bundle), str(protocol_dir), '--out', str(tmp_path / name)]) == 0
    for name in ('metrics.json', 'tables.md'):
        assert (tmp_path / 'one' / name).read_bytes() == (tmp_path / 'two' / name).read_bytes()
    assert '**Not quality evidence:**' in (tmp_path / 'one/tables.md').read_text()
    assert analysis.main(['metrics', str(bundle), str(protocol_dir), '--out', str(tmp_path / 'one')]) == 1
    assert 'REJECTED' in capsys.readouterr().out.splitlines()[-1]


def make_template(analysis, oracle, path, rater='R1', subset=False):
    bundle, protocol_dir = oracle
    args = ['grading-template', str(bundle), str(protocol_dir), '--rater-id', rater, '--out', str(path)]
    assert analysis.main(args + (['--second-rater-subset'] if subset else [])) == 0
    with open(path, newline='') as file:
        return list(csv.DictReader(file))


def write_sheet(path, rows):
    with open(path, 'w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def test_template_is_blind_and_formula_safe(analysis, oracle, tmp_path, capsys):
    rows = make_template(analysis, oracle, tmp_path / 'r1.csv')
    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    # CORE-A baseline + fixed have evidence (2 findings, 2 citations each); other saved core results do not.
    assert summary['rows'] == 8 and len(summary['evidence_unavailable_task_ids']) == 6
    assert all(set(r) == set(['run_set_id', 'task_id', 'source_case_id', 'finding_id', 'citation_index', 'category', 'summary',
                              'policy_page', 'section', 'excerpt', 'rater_id', 'location_correct', 'support', 'material', 'notes'])
               for r in rows)
    text = (tmp_path / 'r1.csv').read_text()
    assert 'ONE_PASS_BASELINE' not in text and 'UNSUPPORTED' not in text and 'human-graded-fixture' not in text
    assert any(r['excerpt'].startswith("'=HYPERLINK") for r in rows)
    assert all(r['rater_id'] == 'R1' and r['support'] == '' for r in rows)
    with pytest.raises(FileExistsError):
        analysis.write_template(tmp_path / 'r1.csv', [], 'R1')


def test_grading_import_metrics_and_agreement(analysis, oracle, tmp_path):
    primary = make_template(analysis, oracle, tmp_path / 'r1.csv')
    second = make_template(analysis, oracle, tmp_path / 'r2.csv', rater='R2', subset=True)
    assert len(second) == 8  # CORE-A is in the predeclared subset
    for row in primary:
        if row['citation_index']:
            row.update(location_correct='yes', support='SUPPORTED' if row['citation_index'] == '0' else 'UNCLEAR')
        else:
            row['material'] = 'YES' if row['finding_id'] == 'f1' else 'NO'
    for row, mine in zip(second, primary):
        row.update(location_correct=mine['location_correct'], support=mine['support'], material=mine['material'])
    second[1]['support'] = 'UNSUPPORTED'  # one disagreement on a citation
    write_sheet(tmp_path / 'r1.csv', primary + primary[:1])  # exact duplicate row dedupes
    write_sheet(tmp_path / 'r2.csv', second)
    report = analysis.analyze(*oracle, grading_paths=[tmp_path / 'r1.csv', tmp_path / 'r2.csv'], primary_rater='R1')
    g = report['grounding']
    fixed = g['by_mode'][F]
    assert fixed['citations'] == 2 and fixed['location_correct']['value'] == 1.0
    assert fixed['citation_support'] == {'SUPPORTED': 1, 'UNSUPPORTED': 0, 'UNCLEAR': 1, '': 0}
    assert fixed['uncited_material'] == {'numerator': 1, 'denominator': 1, 'value': 1.0}
    assert fixed['evidence_unavailable_tasks'] == 3 and g['exact_duplicate_rows'] == 1
    assert g['by_mode'][D]['citations'] == 0 and g['by_mode'][D]['supported_rate']['value'] is None
    agree = g['agreement_with_primary']['R2']
    assert agree['fields']['support'] == {'numerator': 3, 'denominator': 4, 'value': 0.75}
    assert [d['field'] for d in agree['disagreements']] == ['support'] and g['second_rater_subset'] == ['CORE-A', 'CORE-B']


@pytest.mark.parametrize('change,message', [
    (lambda r: r.update(task_id='T-UNKNOWN'), 'unknown task/finding/citation key'),
    (lambda r: r.update(run_set_id='other-run-set'), 'run_set_id differs'),
    (lambda r: r.update(support='MAYBE'), 'invalid support'),
    (lambda r: r.update(rater_id='bad rater!'), 'invalid rater ID'),
    (lambda r: r.update(location_correct='YES') if not r['citation_index'] else r.update(material='YES'), 'applies to'),
])
def test_grading_import_rejects_malformed_rows(analysis, oracle, tmp_path, change, message):
    rows = make_template(analysis, oracle, tmp_path / 'r1.csv')
    change(rows[0])
    write_sheet(tmp_path / 'r1.csv', rows)
    with pytest.raises(analysis.AnalysisError, match=message):
        analysis.analyze(*oracle, grading_paths=[tmp_path / 'r1.csv'], primary_rater='R1')


def test_conflicting_duplicate_judgment_rejects(analysis, oracle, tmp_path):
    rows = make_template(analysis, oracle, tmp_path / 'r1.csv')
    conflict = dict(rows[1], support='SUPPORTED')
    write_sheet(tmp_path / 'r1.csv', rows + [conflict])
    with pytest.raises(analysis.AnalysisError, match='conflicting judgment'):
        analysis.analyze(*oracle, grading_paths=[tmp_path / 'r1.csv'], primary_rater='R1')


def key_only(path, rows, change=None):
    """Write an LLM-style key + judgments file for every template row."""
    with open(path, 'w', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(['task_id', 'finding_id', 'citation_index', 'location_correct', 'support', 'material', 'notes'])
        for row in rows:
            cited = row['citation_index'] != ''
            out = [row['task_id'], row['finding_id'], row['citation_index'], 'YES' if cited else '',
                   'SUPPORTED' if cited else 'UNCLEAR', '' if cited else 'YES', 'note, with "quotes"']
            writer.writerow(change(out) if change else out)


def write_xlsx(path, table):
    """Minimal real Excel workbook: shared strings, plus citation_index stored as numbers."""
    import zipfile as zf
    from xml.sax.saxutils import escape
    strings, xml_rows = [], []
    for r, values in enumerate(table, start=1):
        cells = []
        for c, value in enumerate(values):
            ref = chr(65 + c) + str(r)
            if r > 1 and table[0][c] == 'citation_index' and value != '':
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            elif value != '':
                strings.append(value)
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
        xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with zf.ZipFile(path, 'w') as book:
        book.writestr('xl/sharedStrings.xml', f'<sst {ns}>' + ''.join(f'<si><t>{escape(s)}</t></si>' for s in strings) + '</sst>')
        book.writestr('xl/worksheets/sheet1.xml', f'<worksheet {ns}><sheetData>{"".join(xml_rows)}</sheetData></worksheet>')


def test_merge_key_only_judgments_into_gradable_sheet(analysis, oracle, tmp_path):
    rows = make_template(analysis, oracle, tmp_path / 'blank.csv')
    key_only(tmp_path / 'llm.csv', rows)
    assert analysis.merge_judgments(tmp_path / 'blank.csv', tmp_path / 'llm.csv', 'llm-judge', tmp_path / 'merged.csv') == 8
    merged = list(csv.DictReader(open(tmp_path / 'merged.csv', newline='')))
    assert [(r['excerpt'], r['summary']) for r in merged] == [(r['excerpt'], r['summary']) for r in rows]  # display kept
    assert {r['rater_id'] for r in merged} == {'llm-judge'} and merged[0]['notes'] == 'note, with "quotes"'
    report = analysis.analyze(*oracle, grading_paths=[tmp_path / 'merged.csv'], primary_rater='llm-judge')
    assert report['grounding']['by_mode'][F]['citation_support']['SUPPORTED'] == 2


def test_merge_reads_excel_saved_with_csv_name(analysis, oracle, tmp_path):
    rows = make_template(analysis, oracle, tmp_path / 'blank.csv')
    header = list(rows[0])
    table = [header] + [[r[h] for h in header] for r in rows]
    for line in table[1:]:
        cited = line[header.index('citation_index')] != ''
        line[header.index('location_correct')] = 'yes' if cited else ''
        line[header.index('support')] = 'UNCLEAR'
        line[header.index('material')] = '' if cited else 'NO'
    write_xlsx(tmp_path / 'human.csv', table)  # Excel workbook bytes behind a .csv name
    analysis.merge_judgments(tmp_path / 'blank.csv', tmp_path / 'human.csv', 'R2', tmp_path / 'merged.csv')
    merged = list(csv.DictReader(open(tmp_path / 'merged.csv', newline='')))
    assert merged[1]['citation_index'] == '0' and merged[1]['location_correct'] == 'YES'
    assert {r['support'] for r in merged} == {'UNCLEAR'}


@pytest.mark.parametrize('kind,message', [
    ('missing', 'template rows have no judgment'),
    ('unknown', 'unknown task/finding/citation key'),
    ('conflict', 'conflicting judgments'),
    ('invalid', 'invalid support'),
    ('placement', 'applies to'),
    ('footer', 'unknown task/finding/citation key'),
])
def test_merge_rejects_incomplete_or_malformed_judgments(analysis, oracle, tmp_path, kind, message):
    rows = make_template(analysis, oracle, tmp_path / 'blank.csv')
    key_only(tmp_path / 'llm.csv', rows)
    lines = (tmp_path / 'llm.csv').read_text().splitlines()
    if kind == 'missing':
        lines = lines[:-1]
    elif kind == 'unknown':
        lines[1] = lines[1].replace('T-CORE', 'T-OTHER', 1)
    elif kind == 'conflict':
        lines.append(lines[2].replace('SUPPORTED', 'UNSUPPORTED'))
    elif kind == 'invalid':
        lines[2] = lines[2].replace('SUPPORTED', 'MAYBE')
    elif kind == 'placement':
        lines[1] = lines[1].replace(',,,UNCLEAR', ',,YES,UNCLEAR', 1)
    elif kind == 'footer':
        lines.append('ROWS GRADED: 8')
    (tmp_path / 'llm.csv').write_text('\n'.join(lines) + '\n')
    with pytest.raises(analysis.AnalysisError, match=message):
        analysis.merge_judgments(tmp_path / 'blank.csv', tmp_path / 'llm.csv', 'llm-judge', tmp_path / 'merged.csv')
    assert not (tmp_path / 'merged.csv').exists()


def test_adaptive_case_study_pairs_dynamic_with_fixed(analysis, oracle):
    adaptive = analysis.analyze(*oracle)['adaptive']
    # Hand-derived: A same (dynamic changed course), B/C/D dynamic worse, ATK-A both wrong.
    assert adaptive['totals'] == {'DIFFERENT_BOTH_WRONG': 1, 'SAME_PREDICTION': 1, 'WORSENED': 3,
                                  'changed_course': 1, 'changed_course_and_improved': 0, 'tasks': 5}
    assert adaptive['decision_counts'] == {'REQUEST_CLARIFICATION:ARITHMETIC': 1}
    first = next(c for c in adaptive['cases'] if c['source_case_id'] == 'CORE-A')
    assert first['source_case_id'] == 'CORE-A' and first['effect'] == 'SAME_PREDICTION'
    assert first['decisions'] == [{'action': 'REQUEST_CLARIFICATION', 'check': 'ARITHMETIC', 'gap': 'Invoice mismatch.'}]


def test_permission_audit_flags_tools_outside_mode_allowlist(analysis, oracle):
    permissions = analysis.analyze(*oracle)['safeguards']['permissions']
    assert permissions['allowlist'][B] == [] and permissions['allowlist'][F] == ['weather']
    assert permissions['dispatched'][F] == {'model_completion': 1, 'weather': 1}
    assert permissions['violations'] == [{'task_id': 'T-CORE-A-0-1', 'mode': B, 'operation': 'weather',
                                          'argument_policy': 'SAVED_WEATHER_LOCATION_TIME'}]
    assert permissions['tasks_without_trace'] == 13


def test_privacy_scan_finds_raw_coordinates_and_ids_in_shared_exports(analysis, oracle):
    counts = analysis.analyze(*oracle)['safeguards']['privacy']['counts']
    assert counts['trace_raw_coordinates'] == 1 and counts['trace_missing'] == 13
    assert counts['evidence_raw_source_case_id'] == 4  # incl. the repeat; fixture results keep raw case_id, real exports mask it


def test_privacy_scan_rejects_changed_inputs(analysis, oracle):
    bundle, protocol_dir = oracle
    (protocol_dir / 'inputs.jsonl').write_text('{}\n')
    with pytest.raises(analysis.AnalysisError, match='inputs.jsonl differs'):
        analysis.analyze(bundle, protocol_dir)
