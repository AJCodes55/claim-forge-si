"""Durable HTTP acceptance receipts, separate from the fenced workflow journal."""
import hashlib
import json
import uuid

from adjudicator.contracts.api import ApiJobRecord, StartInvestigationRequest
from adjudicator.contracts.schemas import ResumeRequest, utcnow
from adjudicator.ingestion.errors import Conflict, NotFound

MIGRATION = """
CREATE TABLE IF NOT EXISTS api_jobs (
 job_id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(case_id),
 action_id TEXT NOT NULL, run_id TEXT NOT NULL, status TEXT NOT NULL,
 owner TEXT, request_hash TEXT NOT NULL, record_json TEXT NOT NULL,
 UNIQUE(case_id,action_id));
CREATE UNIQUE INDEX IF NOT EXISTS one_active_api_job_per_case ON api_jobs(case_id)
 WHERE status IN ('QUEUED','RUNNING');
"""


def request_hash(operation,request):
    return hashlib.sha256(json.dumps({'operation':operation,'request':request.model_dump(mode='json')},
        sort_keys=True,separators=(',',':')).encode()).hexdigest()


def investigation_run_id(request):
    # Server namespace binds an accepted original run to its case/action receipt;
    # clients cannot supply a path or substitute another historical run pointer.
    value=request.case_id+'\0'+request.action_id
    return 'run-api-'+hashlib.sha256(value.encode()).hexdigest()[:24]


def command(record):
    model=StartInvestigationRequest if record.operation=='INVESTIGATE' else ResumeRequest
    try:
        request=model.model_validate_json(record.request_json)
    except ValueError:
        raise Conflict('saved API job command is incompatible or corrupt') from None
    if ((request.case_id,request.action_id)!=(record.case_id,record.action_id)
            or request_hash(record.operation,request)!=record.request_hash):
        raise Conflict('saved API job command does not match its scope/receipt')
    if record.operation=='INVESTIGATE' and record.run_id!=investigation_run_id(request):
        raise Conflict('accepted investigation run does not match its request receipt')
    return request


def load_job(conn,job_id):
    row=conn.execute('SELECT job_id,case_id,action_id,run_id,status,owner,request_hash,record_json FROM api_jobs WHERE job_id=?',(job_id,)).fetchone()
    if row is None:raise NotFound('job not found')
    try:record=ApiJobRecord.model_validate_json(row[7])
    except ValueError:raise Conflict('saved API job is incompatible or corrupt') from None
    if (record.job_id,record.case_id,record.action_id,record.run_id,record.status,record.owner,record.request_hash)!=row[:7]:
        raise Conflict('saved API job scope or status is corrupt')
    request=command(record)
    if record.operation=='RESUME':
        from adjudicator.storage.continuations import load_continuation
        queued=load_continuation(conn,case_id=record.case_id,review_action_id=request.review_action_id)
        if (record.run_id!=queued.child_run_id or request.parent_run_id!=queued.parent_run_id
                or queued.resume_action_id not in (None,request.action_id)
                or (queued.resume_hash is not None and queued.resume_hash!=hashlib.sha256(request.model_dump_json().encode()).hexdigest())):
            raise Conflict('accepted resume does not match its original human request')
    return record


def replay_job(conn,operation,request):
    row=conn.execute('SELECT job_id FROM api_jobs WHERE case_id=? AND action_id=?',(request.case_id,request.action_id)).fetchone()
    if row is None:return None
    record=load_job(conn,row[0])
    if record.request_hash!=request_hash(operation,request):
        raise Conflict('API action ID was reused with different content or operation')
    return record


def active_job(conn,case_id):
    row=conn.execute("SELECT job_id FROM api_jobs WHERE case_id=? AND status IN ('QUEUED','RUNNING')",(case_id,)).fetchone()
    return load_job(conn,row[0]) if row else None


def _write(conn,record):
    record=ApiJobRecord.model_validate(record.model_dump())
    command(record)
    conn.execute('UPDATE api_jobs SET status=?,owner=?,record_json=? WHERE job_id=?',
        (record.status,record.owner,record.model_dump_json(),record.job_id))


