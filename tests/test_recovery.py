"""Durability across real child-process exits, transaction faults and worker races."""
import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from adjudicator.ingestion.errors import Conflict, NotFound
from adjudicator.ingestion.intake import load_case
from adjudicator.storage.db import connect, transaction
from adjudicator.storage.execution import execution_context, list_calls, load_execution
from adjudicator.storage.ledger import list_evidence, load_result
from adjudicator.workflows.recovery import recover_case

ROOT = Path(__file__).parents[1]
RUN = 'run-crash'

# Exit while a real SQLite connection is live. This is stronger than raising an
# ordinary exception, whose cleanup path would mark the case FAILED gracefully.
CHILD = r'''
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / 'tests'))
from pydantic import TypeAdapter
from adjudicator.contracts.schemas import ClaimInput, PolicyChunk
from adjudicator.ingestion.intake import submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.storage.db import connect
from adjudicator.workflows import investigation, engine
from adjudicator.workflows.durable import DurableRunBudget
from test_engine import weather
site = sys.argv[2]
conn = connect(sys.argv[1])
claim = ClaimInput.model_validate_json(Path('tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text())
chunks = TypeAdapter(list[PolicyChunk]).validate_json(Path('tests/fixtures/policy_chunks_synthetic.json').read_text())
state = submit_claim(conn, Path(sys.argv[1]).parent/'uploads', claim)
def die(*a, **k): os._exit(73)
if site == 'init': investigation.initialize_checks = die
if site == 'before_model':
    original = DurableRunBudget.start_model
    def start(*a, **k): original(*a, **k); die()
    DurableRunBudget.start_model = start
if site == 'after_model':
    original = DurableRunBudget.finish_model
    def finish(*a, **k): original(*a, **k); die()
    DurableRunBudget.finish_model = finish
if site == 'inside_model_commit':
    import adjudicator.workflows.durable as durable
    original = durable.write_call
    def write(conn, call, **kw):
        original(conn, call, **kw)
        if call.kind == 'MODEL' and call.status == 'COMPLETED': die()
    durable.write_call = write
if site == 'inside_review_commit':
    original = investigation._save_state
    def save(conn, case, version):
        result = original(conn, case, version)
        if case.execution_state == 'AWAITING_REVIEW': die()
        return result
    investigation._save_state = save
if site in ('before_review', 'unknown_usage', 'exhausted'): investigation._review_gate = die
if site == 'after_review':
    original = investigation._review_gate
    def gate(*a, **k): original(*a, **k); die()
    investigation._review_gate = gate
if site == 'after_tool_commit':
    from contextlib import contextmanager
    original = DurableRunBudget.tool_completion
    @contextmanager
    def complete(*a, **k):
        with original(*a, **k) as receipt: yield receipt
        die()
    DurableRunBudget.tool_completion = complete
if site == 'inside_tool_commit':
    original = engine.record_tool_result
    def record(*a, **k): original(*a, **k); die()
    engine.record_tool_result = record
engine.fetch_wind = lambda *a, **k: weather()
class Client(FakeModelClient):
    def complete(self, *a, **k):
        if site == 'during_model': die()
        return super().complete(*a, **k)
client = Client([ModelReply(ok=True, model_id='fake', usage=None if site=='unknown_usage' else {'total_tokens':7},
    content='{"proposed_outcome":"READY_FOR_REVIEW","findings":[],"unresolved_issues":[]}')])
investigation.investigate_case(conn,case_id=claim.case_id,run_id='run-crash',expected_case_version=state.version,
    client_factory=lambda:client,chunks=chunks,max_tokens=1 if site=='exhausted' else 36000,
    workflow_mode='FIXED_SEQUENCE_CONTROL' if site in ('inside_tool_commit','after_tool_commit') else 'ONE_PASS_BASELINE')
raise SystemExit('fault site did not execute')
'''


def crash(tmp_path, site='during_model'):
    path = tmp_path / 'crash.sqlite3'
    child = subprocess.run([sys.executable, '-c', CHILD, str(path), site], cwd=ROOT,
                           capture_output=True, text=True, timeout=25)
    assert child.returncode == 73, child.stderr
    conn = connect(path)
    case_id = conn.execute('SELECT case_id FROM cases').fetchone()[0]
    return conn, path, case_id


def recover(conn, case_id, *, action='recover-001', clock=None, version=None):
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    return recover_case(conn, case_id=case_id, run_id=RUN,
        expected_case_version=version or load_case(conn, case_id).version, recovery_id=action,
        lease_clock=clock or (lambda: record.expires_at + 1))


