"""Freeze and execute an approved continuation of a closed controlled run."""

import argparse
from contextlib import closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from pydantic import Field

import controlled
from adjudicator.contracts.schemas import Contract, Id, Sha256
from adjudicator.evaluation.results import Manifest, ResultRecord, _read, canonical, validate_bundle
from adjudicator.evaluation.session import SessionJournal
from adjudicator.ingestion.private_files import ensure_private_directory, open_private_file
from adjudicator.storage.db import transaction
from adjudicator.workflows import preparation

from controlled import pdf_review, protocol


class ContinuationPlan(Contract):
    parent: Id
    parent_plan_sha256: Sha256
    parent_results_sha256: Sha256
    parent_summary_sha256: Sha256
    manifest_sha256: Sha256
    task_ids: list[Id] = Field(min_length=1, max_length=10000)
    remaining_calls: int = Field(strict=True, gt=0)
    remaining_reserved_output: int = Field(strict=True, gt=0)
    control_hashes: dict[str, Sha256]


@dataclass(frozen=True)
class ClosedRun:
    directory: Path
    original_directory: Path
    original_plan: controlled.FrozenPlan
    manifest: Manifest
    metadata: dict
    records: dict[str, ResultRecord]
    summary: dict
    pending: list[str]
    packet_origins: dict[str, Path]


def _control_hashes():
    paths = [Path(__file__), Path(controlled.__file__), Path(protocol.__file__)]
    return {path.name: protocol.file_hash(path) for path in paths}


def _bytes(value):
    return (canonical(value) + '\n').encode()


def _workspace(directory):
    directory = pdf_review._workspace(directory)
    protocol.require(directory.parent == protocol.output_root(controlled.ROOT).resolve(),
                     'continuations require a direct child of the evaluation root')
    return directory


def _segment_journal(directory, plan):
    protocol.bundle_file(directory, 'session.sqlite3')
    return SessionJournal(directory / 'session.sqlite3', max_calls=plan.remaining_calls,
                          max_reserved_output=plan.remaining_reserved_output)


def _read_child(directory, approved_hash):
    raw = protocol.bundle_file(directory, 'continuation.json').read_bytes()
    protocol.require(protocol.digest(raw) == approved_hash, 'explicit approved continuation hash does not match')
    plan = ContinuationPlan.model_validate_json(raw)
    protocol.require(plan.control_hashes == _control_hashes(), 'continuation controller changed')
    return plan


def _final_receipt(directory):
    path = protocol.bundle_file(directory, 'session.sqlite3')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='final_export'").fetchone():
            return None
        return db.execute('SELECT records_hash,summary_json FROM final_export WHERE id=1').fetchone()