def insert_job(conn,operation,request,run_id,config,*,capacity=32,completed=False):
    # Endpoint preflight and insertion must share the caller transaction: HTTP
    # acceptance never means a source/model call was already dispatched.
    if not conn.in_transaction:raise Conflict('job acceptance requires an atomic transaction')
    previous=replay_job(conn,operation,request)
    if previous:return previous
    if not completed and active_job(conn,request.case_id):raise Conflict('case already has queued or running work')
    pending=conn.execute("SELECT COUNT(*) FROM api_jobs WHERE status IN ('QUEUED','RUNNING')").fetchone()[0]
    if not completed and pending>=capacity:raise QueueFull()
    at=utcnow()
    record=ApiJobRecord(job_id='job-'+uuid.uuid4().hex,case_id=request.case_id,action_id=request.action_id,
        run_id=run_id,operation=operation,status='SUCCEEDED' if completed else 'QUEUED',
        completed_at=at if completed else None,request_hash=request_hash(operation,request),
        request_json=request.model_dump_json(),config=config,created_at=at,updated_at=at)
    command(record)
    conn.execute('INSERT INTO api_jobs VALUES (?,?,?,?,?,?,?,?)',(record.job_id,record.case_id,record.action_id,
        record.run_id,record.status,record.owner,record.request_hash,record.model_dump_json()))
    return record


class QueueFull(Exception):
    """Bounded acceptance capacity; HTTP adapter maps to a fixed 503 response."""


def claim_next(conn,owner):
    from adjudicator.storage.db import transaction
    with transaction(conn):
        row=conn.execute("SELECT job_id FROM api_jobs WHERE status='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
        if row is None:return None
        record=load_job(conn,row[0])
        claimed=record.model_copy(update={'status':'RUNNING','owner':owner,'updated_at':utcnow()})
        _write(conn,claimed)
        return claimed


def finish_job(conn,record,status,*,failure_code=None):
    from adjudicator.storage.db import transaction
    with transaction(conn):
        current=load_job(conn,record.job_id)
        # A cancellation/recovery wins. A late worker cannot turn its terminal
        # receipt back into success or overwrite the newer operator decision.
        if current.status!='RUNNING' or current.owner!=record.owner:return False
        at=utcnow()
        _write(conn,current.model_copy(update={'status':status,'failure_code':failure_code,
            'updated_at':at,'completed_at':at}))
        return True


def cancel_jobs(conn,case_id):
    if not conn.in_transaction:raise Conflict('job cancellation must share the case transaction')
    rows=conn.execute("SELECT job_id FROM api_jobs WHERE case_id=? AND status IN ('QUEUED','RUNNING')",(case_id,)).fetchall()
    for row in rows:
        current=load_job(conn,row[0]);at=utcnow()
        _write(conn,current.model_copy(update={'status':'CANCELLED','updated_at':at,'completed_at':at}))


def reconcile_finished(conn,job):
    """Recover only proven local completion, never repeat a workflow call."""
    if job.status!='RUNNING':return job
    from adjudicator.storage.ledger import load_result
    from adjudicator.storage.execution import load_execution
    from adjudicator.ingestion.intake import load_case
    record_row=conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?',(job.case_id,job.run_id)).fetchone()
    if record_row:
        execution=load_execution(conn,case_id=job.case_id,run_id=job.run_id)
        if execution.status=='REVIEW':
            load_result(conn,case_id=job.case_id,run_id=job.run_id)
            finish_job(conn,job,'SUCCEEDED')
            return load_job(conn,job.job_id)
        if execution.status=='CANCELLED':
            finish_job(conn,job,'CANCELLED')
            return load_job(conn,job.job_id)
    elif load_case(conn,job.case_id).execution_state=='CANCELLED':
        finish_job(conn,job,'CANCELLED')
        return load_job(conn,job.job_id)
    return job


def reconcile_startup(conn):
    # The runner must hold the database's OS process lock first. RUNNING can
    # have crashed before/after dispatch; lacking completion is never a retry.
    from adjudicator.storage.db import transaction
    with transaction(conn):
        rows=conn.execute("SELECT job_id FROM api_jobs WHERE status='RUNNING' ORDER BY rowid").fetchall()
        for row in rows:
            current=reconcile_finished(conn,load_job(conn,row[0]))
            if current.status=='RUNNING':finish_job(conn,current,'INTERRUPTED',failure_code='WORKER_INTERRUPTED')