@pytest.mark.parametrize('site', ['before_model', 'during_model', 'inside_model_commit', 'after_model', 'before_review', 'inside_review_commit'])
def test_real_crash_recovery_preserves_reservations_and_never_replays_calls(tmp_path, monkeypatch, site):
    conn, _, case_id = crash(tmp_path, site)
    before = load_execution(conn, case_id=case_id, run_id=RUN)
    evidence = list_evidence(conn, case_id=case_id, run_id=RUN)
    pending = [c for c in list_calls(conn, case_id=case_id, run_id=RUN) if c.status == 'PENDING']
    assert before.budget.counters.model_calls == 1
    def forbidden(*a, **k):
        pytest.fail('recovery must not dispatch a model or weather call')
    from adjudicator.llm.client import OpenAICompatibleClient
    from adjudicator.workflows import engine
    monkeypatch.setattr(OpenAICompatibleClient, 'complete', forbidden)
    monkeypatch.setattr(engine, 'fetch_wind', forbidden)
    result = recover(conn, case_id)
    after = load_execution(conn, case_id=case_id, run_id=RUN)
    assert after.status == 'REVIEW' and after.fence > before.fence
    assert after.budget.limits == before.budget.limits
    assert result.counters.model_calls == before.budget.counters.model_calls
    assert result.counters.tokens_reserved == before.budget.counters.tokens_reserved
    assert result.counters.tool_attempts == before.budget.counters.tool_attempts
    assert result.counters.active_ms >= before.budget.counters.active_ms
    assert after.budget.counters == result.counters == load_case(conn, case_id).counters
    assert result.triage_outcome == 'NEEDS_INFORMATION'
    assert list_evidence(conn, case_id=case_id, run_id=RUN) == evidence
    assert not [c for c in list_calls(conn, case_id=case_id, run_id=RUN) if c.status == 'PENDING']
    if pending:
        assert result.counters.tokens_used is None and after.budget.unknown_usage
        assert after.budget.pending_outputs == before.budget.pending_outputs
        assert any(c.status == 'INTERRUPTED_UNKNOWN' for c in list_calls(conn, case_id=case_id, run_id=RUN))
    else:
        assert result.counters.tokens_used == 7
        model_call = next(c for c in list_calls(conn, case_id=case_id, run_id=RUN) if c.kind == 'MODEL')
        assert model_call.response['content'] and model_call.response['total_tokens'] == 7
    conn.close()


def test_init_crash_rolls_back_case_run_checks_and_execution_together(tmp_path):
    conn, _, case_id = crash(tmp_path, 'init')
    assert load_case(conn, case_id).execution_state == 'VALIDATED'
    for table in ('evidence_runs', 'evidence_ledger', 'required_checks', 'run_execution', 'execution_calls'):
        assert conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0
    conn.close()


def test_crash_inside_tool_transaction_rolls_back_evidence_and_completion(tmp_path):
    conn, _, case_id = crash(tmp_path, 'inside_tool_commit')
    assert not [e for e in list_evidence(conn, case_id=case_id, run_id=RUN) if e.kind == 'WEATHER_CONTEXT']
    calls = list_calls(conn, case_id=case_id, run_id=RUN)
    assert sum(c.status == 'PENDING' and c.kind == 'TOOL' for c in calls) == 1
    before = load_execution(conn, case_id=case_id, run_id=RUN)
    result = recover(conn, case_id)
    assert result.counters.tool_attempts == 3 and result.counters.model_calls == 0
    assert result.counters.active_ms >= before.budget.counters.active_ms
    assert not load_execution(conn, case_id=case_id, run_id=RUN).budget.unknown_usage
    conn.close()


def test_completed_tool_evidence_survives_restart_with_exact_call_binding(tmp_path):
    from adjudicator.storage.checks import get_check
    conn, _, case_id = crash(tmp_path, 'after_tool_commit')
    before = list_evidence(conn, case_id=case_id, run_id=RUN)
    call = next(c for c in list_calls(conn, case_id=case_id, run_id=RUN) if c.operation == 'weather')
    assert call.status == 'COMPLETED' and len(call.evidence_ids) == 1
    entry = next(e for e in before if e.evidence_id == call.evidence_ids[0])
    assert entry.payload['attempt_id'] == call.tool_attempt_id
    assert get_check(conn, case_id=case_id, run_id=RUN, name='WEATHER').check.status == 'SATISFIED'
    result = recover(conn, case_id)
    assert result.weather['data'] == entry.payload['data']
    assert result.counters.model_calls == 0 and result.counters.tool_attempts == 3
    assert list_evidence(conn, case_id=case_id, run_id=RUN) == before
    assert load_execution(conn, case_id=case_id, run_id=RUN).budget.pending_outputs == []
    conn.close()


def test_crash_after_review_commit_preserves_exact_saved_result(tmp_path):
    conn, _, case_id = crash(tmp_path, 'after_review')
    state = load_case(conn, case_id)
    result = load_result(conn, case_id=case_id, run_id=RUN)
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    assert state.execution_state == 'AWAITING_REVIEW' and record.status == 'REVIEW'
    assert result.counters == state.counters == record.budget.counters
    assert record.validated_result == result
    with pytest.raises(Conflict):
        recover(conn, case_id)
    conn.close()