def _load_closed(directory, approved_hash, *, ancestors=frozenset()):
    directory = _workspace(directory)
    protocol.require(directory not in ancestors and len(ancestors) < 153, 'invalid continuation lineage')
    if (directory / 'continuation.json').exists():
        plan = _read_child(directory, approved_hash)
        parent = _load_closed(pdf_review._child(directory.parent, plan.parent), plan.parent_plan_sha256,
                              ancestors=ancestors | {directory})
        manifest = _verify_child(directory, plan, parent)
        journal = _segment_journal(directory, plan)
        original_directory, original_plan, metadata = parent.original_directory, parent.original_plan, parent.metadata
        previous_summary, origins = parent.summary, dict(parent.packet_origins)
        active = plan.task_ids
        manifest_hash = plan.manifest_sha256
    else:
        directory, original_plan, manifest, metadata = controlled.verify_plan(directory, approved_hash, continuation=True)
        original_directory, previous_summary, origins = directory, {}, {}
        journal = controlled._journal(directory, original_plan)
        active = [task.task_id for task in manifest.tasks]
        manifest_hash = original_plan.manifest_sha256
    phase, calls, task_rows = journal.state()
    protocol.require(phase in ('FINISHED', 'HALTED') and journal.approval() == approved_hash,
                     'parent must be closed under its original approval')
    protocol.require(all(call[2] != 'PENDING' and call[1] in active for call in calls), 'parent has unclosed reservations')
    result_bytes = protocol.bundle_file(directory, 'task_results.jsonl').read_bytes()
    summary_bytes = protocol.bundle_file(directory, 'session_summary.json').read_bytes()
    receipt = _final_receipt(directory)
    protocol.require(receipt is not None and receipt[0] == protocol.digest(result_bytes)
                     and summary_bytes == (receipt[1] + '\n').encode(),
                     'parent export changed after finalization')
    validate_bundle(directory, require_complete=True, expected_manifest_sha256=manifest_hash)
    summary = json.loads(summary_bytes)
    for key, count in {'network_reservations': len(calls), 'reserved_output_tokens': sum(call[3] for call in calls),
                       'unknown_network_calls': sum(call[2] != 'KNOWN' for call in calls)}.items():
        protocol.require(summary[key] == previous_summary.get(key, 0) + count, 'parent allowance totals differ from journal')
    parsed = [ResultRecord.model_validate_json(line) for line in result_bytes.splitlines()]
    records = {record.task.task_id: record for record in parsed}
    states = {row[0]: row[1] for row in task_rows}
    protocol.require(set(states) == set(active), 'parent journal differs from active tasks')
    protocol.require(set(records) == {task.task_id for task in manifest.tasks}, 'parent records differ from manifest')
    pending = [task.task_id for task in manifest.tasks if states.get(task.task_id) == 'PENDING']
    called = {call[1] for call in calls}
    protocol.require(all(records[task_id].status == 'BLOCKED' and task_id not in called for task_id in pending),
                     'only never-started, unreserved tasks may continue')
    for task_id in active:
        if records[task_id].packet_hash:
            origins[task_id] = directory
    return ClosedRun(directory, original_directory, original_plan, manifest, metadata, records, summary, pending, origins)


def _parent_hashes(parent):
    return {name: protocol.file_hash(protocol.bundle_file(parent.directory, filename)) for name, filename in (
        ('parent_results_sha256', 'task_results.jsonl'), ('parent_summary_sha256', 'session_summary.json'))}


def _remaining(parent):
    return (parent.original_plan.max_model_calls - parent.summary['network_reservations'],
            parent.original_plan.max_reserved_output_tokens - parent.summary['reserved_output_tokens'])


def _verify_child(directory, plan, parent):
    protocol.require(plan.parent == parent.directory.name and plan.task_ids == parent.pending,
                     'continuation differs from parent task suffix')
    protocol.require(all(getattr(plan, key) == digest for key, digest in _parent_hashes(parent).items()),
                     'continuation parent artifacts changed')
    protocol.require((plan.remaining_calls, plan.remaining_reserved_output) == _remaining(parent),
                     'continuation allowance differs from parent remainder')
    raw = protocol.bundle_file(directory, 'manifest.json').read_bytes()
    expected = parent.manifest.model_copy(update={'run_set_id': directory.name})
    protocol.require(protocol.digest(raw) == plan.manifest_sha256 and Manifest.model_validate_json(raw) == expected,
                     'continuation manifest differs from original cohort')
    return expected


def freeze_continuation(parent_directory, *, parent_approved_plan_sha256):
    parent = _load_closed(parent_directory, parent_approved_plan_sha256)
    calls, output = _remaining(parent)
    protocol.require(parent.pending and calls > 0 and output > 0, 'no tasks or original allowance remain')
    directory = Path(tempfile.mkdtemp(prefix='execution-continuation-', dir=parent.directory.parent))
    ensure_private_directory(directory)
    manifest = _bytes(parent.manifest.model_copy(update={'run_set_id': directory.name}).model_dump(mode='json'))
    controlled._write(directory, 'manifest.json', manifest)
    plan = ContinuationPlan(parent=parent.directory.name, parent_plan_sha256=parent_approved_plan_sha256,
                            **_parent_hashes(parent), manifest_sha256=protocol.digest(manifest), task_ids=parent.pending,
                            remaining_calls=calls, remaining_reserved_output=output, control_hashes=_control_hashes())
    raw = _bytes(plan.model_dump(mode='json'))
    controlled._write(directory, 'continuation.json', raw)
    os.close(open_private_file(directory/'session.sqlite3'))
    _segment_journal(directory, plan).initialize(plan.task_ids)
    return directory, protocol.digest(raw)


