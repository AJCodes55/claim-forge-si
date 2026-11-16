"""Append-only case/run-scoped records of trusted follow-up choices."""
import json
import sqlite3
from adjudicator.storage.execution import assert_execution_write

from adjudicator.contracts.schemas import WorkflowDecision
from adjudicator.storage.db import transaction
from adjudicator.storage.ledger import LedgerConflict, LedgerError, get_evidence, load_packet


def _canonical(decision: WorkflowDecision) -> str:
    return json.dumps(decision.model_dump(mode='json'), sort_keys=True, separators=(',', ':'))


def _validate_scope(conn, decision, case_id, run_id, decision_id):
    if (decision.case_id, decision.run_id, decision.decision_id) != (case_id, run_id, decision_id):
        raise LedgerError('stored workflow decision does not match its scope or identity')
    for evidence_id in decision.evidence_ids:
        get_evidence(conn, case_id=case_id, run_id=run_id, evidence_id=evidence_id)


def append_decision(conn: sqlite3.Connection, decision: WorkflowDecision) -> WorkflowDecision:
    """Persist application-selected action/summary, with immutable same-payload replay."""
    decision = WorkflowDecision.model_validate(decision.model_dump())
    with transaction(conn):
        assert_execution_write(conn, decision.case_id, decision.run_id)
        load_packet(conn, case_id=decision.case_id, run_id=decision.run_id)
        _validate_scope(conn, decision, decision.case_id, decision.run_id, decision.decision_id)
        prior = conn.execute('SELECT decision_json FROM workflow_decisions '
                             'WHERE case_id=? AND run_id=? AND decision_id=?',
                             (decision.case_id, decision.run_id, decision.decision_id)).fetchone()
        encoded = _canonical(decision)
        if prior:
            if prior[0] != encoded:
                raise LedgerConflict('workflow decision ID is already bound to different content')
            return decision
        conn.execute('INSERT INTO workflow_decisions VALUES (?,?,?,?)',
                     (decision.case_id, decision.run_id, decision.decision_id, encoded))
        from adjudicator.storage.traces import managed_trace
        managed_trace(conn,decision.case_id,decision.run_id,'DECISION_SELECTED',
            refs={'evidence_refs':decision.evidence_ids},decision_action=decision.action,check_name=decision.check_name)
    return decision


def list_decisions(conn: sqlite3.Connection, *, case_id: str, run_id: str) -> list[WorkflowDecision]:
    """Read selection order while rechecking scope and evidence references after restart."""
    load_packet(conn, case_id=case_id, run_id=run_id)
    rows = conn.execute('SELECT decision_id,decision_json FROM workflow_decisions '
                        'WHERE case_id=? AND run_id=? ORDER BY rowid', (case_id, run_id)).fetchall()
    decisions = []
    for decision_id, encoded in rows:
        decision = WorkflowDecision.model_validate_json(encoded)
        _validate_scope(conn, decision, case_id, run_id, decision_id)
        decisions.append(decision)
    return decisions