def test_live_lease_and_backwards_clock_cannot_be_stolen(tmp_path):
    conn, _, case_id = crash(tmp_path)
    before = load_execution(conn, case_id=case_id, run_id=RUN)
    for at in (before.heartbeat_at - 1, before.heartbeat_at + 0.001):
        with pytest.raises(Conflict):
            recover(conn, case_id, clock=lambda: at)
    assert load_execution(conn, case_id=case_id, run_id=RUN) == before
    conn.close()


def test_recovery_replay_returns_identical_response_and_conflicting_key_fails(tmp_path):
    conn, _, case_id = crash(tmp_path)
    version = load_case(conn, case_id).version
    first = recover(conn, case_id, version=version)
    second = recover(conn, case_id, version=version)
    assert first == second
    assert conn.execute("SELECT COUNT(*) FROM execution_events WHERE event_type='RECOVERED'").fetchone()[0] == 1
    with pytest.raises(Conflict):
        recover(conn, case_id, version=version + 1)
    conn.close()


@pytest.mark.parametrize('same_action', [False, True])
@pytest.mark.parametrize('repeat', range(5))
def test_competing_connections_recover_at_most_once(tmp_path, same_action, repeat):
    conn, path, case_id = crash(tmp_path)
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    version = load_case(conn, case_id).version
    conn.close()
    def worker(n):
        db = connect(path)
        try:
            return recover_case(db, case_id=case_id, run_id=RUN, expected_case_version=version,
                recovery_id='recover-same' if same_action else f'recover-{n}', lease_clock=lambda: record.expires_at + 1)
        except Conflict:
            return None
        finally:
            db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, [1, 2]))
    assert sum(r is not None for r in results) == (2 if same_action else 1)
    if same_action:
        assert results[0] == results[1]
    conn = connect(path)
    assert conn.execute("SELECT COUNT(*) FROM execution_events WHERE event_type='RECOVERED'").fetchone()[0] == 1
    conn.close()


def test_stale_worker_return_after_takeover_cannot_settle_or_overwrite_review(tmp_path):
    from test_injection import inputs, READY
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.storage.execution import current_session
    from adjudicator.workflows.investigation import investigate_case
    conn = connect(tmp_path / 'late.sqlite3'); claim, chunks = inputs()
    initial = submit_claim(conn, tmp_path / 'uploads', claim)
    captured = []
    class Late(FakeModelClient):
        def complete(self, *a, **k):
            captured.append(current_session())
            other = connect(tmp_path / 'late.sqlite3')
            recovered = recover(other, claim.case_id)
            captured.append(recovered)
            other.close()
            return super().complete(*a, **k)
    model = Late([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 50})])
    with pytest.raises(Conflict):
        investigate_case(conn, case_id=claim.case_id, run_id=RUN, expected_case_version=initial.version,
            client_factory=lambda: model, chunks=chunks)
    assert load_result(conn, case_id=claim.case_id, run_id=RUN) == captured[1]
    assert load_case(conn, claim.case_id).execution_state == 'AWAITING_REVIEW'
    with execution_context(captured[0]), pytest.raises(Conflict):
        from adjudicator.storage.ledger import append_evidence
        entry = list_evidence(conn, case_id=claim.case_id, run_id=RUN)[0]
        append_evidence(conn, entry.model_copy(update={'evidence_id': 'ev_stale'}))
    from adjudicator.contracts.schemas import Finding, RequiredCheck, WorkflowDecision, utcnow
    from adjudicator.storage.assessments import save_assessment
    from adjudicator.storage.checks import get_check, record_check
    from adjudicator.storage.decisions import append_decision
    from adjudicator.storage.ledger import load_packet, save_result
    from adjudicator.verification.policy import assess_policy_finding
    scope = {'case_id': claim.case_id, 'run_id': RUN}
    packet = load_packet(conn, **scope)
    audit = assess_policy_finding(Finding(finding_id='stale-finding', category='COVERAGE',
        summary='Unverified source assertion', evidence_ids=['ev_arith']), packet=packet,
        entries=list_evidence(conn, **scope), index=None, **scope)
    decision = WorkflowDecision(**scope, decision_id='stale-decision', action='NO_FOLLOWUP', check_name=None,
        gap='A stale worker must not append this.', selected_at=utcnow())
    revision = get_check(conn, name='ARITHMETIC', **scope).revision
    writers = [lambda: save_assessment(conn, audit), lambda: append_decision(conn, decision),
        lambda: save_result(conn, captured[1]),
        lambda: record_check(conn, RequiredCheck(name='ARITHMETIC', status='UNRESOLVED',
            evidence_ids=['ev_arith']), attempt_id='att-stale-check', expected_revision=revision, **scope)]
    for writer in writers:
        with execution_context(captured[0]), pytest.raises(Conflict):
            writer()
    assert load_result(conn, **scope) == captured[1]
    conn.close()


