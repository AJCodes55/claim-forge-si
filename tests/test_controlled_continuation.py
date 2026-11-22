"""Continuation integration against synthetic development sources and mocked HTTP."""

import importlib
import json
import shutil

import pytest

from adjudicator.evaluation.results import validate_bundle
from test_controlled_evaluation import controlled, transport  # noqa: F401


def _rows(directory):
    rows = (json.loads(line) for line in (directory / 'task_results.jsonl').read_text().splitlines())
    return {row['task']['task_id']: row for row in rows}


@pytest.fixture
def stop_run(controlled, monkeypatch, tmp_path):
    monkeypatch.setattr(controlled.protocol, 'output_root', lambda *args: tmp_path)
    read_protocol = controlled._read_protocol

    def read_development_sources(bundle, **options):
        metadata, rows = read_protocol(bundle, **options)
        return metadata, {**rows, 'inputs': [row for row in rows['inputs']
            if row['source_case_id'] in ('DEV-001', 'DEV-003')]}

    monkeypatch.setattr(controlled, '_read_protocol', read_development_sources)

    def run(*, unknown_at, call_ceiling, output_ceiling):
        bundle = controlled.protocol.prepare()
        parent, digest = controlled.freeze(bundle, max_model_calls=call_ceiling,
                                           max_reserved_output_tokens=output_ceiling)
        known, known_clients = transport(controlled, monkeypatch)
        known_client = controlled._course_client
        unknown, unknown_clients = transport(controlled, monkeypatch, unknown=True)
        unknown_client = controlled._course_client
        monkeypatch.setattr(controlled, '_course_client',
            lambda settings: (known_client if len(known) < unknown_at - 1 else unknown_client)(settings))
        try:
            summary = controlled.execute(parent, approved_plan_sha256=digest)
            assert summary['status_counts'] == {'SAVED_RESULT': unknown_at, 'BLOCKED': 6 - unknown_at}
            assert summary['network_reservations'] == unknown_at
            assert summary['reserved_output_tokens'] == 8_000 * unknown_at
            assert summary['unknown_network_calls'] == 1
            assert len(known) == unknown_at - 1 and len(unknown) == 1
            return parent, digest
        finally:
            for client in known_clients + unknown_clients:
                client.close()

    return run


@pytest.fixture
def stopped_run(stop_run):
    return stop_run(unknown_at=3, call_ceiling=4, output_ceiling=24_064)


@pytest.fixture
def continuation(controlled, monkeypatch):
    module = importlib.import_module('continuation')
    monkeypatch.setattr(module, 'controlled', controlled)
    if hasattr(module, '_control_hashes'):
        monkeypatch.setattr(module, '_control_hashes', lambda *args, **kwargs: {'continuation.py': 'a' * 64})
    return module


def test_continuation_preserves_saved_results_and_spends_only_remaining_allowance(
        controlled, stopped_run, continuation, monkeypatch):
    parent, parent_digest = stopped_run
    recorded = _rows(parent)
    frozen_paths = ('plan.json', 'manifest.json', 'task_results.jsonl', 'session_summary.json', 'session.sqlite3')
    parent_bytes = {path: (parent / path).read_bytes() for path in frozen_paths}
    directory, digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)

    with monkeypatch.context() as wrong_approval:
        wrong_approval.setattr(controlled, 'Settings', lambda: pytest.fail('unapproved settings read'))
        with pytest.raises(ValueError):
            continuation.execute_continuation(directory, approved_plan_sha256='0' * 64)

    calls, clients = transport(controlled, monkeypatch)
    try:
        summary = continuation.execute_continuation(directory, approved_plan_sha256=digest)
        assert summary['planned'] == summary['terminal'] == 6
        assert summary['status_counts'] == {'SAVED_RESULT': 4, 'BLOCKED': 2}
        assert summary['network_reservations'] == 4
        assert summary['reserved_output_tokens'] == 24_064
        assert summary['unknown_network_calls'] == 1
        assert [call['max_completion_tokens'] for call in calls] == [64]
        assert validate_bundle(directory, require_complete=True)['terminal'] == 6
        after = _rows(directory)
        first_unstarted = next(row for row in recorded.values() if row['status'] == 'BLOCKED')
        assert after[first_unstarted['task']['task_id']]['status'] == 'SAVED_RESULT'
        for task_id, row in recorded.items():
            if row['status'] == 'SAVED_RESULT':
                assert after[task_id] == {**row, 'run_set_id': after[task_id]['run_set_id']}
                for key in ('result_artifact', 'evidence_artifact', 'trace_artifact'):
                    ref = row[key]
                    assert ref
                    assert (directory / ref['path']).read_bytes() == (parent / ref['path']).read_bytes()
        assert {p: (parent / p).read_bytes() for p in frozen_paths} == parent_bytes

        with pytest.raises(ValueError):
            continuation.execute_continuation(directory, approved_plan_sha256=digest)
        assert len(calls) == 1
    finally:
        for client in clients:
            client.close()


def test_continuation_rejects_parent_export_drift_before_settings(
        controlled, stopped_run, continuation, monkeypatch):
    parent, parent_digest = stopped_run
    directory, digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    records = parent / 'task_results.jsonl'
    records.write_bytes(records.read_bytes() + b'\n')
    monkeypatch.setattr(controlled, 'Settings', lambda: pytest.fail('changed lineage read settings'))
    with pytest.raises(ValueError):
        continuation.execute_continuation(directory, approved_plan_sha256=digest)