def _claim_parent(directory, plan, approved_hash):
    # Separate registry keeps the finalized parent untouched. The same child can
    # finish claiming after a crash before its journal claim, but cannot execute twice.
    path = directory.parent / '.continuation-claims.sqlite3'
    try:
        os.close(open_private_file(path))
    except FileExistsError:
        protocol.bundle_file(directory.parent, path.name)
    with closing(sqlite3.connect(path, isolation_level=None, timeout=10)) as db, transaction(db):
        db.execute('CREATE TABLE IF NOT EXISTS continuations (parent TEXT PRIMARY KEY, child TEXT, approval TEXT)')
        db.execute('INSERT OR IGNORE INTO continuations VALUES (?,?,?)',
                   (plan.parent_plan_sha256, directory.name, approved_hash))
        claim = db.execute('SELECT child,approval FROM continuations WHERE parent=?', (plan.parent_plan_sha256,)).fetchone()
        protocol.require(claim == (directory.name, approved_hash), 'parent is already claimed by another continuation')


def _copy_inherited(directory, parent, selected):
    records = {}
    for task_id, record in parent.records.items():
        if task_id in selected:
            continue
        for artifact in (record.result_artifact, record.evidence_artifact, record.trace_artifact):
            if artifact is None:
                continue
            data = _read(parent.directory, artifact.path)
            protocol.require(protocol.digest(data) == artifact.sha256, 'retained artifact changed')
            relative = Path(artifact.path)
            folder = directory
            for part in relative.parts[:-1]:
                folder = pdf_review._child(folder, part)
                ensure_private_directory(folder)
            target = pdf_review._child(folder, relative.name)
            if target.exists():
                protocol.require(protocol.file_hash(protocol.bundle_file(folder, relative.name)) == artifact.sha256,
                                 'existing retained artifact changed')
            else:
                controlled._write(folder, relative.name, data)
        records[task_id] = record.model_copy(update={'run_set_id': directory.name})
    return records


def _prepare_segment(parent, selected):
    selected_sources = {parent.records[task_id].task.source_case_id for task_id in selected}
    packets = {}
    timing = {row['source_case_id']: row['actual_preparation_ms'] for row in parent.summary['shared_preparation']}
    for record in parent.records.values():
        case_id = record.task.source_case_id
        if case_id not in selected_sources or not record.packet_hash or case_id in packets:
            continue
        task_id = record.task.task_id
        directory = pdf_review._child(pdf_review._child(parent.packet_origins[task_id], 'runs'), task_id)
        path = protocol.bundle_file(directory, 'run.sqlite3')
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
            packet = controlled.load_packet(db, case_id=case_id, run_id=task_id)
        protocol.require(packet.packet_hash == record.packet_hash, 'retained shared packet differs from export')
        preparation.verify_seal(packet)
        packets[case_id] = packet.model_dump_json(), timing[case_id]

    def prepare(source, *, case_id, expected_case_version, index):
        if case_id not in packets:
            return controlled.prepare_investigation(source, case_id=case_id, expected_case_version=expected_case_version,
                                                    index=index)
        # Rebind the original sealed packet to the verified intake in this process.
        packet_json, active_ms = packets[case_id]
        binding = preparation.inputs(source, case_id)[-1]
        policy = preparation.policy_hash(index, None)
        signature = preparation._signature(packet_json, binding, policy, active_ms)
        return preparation.PreparedInvestigation(packet_json, binding, policy, active_ms, signature)

    return prepare