@pytest.mark.parametrize('corruption', ['version', 'scope', 'pending', 'limits', 'call_scope', 'negative_time', 'bad_lease',
    'case_version', 'invoice_version', 'counters', 'usage_known', 'call_evidence', 'column_fence', 'case_json'])
def test_corrupt_recovery_records_fail_closed_without_state_change(tmp_path, corruption):
    conn, _, case_id = crash(tmp_path)
    before = load_case(conn, case_id)
    saved_record = load_execution(conn, case_id=case_id, run_id=RUN)
    if corruption in ('call_scope', 'call_evidence'):
        call_id, encoded = conn.execute('SELECT call_id,call_json FROM execution_calls LIMIT 1').fetchone()
        value = json.loads(encoded)
        if corruption == 'call_scope': value['run_id'] = 'run-other'
        else: value['evidence_ids'] = ['ev_not_in_this_run']
        conn.execute('UPDATE execution_calls SET call_json=? WHERE call_id=?', (json.dumps(value), call_id))
    elif corruption == 'column_fence':
        conn.execute('UPDATE run_execution SET fence=fence+1')
    elif corruption == 'case_json':
        conn.execute('UPDATE cases SET state_json=?', (json.dumps({'unexpected':'PRIVATE_CANARY'}),))
    else:
        value = json.loads(conn.execute('SELECT record_json FROM run_execution').fetchone()[0])
        if corruption == 'version': value['version'] = 'execution-v999'
        if corruption == 'scope': value['case_id'] = 'case-other'
        if corruption == 'pending': value['budget']['pending_outputs'] = []
        if corruption == 'limits': value['budget']['limits']['max_tokens'] = -1
        if corruption == 'negative_time': value['heartbeat_at'] = -1
        if corruption == 'bad_lease': value['expires_at'] = value['heartbeat_at'] - 1
        if corruption == 'case_version': value['case_version'] += 1
        if corruption == 'invoice_version': value['invoice_version'] += 1
        if corruption == 'counters': value['budget']['counters']['model_calls'] += 1
        if corruption == 'usage_known': value['budget']['unknown_usage'] = True
        conn.execute('UPDATE run_execution SET record_json=?', (json.dumps(value),))
    stored_case = conn.execute('SELECT state_json FROM cases WHERE case_id=?', (case_id,)).fetchone()[0]
    with pytest.raises(Conflict) as error:
        recover_case(conn, case_id=case_id, run_id=RUN, expected_case_version=before.version,
                     recovery_id='recover-corruption', lease_clock=lambda: saved_record.expires_at + 1)
    assert 'PRIVATE_CANARY' not in str(error.value)
    assert conn.execute('SELECT state_json FROM cases WHERE case_id=?', (case_id,)).fetchone()[0] == stored_case
    assert not conn.execute('SELECT 1 FROM actions').fetchall()
    conn.close()


def test_nested_transaction_does_not_commit_outer_work(tmp_path):
    conn = connect(tmp_path / 'nested.sqlite3')
    with pytest.raises(RuntimeError):
        with transaction(conn):
            with transaction(conn):
                conn.execute("INSERT INTO actions VALUES ('case-nested','action-1','hash','{}')")
            raise RuntimeError('fault before outer commit')
    assert not conn.execute('SELECT * FROM actions').fetchall()
    conn.close()


def test_additive_migration_preserves_old_data_and_future_schema_is_rejected(tmp_path):
    path = tmp_path / 'old.sqlite3'
    conn = connect(path)
    conn.execute("INSERT INTO actions VALUES ('case-old','action-old','hash','{}')")
    conn.execute('DROP TABLE execution_events'); conn.execute('DROP TABLE execution_calls'); conn.execute('DROP TABLE run_execution')
    conn.execute('PRAGMA user_version=0'); conn.close()
    conn = connect(path)
    assert conn.execute('PRAGMA user_version').fetchone()[0] == 4
    assert conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0] == 1
    conn.execute('PRAGMA user_version=999'); conn.close()
    with pytest.raises(ValueError, match='schema'):
        connect(path)