def test_wrong_parent_hash_rejects_before_preparing_a_continuation(
        controlled, stopped_run, continuation, monkeypatch, tmp_path):
    parent, _ = stopped_run
    prepared = set(tmp_path.iterdir())
    monkeypatch.setattr(controlled, 'Settings', lambda: pytest.fail('unapproved settings read'))
    with pytest.raises(ValueError):
        continuation.freeze_continuation(parent, parent_approved_plan_sha256='0' * 64)
    assert set(tmp_path.iterdir()) == prepared


def test_only_one_sibling_continuation_can_dispatch(controlled, stopped_run, continuation, monkeypatch):
    parent, parent_digest = stopped_run
    first, first_digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    sibling, sibling_digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    assert first != sibling and first_digest != sibling_digest
    calls, clients = transport(controlled, monkeypatch)
    try:
        continuation.execute_continuation(first, approved_plan_sha256=first_digest)
        assert len(calls) == 1
        with pytest.raises(ValueError, match='parent is already claimed'):
            continuation.execute_continuation(sibling, approved_plan_sha256=sibling_digest)
        assert len(calls) == 1
        assert not (sibling / 'task_results.jsonl').exists()
    finally:
        for client in clients:
            client.close()


def test_continuation_reuses_exact_packet_for_partly_completed_source(
        controlled, stop_run, continuation, monkeypatch):
    parent, parent_digest = stop_run(unknown_at=1, call_ceiling=6, output_ceiling=48_000)
    initial, = (row for row in _rows(parent).values() if row['status'] == 'SAVED_RESULT')
    assert initial['task']['source_case_id'] == 'DEV-001'
    directory, digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    prepare = controlled.prepare_investigation

    def prepare_only_unstarted_source(conn, *, case_id, **kwargs):
        assert case_id == 'DEV-003', 'continuation rebuilt an already sealed source'
        return prepare(conn, case_id=case_id, **kwargs)

    monkeypatch.setattr(controlled, 'prepare_investigation', prepare_only_unstarted_source)
    calls, clients = transport(controlled, monkeypatch)
    try:
        summary = continuation.execute_continuation(directory, approved_plan_sha256=digest)
        assert summary['status_counts'] == {'SAVED_RESULT': 6}
        assert len(calls) == 5
        same_source = [row for row in _rows(directory).values() if row['task']['source_case_id'] == 'DEV-001']
        assert len(same_source) == 3
        assert {row['packet_hash'] for row in same_source} == {initial['packet_hash']}
        assert validate_bundle(directory, require_complete=True)['terminal'] == 6
    finally:
        for client in clients:
            client.close()


def test_chained_continuation_carries_usage_and_retains_both_earlier_segments(
        controlled, stop_run, continuation, monkeypatch):
    parent, parent_digest = stop_run(unknown_at=3, call_ceiling=6, output_ceiling=48_000)
    first, first_digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    unknown_calls, unknown_clients = transport(controlled, monkeypatch, unknown=True)
    try:
        first_summary = continuation.execute_continuation(first, approved_plan_sha256=first_digest)
        assert first_summary['status_counts'] == {'SAVED_RESULT': 4, 'BLOCKED': 2}
        assert first_summary['unknown_network_calls'] == 2
        assert len(unknown_calls) == 1
    finally:
        for client in unknown_clients:
            client.close()
    retained = {task_id: row for task_id, row in _rows(first).items() if row['status'] == 'SAVED_RESULT'}
    second, second_digest = continuation.freeze_continuation(first, parent_approved_plan_sha256=first_digest)
    calls, clients = transport(controlled, monkeypatch)
    try:
        summary = continuation.execute_continuation(second, approved_plan_sha256=second_digest)
        assert summary['status_counts'] == {'SAVED_RESULT': 6}
        assert summary['network_reservations'] == 6
        assert summary['reserved_output_tokens'] == 48_000
        assert summary['unknown_network_calls'] == 2
        assert len(calls) == 2
        final = _rows(second)
        assert all(final[task_id] == {**row, 'run_set_id': final[task_id]['run_set_id']}
                   for task_id, row in retained.items())
        assert validate_bundle(second, require_complete=True)['terminal'] == 6
    finally:
        for client in clients:
            client.close()


def test_nested_parent_copy_cannot_create_a_continuation(stopped_run, continuation, tmp_path):
    parent, digest = stopped_run
    copied = tmp_path / 'nested' / parent.name
    shutil.copytree(parent, copied)
    assert (copied / 'plan.json').read_bytes() == (parent / 'plan.json').read_bytes()
    with pytest.raises(ValueError, match='direct child of the evaluation root'):
        continuation.freeze_continuation(copied, parent_approved_plan_sha256=digest)


def test_reexport_rejects_missing_inherited_artifact_without_recopied_bytes(
        controlled, stopped_run, continuation, monkeypatch):
    parent, parent_digest = stopped_run
    directory, digest = continuation.freeze_continuation(parent, parent_approved_plan_sha256=parent_digest)
    calls, clients = transport(controlled, monkeypatch)
    try:
        summary = continuation.execute_continuation(directory, approved_plan_sha256=digest)
        assert continuation.export_continuation(directory, approved_plan_sha256=digest) == summary
        saved = next(row for row in _rows(parent).values() if row['status'] == 'SAVED_RESULT')
        relative_path = saved['result_artifact']['path']
        child_artifact = directory / relative_path
        parent_bytes = (parent / relative_path).read_bytes()
        assert child_artifact.read_bytes() == parent_bytes
        child_artifact.unlink()
        with pytest.raises(ValueError, match='missing or unsafe bundle artifact'):
            continuation.export_continuation(directory, approved_plan_sha256=digest)
        assert not child_artifact.exists()
        assert (parent / relative_path).read_bytes() == parent_bytes
        assert len(calls) == 1
    finally:
        for client in clients:
            client.close()