def _verified(directory, approved_hash):
    directory = _workspace(directory)
    plan = _read_child(directory, approved_hash)
    parent = _load_closed(pdf_review._child(directory.parent, plan.parent), plan.parent_plan_sha256, ancestors={directory})
    manifest = _verify_child(directory, plan, parent)
    journal = _segment_journal(directory, plan)
    phase, calls, tasks = journal.state()
    protocol.require({row[0] for row in tasks} == set(plan.task_ids) and all(call[1] in plan.task_ids for call in calls),
                     'continuation journal differs from approved tasks')
    return directory, plan, parent, manifest, journal, phase


def execute_continuation(directory, *, approved_plan_sha256):
    directory, plan, parent, manifest, journal, phase = _verified(directory, approved_plan_sha256)
    protocol.require(phase == 'PREPARED', 'continuation already consumed; only export is allowed')
    tasks = [task for task in manifest.tasks if task.task_id in plan.task_ids]
    prepare = _prepare_segment(parent, plan.task_ids)
    settings = controlled._live_settings()
    _claim_parent(directory, plan, approved_plan_sha256)
    journal.claim(approved_plan_sha256)
    controlled._run_tasks(directory, parent.original_directory/'intakes', parent.original_plan.sources,
                          tasks, parent.metadata, journal, settings, prepare=prepare)
    return export_continuation(directory, approved_plan_sha256=approved_plan_sha256)


def export_continuation(directory, *, approved_plan_sha256, acknowledge_interruption=False):
    directory, plan, parent, manifest, journal, phase = _verified(directory, approved_plan_sha256)
    protocol.require(journal.approval() == approved_plan_sha256, 'continuation is not claimed')
    if acknowledge_interruption:
        journal.halt()
    else:
        protocol.require(phase in ('FINISHED', 'HALTED'), 'continuation is not closed')
    inherited = None if _final_receipt(directory) else _copy_inherited(directory, parent, set(plan.task_ids))
    return controlled._export(directory, parent.original_plan, manifest, journal, inherited=inherited,
                              prior_summary=parent.summary, manifest_sha256=plan.manifest_sha256)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    for command in ('freeze', 'execute', 'export'):
        sub = subs.add_parser(command)
        sub.add_argument('directory', type=Path)
        sub.add_argument('--approved-plan-sha256', required=True)
        if command == 'export':
            sub.add_argument('--acknowledge-interruption', action='store_true')
    args = parser.parse_args()
    try:
        if args.command == 'freeze':
            directory, digest = freeze_continuation(args.directory, parent_approved_plan_sha256=args.approved_plan_sha256)
            plan = _read_child(directory, digest)
            manifest = Manifest.model_validate_json(protocol.bundle_file(directory, 'manifest.json').read_bytes())
            start = next(i for i, task in enumerate(manifest.tasks, 1) if task.task_id == plan.task_ids[0])
            result = {'status': 'FROZEN_AWAITING_OPERATOR_APPROVAL', 'directory': str(directory), 'plan_sha256': digest,
                      'first_task_position': start, 'remaining_tasks': len(plan.task_ids),
                      'retained_tasks': len(manifest.tasks) - len(plan.task_ids), 'max_model_calls': plan.remaining_calls,
                      'max_reserved_output_tokens': plan.remaining_reserved_output, 'model_calls': 0}
        elif args.command == 'execute':
            result = execute_continuation(args.directory, approved_plan_sha256=args.approved_plan_sha256)
        else:
            result = export_continuation(args.directory, approved_plan_sha256=args.approved_plan_sha256,
                                         acknowledge_interruption=args.acknowledge_interruption)
        print(json.dumps(result))
        return 0
    except Exception as failure:
        print(json.dumps({'status': 'REJECTED_OR_INTERRUPTED', 'failure_type': type(failure).__name__}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