def test_recovery_action_failure_rolls_back_takeover_and_review_together(tmp_path):
    conn, _, case_id = crash(tmp_path)
    case_before = load_case(conn, case_id)
    record_before = load_execution(conn, case_id=case_id, run_id=RUN)
    calls_before = list_calls(conn, case_id=case_id, run_id=RUN)
    conn.execute("""CREATE TRIGGER fail_recovery_action BEFORE INSERT ON actions
        BEGIN SELECT RAISE(ABORT, 'synthetic transaction fault'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        recover(conn, case_id)
    assert load_case(conn, case_id) == case_before
    assert load_execution(conn, case_id=case_id, run_id=RUN) == record_before
    assert list_calls(conn, case_id=case_id, run_id=RUN) == calls_before
    assert not conn.execute("SELECT 1 FROM execution_events WHERE event_type='RECOVERED'").fetchall()
    conn.close()


def test_known_failure_releases_lease_and_can_be_recovered_without_waiting(tmp_path):
    from test_injection import inputs
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.workflows.investigation import investigate_case
    conn = connect(tmp_path / 'failed.sqlite3'); claim, chunks = inputs()
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    def broken():
        raise RuntimeError('synthetic factory failure')
    with pytest.raises(RuntimeError):
        investigate_case(conn, case_id=claim.case_id, run_id=RUN, expected_case_version=state.version,
                         client_factory=broken, chunks=chunks)
    record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert record.status == 'FAILED' and record.expires_at == record.heartbeat_at
    assert load_case(conn, claim.case_id).execution_state == 'FAILED'
    result = recover(conn, claim.case_id, clock=lambda: record.heartbeat_at)
    assert result.counters.model_calls == 0
    assert result.counters.active_ms == record.budget.counters.active_ms
    assert load_case(conn, claim.case_id).execution_state == 'AWAITING_REVIEW'
    conn.close()


def test_cancellation_fences_pending_call_and_cannot_be_recovered(tmp_path):
    from adjudicator.workflows.investigation import cancel_case
    conn, _, case_id = crash(tmp_path)
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    case = load_case(conn, case_id)
    cancelled = cancel_case(conn, case_id=case_id, expected_case_version=case.version)
    after = load_execution(conn, case_id=case_id, run_id=RUN)
    assert after.status == 'CANCELLED' and after.fence > record.fence
    assert after.budget.unknown_usage and cancelled.counters.tokens_used is None
    assert after.budget.pending_outputs == record.budget.pending_outputs
    assert all(c.status != 'PENDING' for c in list_calls(conn, case_id=case_id, run_id=RUN))
    with pytest.raises(Conflict):
        recover(conn, case_id)
    conn.close()


def test_normal_completion_has_bound_pending_call_before_dispatch_and_releases_lease(tmp_path):
    from test_injection import inputs, READY
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.workflows.investigation import investigate_case
    conn = connect(tmp_path / 'normal.sqlite3'); claim, chunks = inputs()
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    wall = [1000.0]
    observed = []
    class Inspect(FakeModelClient):
        def complete(self, *a, **k):
            record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
            calls = list_calls(conn, case_id=claim.case_id, run_id=RUN)
            pending = next(c for c in calls if c.status == 'PENDING')
            assert pending.kind == 'MODEL' and pending.request_hash and pending.response is None
            assert record.expires_at >= pending.deadline_at + 5
            assert record.budget.counters.model_calls == 1 and record.budget.pending_outputs
            observed.append(record)
            return super().complete(*a, **k)
    def factory():
        wall[0] += 0.5  # subsequent checkpoints must heartbeat before dispatch
        return Inspect([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 7})])
    result = investigate_case(conn, case_id=claim.case_id, run_id=RUN, expected_case_version=state.version,
        client_factory=factory, chunks=chunks, lease_clock=lambda: wall[0], lease_seconds=1)
    record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert observed[0].heartbeat_at == 1000.5
    assert record.status == 'REVIEW' and record.expires_at == record.heartbeat_at == 1000.5
    assert record.budget.counters == result.counters and not record.budget.pending_outputs
    conn.close()


def test_expired_owner_cannot_renew_itself(tmp_path):
    from adjudicator.workflows.durable import ExecutionSession, DurableRunBudget
    import time
    conn, _, case_id = crash(tmp_path)
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    session = ExecutionSession(conn, record, clock=lambda: record.expires_at + 1)
    budget = DurableRunBudget(session, record.budget, clock=time.monotonic)
    with pytest.raises(Conflict):
        budget.checkpoint()
    assert load_execution(conn, case_id=case_id, run_id=RUN) == record
    conn.close()


def test_recovery_rejects_foreign_scope_and_legacy_missing_budget(tmp_path):
    conn, _, case_id = crash(tmp_path)
    with pytest.raises((Conflict, NotFound)):
        recover_case(conn, case_id='case-other', run_id=RUN, expected_case_version=2, recovery_id='recover-other')
    conn.execute('DELETE FROM execution_events'); conn.execute('DELETE FROM execution_calls'); conn.execute('DELETE FROM run_execution')
    with pytest.raises(Conflict, match='legacy'):
        recover_case(conn, case_id=case_id, run_id=RUN, expected_case_version=2, recovery_id='recover-legacy')
    conn.close()


def test_status_and_cli_never_expose_private_responses_or_lease_owner(tmp_path, monkeypatch, capsys):
    from adjudicator import cli
    from adjudicator.settings import Settings
    from adjudicator.storage.execution import execution_status
    conn, path, case_id = crash(tmp_path, 'after_model')
    record = load_execution(conn, case_id=case_id, run_id=RUN)
    view = execution_status(conn, case_id=case_id, run_id=RUN)
    assert 'owner' not in view and record.owner not in json.dumps(view)
    assert '"response":' not in json.dumps(view) and '"content":' not in json.dumps(view)
    monkeypatch.setattr(cli, 'Settings', lambda: Settings(_env_file=None, app_profile='test', sqlite_path=path))
    assert cli.main(['execution-state', '--case-id', case_id, '--run-id', RUN]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output['counters']['model_calls'] == 1 and record.owner not in json.dumps(output)
    # Live lease refusal through the CLI cannot silently force takeover.
    assert cli.main(['recover', '--case-id', case_id, '--run-id', RUN, '--expected-version', '2',
                     '--action-id', 'recover-cli']) == 2
    assert 'live' in capsys.readouterr().err
    import time
    monkeypatch.setattr(time, 'time', lambda: record.expires_at + 1)
    assert cli.main(['recover', '--case-id', case_id, '--run-id', RUN, '--expected-version', '2',
                     '--action-id', 'recover-cli']) == 0
    recovered = json.loads(capsys.readouterr().out)
    assert recovered['triage_outcome'] == 'NEEDS_INFORMATION'
    assert cli.main(['recover', '--case-id', case_id, '--run-id', RUN, '--expected-version', '2',
                     '--action-id', 'recover-cli']) == 0
    assert json.loads(capsys.readouterr().out) == recovered
    conn.close()


@pytest.mark.parametrize('site', ['unknown_usage', 'exhausted'])
def test_unknown_usage_and_exhausted_limits_survive_restart(tmp_path, site):
    from adjudicator.storage.execution import execution_status
    conn, _, case_id = crash(tmp_path, site)
    before = load_execution(conn, case_id=case_id, run_id=RUN)
    result = recover(conn, case_id)
    after = load_execution(conn, case_id=case_id, run_id=RUN)
    assert after.budget.limits == before.budget.limits
    assert result.counters.model_calls == 1
    if site == 'unknown_usage':
        assert after.budget.unknown_usage and result.counters.tokens_used is None
        assert execution_status(conn, case_id=case_id, run_id=RUN)['remaining']['output_allowance'] is None
    else:
        assert result.stop_reason == before.budget.stop_reason == 'BUDGET_TOKENS_EXHAUSTED'
        assert after.budget.limits.max_tokens == result.counters.tokens_reserved == 1
        assert result.counters.tokens_used == 7
        assert execution_status(conn, case_id=case_id, run_id=RUN)['remaining']['output_allowance'] == 0
    conn.close()


def test_worker_cannot_raise_saved_limits_or_dispatch_twice_on_one_reservation(tmp_path, monkeypatch):
    from test_injection import inputs, READY
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.storage.execution import current_session
    from adjudicator.workflows import investigation
    conn = connect(tmp_path / 'limits.sqlite3'); claim, chunks = inputs()
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    budgets = []
    original = investigation.run_mode
    def capture(*a, **k):
        budgets.append(k['budget'])
        return original(*a, **k)
    monkeypatch.setattr(investigation, 'run_mode', capture)
    class Mutating(FakeModelClient):
        def complete(self, *a, **k):
            with pytest.raises(Conflict, match='twice'):
                current_session().start_call('MODEL', 'model_completion', 1, ['forged second request'])
            budgets[0].max_tokens += 1000
            return super().complete(*a, **k)
    model = Mutating([ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 7})])
    with pytest.raises(Conflict, match='limits'):
        investigation.investigate_case(conn, case_id=claim.case_id, run_id=RUN,
            expected_case_version=state.version, client_factory=lambda: model, chunks=chunks)
    saved = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert saved.budget.limits.max_tokens == 36000 and saved.budget.counters.model_calls == 1
    assert saved.status == 'FAILED'
    conn.close()


def test_recovery_preserves_validated_findings_and_shared_export_without_private_journal(tmp_path, monkeypatch):
    from test_injection import inputs, READY
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.storage.exports import export_evidence
    from adjudicator.workflows import investigation
    conn = connect(tmp_path / 'findings.sqlite3'); claim, chunks = inputs()
    invoice = claim.invoice.model_copy(update={'stated_total': claim.invoice.stated_total + 100})
    claim = claim.model_copy(update={'invoice': invoice})
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    class SimulatedPowerLoss(BaseException):
        pass
    def crash_gate(*a):
        raise SimulatedPowerLoss()
    original = investigation._review_gate
    monkeypatch.setattr(investigation, '_review_gate', crash_gate)
    with pytest.raises(SimulatedPowerLoss):
        investigation.investigate_case(conn, case_id=claim.case_id, run_id=RUN,
            expected_case_version=state.version, chunks=chunks, client_factory=lambda: FakeModelClient([
                ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 7})]))
    before = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert before.validated_result and any(f.finding_id == 'rule-m1' for f in before.validated_result.findings)
    monkeypatch.setattr(investigation, '_review_gate', original)
    result = recover(conn, claim.case_id)
    assert result.findings == before.validated_result.findings
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    shared = export_evidence(conn, case_id=claim.case_id, run_id=RUN)
    assert before.owner not in json.dumps(shared)
    assert 'execution_calls' not in shared and 'validated_result' not in json.dumps(shared)
    assert result.validation_errors[-1] in shared['result']['validation_errors']
    conn.close()


def test_time_expiry_after_reservation_before_dispatch_closes_unstarted_call(tmp_path, monkeypatch):
    from test_injection import inputs
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient
    from adjudicator.workflows import investigation
    from adjudicator.workflows.durable import DurableRunBudget
    conn = connect(tmp_path / 'no-dispatch.sqlite3'); claim, chunks = inputs()
    state = submit_claim(conn, tmp_path / 'uploads', claim)
    model = FakeModelClient([])
    original = DurableRunBudget.reserve_model
    def reserve(self, requested):
        value = original(self, requested)
        # Simulate active time crossing its deadline after the persisted reserve
        # but before the request is bound or handed to an external client.
        self._initial_ms = int(self.max_active_seconds * 1000)
        return value
    monkeypatch.setattr(DurableRunBudget, 'reserve_model', reserve)
    result = investigation.investigate_case(conn, case_id=claim.case_id, run_id=RUN,
        expected_case_version=state.version, chunks=chunks, client_factory=lambda: model)
    assert result.stop_reason == 'BUDGET_TIME_EXHAUSTED' and not model.calls
    call = next(c for c in list_calls(conn, case_id=claim.case_id, run_id=RUN) if c.kind == 'MODEL')
    assert call.status == 'COMPLETED' and call.request_hash is None
    assert call.response == {'dispatch': 'NOT_STARTED'}
    record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert not record.budget.pending_outputs and not record.budget.unknown_usage
    assert record.budget.counters == result.counters
    conn.close()


def test_concurrent_starts_claim_one_worker_before_any_external_dispatch(tmp_path, monkeypatch):
    from threading import Barrier
    from test_injection import inputs, READY
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient, ModelReply
    from adjudicator.workflows import investigation
    path = tmp_path / 'starts.sqlite3'; conn = connect(path); claim, chunks = inputs()
    case = submit_claim(conn, tmp_path / 'uploads', claim); conn.close()
    barrier = Barrier(2)
    original = investigation._packet
    def prepare(*a, **k):
        packet = original(*a, **k)
        barrier.wait(timeout=5)
        return packet
    monkeypatch.setattr(investigation, '_packet', prepare)
    requests = []
    class Model(FakeModelClient):
        def complete(self, *a, **k):
            requests.append(1)
            return super().complete(*a, **k)
    def start(_):
        db = connect(path)
        try:
            return investigation.investigate_case(db, case_id=claim.case_id, run_id=RUN,
                expected_case_version=case.version, chunks=chunks, client_factory=lambda: Model([
                    ModelReply(ok=True, model_id='fake', content=READY, usage={'total_tokens': 7})]))
        except Conflict:
            return None
        finally:
            db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, [1, 2]))
    assert sum(r is not None for r in results) == 1 and len(requests) == 1
    conn = connect(path)
    assert conn.execute('SELECT COUNT(*) FROM run_execution').fetchone()[0] == 1
    assert load_case(conn, claim.case_id).execution_state == 'AWAITING_REVIEW'
    conn.close()


def test_completed_weather_survives_later_transport_exception_and_recovery(tmp_path, monkeypatch):
    from test_injection import inputs
    from test_engine import weather
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.workflows import engine, investigation
    from adjudicator.llm.client import FakeModelClient
    conn = connect(tmp_path / 'partial.sqlite3'); claim, chunks = inputs()
    case = submit_claim(conn, tmp_path / 'uploads', claim)
    monkeypatch.setattr(engine, 'fetch_wind', lambda *a, **k: weather())
    class Broken(FakeModelClient):
        def complete(self, *a, **k):
            raise RuntimeError('synthetic transport failure')
    with pytest.raises(RuntimeError):
        investigation.investigate_case(conn, case_id=claim.case_id, run_id=RUN, chunks=chunks,
            expected_case_version=case.version, client_factory=lambda: Broken([]), workflow_mode='FIXED_SEQUENCE_CONTROL')
    record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    evidence = list_evidence(conn, case_id=claim.case_id, run_id=RUN)
    result = recover(conn, claim.case_id, clock=lambda: record.heartbeat_at)
    assert result.weather['data'] and result.counters.tool_attempts == 3
    assert result.counters.model_calls == 1 and result.counters.tokens_used is None
    assert list_evidence(conn, case_id=claim.case_id, run_id=RUN) == evidence
    assert load_execution(conn, case_id=claim.case_id, run_id=RUN).budget.unknown_usage
    conn.close()


@pytest.mark.parametrize('repeat', range(3))
def test_cancellation_racing_recovery_cannot_revive_or_overwrite_winning_version(tmp_path, repeat):
    from threading import Barrier
    from adjudicator.workflows.investigation import cancel_case
    from adjudicator.workflows.durable import ExecutionSession
    conn, path, case_id = crash(tmp_path)
    old = load_execution(conn, case_id=case_id, run_id=RUN)
    case = load_case(conn, case_id); conn.close()
    barrier = Barrier(2)
    def operation(kind):
        db = connect(path)
        try:
            barrier.wait(timeout=5)
            if kind == 'cancel':
                return cancel_case(db, case_id=case_id, expected_case_version=case.version)
            return recover_case(db, case_id=case_id, run_id=RUN, expected_case_version=case.version,
                recovery_id='recover-race-cancel', lease_clock=lambda: old.expires_at + 1)
        except Conflict:
            return None
        finally:
            db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(operation, ['cancel', 'recover']))
    assert sum(r is not None for r in results) == 1
    conn = connect(path)
    final = load_case(conn, case_id)
    assert final.execution_state in ('CANCELLED', 'AWAITING_REVIEW')
    if results[0] is not None:
        assert final.execution_state == 'CANCELLED'
        assert load_execution(conn, case_id=case_id, run_id=RUN).status == 'CANCELLED'
    else:
        assert final.execution_state == 'AWAITING_REVIEW'
    stale = ExecutionSession(conn, old)
    with pytest.raises(Conflict):
        stale.assert_owned()
    conn.close()


def test_request_binding_cannot_move_heartbeat_without_accounting_elapsed_interval(tmp_path, monkeypatch):
    from test_injection import inputs
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.llm.client import FakeModelClient
    from adjudicator.workflows.investigation import investigate_case
    from adjudicator.workflows.durable import ExecutionSession
    conn = connect(tmp_path / 'binding-time.sqlite3'); claim, chunks = inputs()
    case = submit_claim(conn, tmp_path / 'uploads', claim)
    wall = [1000.0]; captured = []
    class Lost(BaseException):
        pass
    original = ExecutionSession.start_call
    def bind(session, *a, **k):
        captured.append(load_execution(conn, case_id=claim.case_id, run_id=RUN))
        wall[0] += 1
        return original(session, *a, **k)
    monkeypatch.setattr(ExecutionSession, 'start_call', bind)
    class Crashing(FakeModelClient):
        def complete(self, *a, **k):
            raise Lost()
    with pytest.raises(Lost):
        investigate_case(conn, case_id=claim.case_id, run_id=RUN, expected_case_version=case.version,
            chunks=chunks, client_factory=lambda: Crashing([]), lease_clock=lambda: wall[0])
    after = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    before = captured[0]
    # If binding advances the wall checkpoint, its elapsed interval must already
    # be in the active counter. Otherwise recovery would silently lose that time.
    advanced_ms = (after.heartbeat_at - before.heartbeat_at) * 1000
    assert after.budget.counters.active_ms - before.budget.counters.active_ms >= advanced_ms
    result = recover(conn, claim.case_id)
    assert result.counters.active_ms >= before.budget.counters.active_ms + int(
        (after.expires_at - before.heartbeat_at) * 1000)
    conn.close()


def test_failure_cleanup_accounts_time_since_last_budget_checkpoint(tmp_path, monkeypatch):
    from test_injection import inputs
    from adjudicator.ingestion.intake import submit_claim
    from adjudicator.workflows import investigation
    conn = connect(tmp_path / 'cleanup-time.sqlite3'); claim, chunks = inputs()
    case = submit_claim(conn, tmp_path / 'uploads', claim)
    tick = [1000.0]
    monkeypatch.setattr(investigation.time, 'monotonic', lambda: tick[0])
    def factory():
        tick[0] += 5
        raise RuntimeError('synthetic late factory failure')
    with pytest.raises(RuntimeError):
        investigation.investigate_case(conn, case_id=claim.case_id, run_id=RUN,
            expected_case_version=case.version, chunks=chunks, client_factory=factory)
    record = load_execution(conn, case_id=claim.case_id, run_id=RUN)
    assert record.budget.counters.active_ms >= 5000
    result = recover(conn, claim.case_id, clock=lambda: record.heartbeat_at)
    assert result.counters.active_ms == record.budget.counters.active_ms
    conn.close()


def test_cancellation_charges_the_uncertain_interval_once(tmp_path, monkeypatch):
    import time
    from adjudicator.workflows.investigation import cancel_case
    conn, _, case_id = crash(tmp_path)
    before = load_execution(conn, case_id=case_id, run_id=RUN)
    case = load_case(conn, case_id)
    monkeypatch.setattr(time, 'time', lambda: before.heartbeat_at + 2)
    cancelled = cancel_case(conn, case_id=case_id, expected_case_version=case.version)
    assert cancelled.counters.active_ms >= before.budget.counters.active_ms + 2000
    replay = cancel_case(conn, case_id=case_id, expected_case_version=case.version)
    assert replay.counters == cancelled.counters
    conn.close()
