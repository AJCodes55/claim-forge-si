"""Local HTTP adapter over existing versioned intake/workflow services.

Importing this module creates no app, thread, database, key load or network call.
Only lifespan starts the single durable worker; endpoints never execute model I/O.
"""
from contextlib import asynccontextmanager
import inspect
import sqlite3
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from fastapi.responses import Response
from adjudicator.api.boundary import LocalBoundary, error
from adjudicator.api.dev_cases import load_dev_cases, pdf_bytes as dev_pdf, public as dev_public
from adjudicator.api.geocoding import AddressLookupUnavailable, lookup_address
from adjudicator.api.runtime import JobRunner
from adjudicator.contracts import api as contracts, schemas
from adjudicator.contracts.api import (
    AddressLookupRequest, AddressMatch, ApiConfirmationRequest, ApiJobResponse, ApiReviewRequest, CancelCaseRequest,
    CaseDetail, CaseJobPage, RecoverRunRequest, StartInvestigationRequest, SubmitClaimRequest,
)
from adjudicator.contracts.schemas import ArtifactReference, CaseState, Id, InvestigationResult, ResumeRequest
from adjudicator.ingestion.errors import Conflict, IntakeError, NotFound
from adjudicator.ingestion.intake import (
    confirm_invoice, investigation_inputs, load_case, load_declarations, load_draft, submit_claim, _artifact,
)
from adjudicator.ingestion.pdf import store_upload
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import ConfigError, Settings
from adjudicator.storage import api_jobs
from adjudicator.storage.db import transaction
from adjudicator.storage.execution import execution_status
from adjudicator.storage.continuations import load_continuation
from adjudicator.storage.checks import list_checks
from adjudicator.storage.exports import export_evidence
from adjudicator.storage.ledger import load_result
from adjudicator.storage.traces import export_trace
from adjudicator.workflows.investigation import cancel_case, review_case
from adjudicator.workflows.recovery import recover_case
from adjudicator.workflows.resume import preflight_resume


def job_view(job):
    scope = f'/api/cases/{job.case_id}'
    return ApiJobResponse(**job.model_dump(include={'job_id', 'case_id', 'run_id', 'operation',
        'status', 'created_at', 'updated_at', 'failure_code'}), status_url=f'/api/jobs/{job.job_id}',
        case_url=scope, result_url=f'{scope}/runs/{job.run_id}/result',
        workflow_mode=api_jobs.command(job).workflow_mode if job.operation == 'INVESTIGATE' else None)


def create_app(settings=None, *, index=None, client_factory=None):
    settings = settings if settings is not None else Settings()
    index = index if index is not None else load_policy(settings.policy_manifest_path)
    if client_factory is None:
        # Fake mode is a trusted server option only, never an HTTP request field.
        from adjudicator.cli import FAKE_REPLY, _live_client
        from adjudicator.llm.client import FakeModelClient, ModelReply
        if settings.app_profile == 'test':
            client_factory = lambda: FakeModelClient([ModelReply(ok=True, model_id='fake-model',
                content=FAKE_REPLY, usage={'total_tokens': 0})])
        else:
            client_factory = lambda: _live_client(settings)
    if settings.app_profile == 'test' and settings.weather_mode != 'REPLAYED':
        raise ConfigError('offline API requires replayed weather')
    runner = JobRunner(settings, index, client_factory)

    @asynccontextmanager
    async def lifespan(app):
        runner.start()
        try:
            yield
        finally:
            await run_in_threadpool(runner.stop)

    app = FastAPI(title='Adjudicator local API', version='1', lifespan=lifespan,
                  docs_url=None, redoc_url=None, debug=False)
    app.state.runner = runner
    app.add_middleware(LocalBoundary, upload_max_bytes=settings.upload_max_bytes)

    # Each request owns one connection; requests never share it. A sync yield
    # dependency and its handler can use different pool threads serially, so
    # permit that ownership transfer. The background worker has its own connection.
    def db():
        conn = sqlite3.connect(settings.sqlite_path, isolation_level=None, check_same_thread=False)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=5000')
            conn.execute('PRAGMA synchronous=FULL')
            yield conn
        finally:
            conn.close()

    DB = Annotated[sqlite3.Connection, Depends(db)]

    def scope_case(case_id, body):
        if case_id != body.case_id:
            raise NotFound('request scope does not match')

    def unused_action(conn, case_id, action_id):
        if conn.execute('SELECT 1 FROM api_jobs WHERE case_id=? AND action_id=?', (case_id, action_id)).fetchone():
            raise Conflict('action ID belongs to a queued workflow operation')

    def available():
        if runner.thread is None or not runner.thread.is_alive() or runner.stopping.is_set():
            raise ConfigError('worker unavailable')
        settings.require_live_model()
        if runner.config.limits.max_tool_attempts < 2:
            raise ConfigError('initial tool allowance is insufficient')

    fields = {name for module in (schemas, contracts) for obj in vars(module).values()
              if inspect.isclass(obj) and issubclass(obj, BaseModel) for name in obj.model_fields}
    fields.update({'body', 'path', 'query', 'case_id', 'run_id', 'job_id', 'file', 'limit', 'offset'})

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        issues = []
        for item in exc.errors()[:20]:
            location = [part if (type(part) is int and 0 <= part <= 10000)
                        or (isinstance(part, str) and part in fields) else 'field'
                        for part in item.get('loc', ())[:12]]
            kind = item.get('type')
            issues.append({'location': location, 'code': 'REQUIRED' if kind == 'missing' else
                           'UNEXPECTED_FIELD' if kind == 'extra_forbidden' else 'INVALID_VALUE'})
        return error('INVALID_INPUT', 'Check the request fields and their required formats.', 422, issues)

    @app.exception_handler(IntakeError)
    async def intake_error(request, exc):
        mapping = {'INVALID': ('INVALID_INPUT', 422), 'TOO_LARGE': ('UPLOAD_TOO_LARGE', 413),
            'UNSUPPORTED_DOCUMENT': ('UNSUPPORTED_DOCUMENT', 422), 'NOT_FOUND': ('NOT_FOUND', 404),
            'CONFLICT': ('CONFLICT', 409), 'CONFIRMATION_REQUIRED': ('CONFIRMATION_REQUIRED', 409)}
        code, status = mapping.get(exc.code, ('INVALID_INPUT', 422))
        return error(code, {'NOT_FOUND': 'The requested local resource was not found.',
            'CONFLICT': 'The action conflicts with saved state; refresh before retrying.',
            'CONFIRMATION_REQUIRED': 'Confirm the extracted invoice before starting investigation.'}.get(
                code, 'The submitted document or input could not be accepted.'), status)

    @app.exception_handler(ConfigError)
    async def config_error(request, exc):
        return error('CONFIGURATION', 'The server configuration or worker needs operator attention.', 503)

    @app.exception_handler(sqlite3.Error)
    async def db_error(request, exc):
        return error('DATABASE_UNAVAILABLE', 'Local storage is temporarily unavailable.', 503)

    @app.exception_handler(api_jobs.QueueFull)
    async def queue_full(request, exc):
        return error('QUEUE_FULL', 'The investigation queue is full; retry later.', 503)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error('NOT_FOUND' if exc.status_code == 404 else 'INVALID_INPUT',
                     'The requested route or request format is not supported.', exc.status_code)

    @app.post('/api/cases', response_model=CaseState, status_code=201)
    def submit(body: SubmitClaimRequest, conn: DB):
        if (body.claim.policy_id, body.claim.policy_version) != (index.policy_id, index.policy_version):
            raise Conflict('claim must use the verified server policy')
        return submit_claim(conn, settings.upload_root, body.claim, body.declarations)

    @app.get('/api/config')
    def public_config():
        return {'version': 'api-v1', 'policy_id': index.policy_id, 'policy_version': index.policy_version,
                'upload_max_bytes': settings.upload_max_bytes, 'weather_mode': settings.weather_mode,
                'model_id': 'fake-model' if settings.app_profile == 'test' else settings.course_llm_model,
                'offline': settings.app_profile == 'test', 'synthetic_only': True,
                'address_lookup': 'US_CENSUS' if settings.app_profile == 'live' else 'DEMO'}

    @app.post('/api/address-lookup', response_model=list[AddressMatch])
    def address_lookup(body: AddressLookupRequest):
        if settings.app_profile != 'live':
            raise NotFound('live address lookup is disabled')
        try:
            return lookup_address(body.address)
        except AddressLookupUnavailable:
            return error('ADDRESS_LOOKUP_UNAVAILABLE', 'The US address lookup is unavailable. Try again shortly.', 503)

    # Development cases prefill the browser form only; nothing is saved or run here.
    dev = load_dev_cases(index.policy_id, index.policy_version)

    def dev_case(source_case_id):
        if source_case_id not in dev:
            raise NotFound('unknown development case')
        return dev[source_case_id]

    @app.get('/api/dev-cases')
    def list_dev_cases():
        return [{'source_case_id': key, 'input_mode': case['claim']['input_mode']} for key, case in dev.items()]

    @app.get('/api/dev-cases/{source_case_id}')
    def get_dev_case(source_case_id: Id):
        return dev_public(dev_case(source_case_id))

    @app.get('/api/dev-cases/{source_case_id}/invoice.pdf')
    def get_dev_case_pdf(source_case_id: Id):
        data = dev_pdf(dev_case(source_case_id), settings.upload_max_bytes)
        if data is None:
            raise NotFound('development case has no invoice PDF')
        return Response(data, media_type='application/pdf')

    @app.post('/api/cases/{case_id}/uploads', response_model=ArtifactReference, status_code=201)
    async def upload(case_id: Id, request: Request, conn: DB):
        # Manual multipart parsing restricts both field/file count. Filename and
        # content type are never trusted as paths or PDF validation evidence.
        async with request.form(max_files=1, max_fields=0, max_part_size=settings.upload_max_bytes) as form:
            file = form.get('file')
            if len(form.multi_items()) != 1 or not isinstance(file, UploadFile):
                raise IntakeError('one PDF file field is required')
            return await run_in_threadpool(store_upload, conn, settings.upload_root, case_id,
                                           file.file, settings.upload_max_bytes)

    @app.get('/api/cases', response_model=list[CaseState])
    def cases(conn: DB, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        rows = conn.execute('SELECT case_id FROM cases ORDER BY rowid DESC LIMIT ? OFFSET ?', (limit, offset)).fetchall()
        return [load_case(conn, row[0]) for row in rows]

    @app.get('/api/cases/{case_id}', response_model=CaseDetail)
    def detail(case_id: Id, conn: DB):
        with transaction(conn):
            case = load_case(conn, case_id)
            claim = schemas.ClaimInput.model_validate_json(conn.execute(
                'SELECT claim_json FROM cases WHERE case_id=?', (case_id,)).fetchone()[0])
            invoice = None
            if case.confirmed_invoice_version is not None:
                row = conn.execute('SELECT invoice_json FROM confirmed_invoices WHERE case_id=? AND invoice_version=?',
                                   (case_id, case.confirmed_invoice_version)).fetchone()
                if row is None:
                    raise Conflict('confirmed invoice is missing')
                invoice = schemas.InvoicePayload.model_validate_json(row[0])
            return CaseDetail(state=case, claim=claim, declarations=load_declarations(conn, case_id),
                draft=load_draft(conn, case_id, case.draft_version) if case.draft_version else None,
                confirmed_invoice=invoice,
                artifact=_artifact(conn, case.artifact_id, case_id) if case.artifact_id else None)

    @app.post('/api/cases/{case_id}/confirm', response_model=CaseState)
    def confirm(case_id: Id, body: ApiConfirmationRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            unused_action(conn, case_id, body.action_id)
            return confirm_invoice(conn, body)

    @app.post('/api/cases/{case_id}/investigations', response_model=ApiJobResponse, status_code=202)
    def start(case_id: Id, body: StartInvestigationRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            prior = api_jobs.replay_job(conn, 'INVESTIGATE', body)
            if prior:
                return job_view(prior)
            available()
            case = load_case(conn, case_id)
            if case.version != body.expected_case_version:
                raise Conflict('stale case version')
            claim, _, _ = investigation_inputs(conn, case_id)
            if (claim.policy_id, claim.policy_version) != (index.policy_id, index.policy_version):
                raise Conflict('claim policy differs from server policy')
            if conn.execute('SELECT 1 FROM actions WHERE case_id=? AND action_id=?', (case_id, body.action_id)).fetchone():
                raise Conflict('action ID already used')
            job = api_jobs.insert_job(conn, 'INVESTIGATE', body, api_jobs.investigation_run_id(body), runner.config)
        runner.notify()
        return job_view(job)

    @app.get('/api/jobs/{job_id}', response_model=ApiJobResponse)
    def job_status(job_id: Id, conn: DB):
        with transaction(conn):
            return job_view(api_jobs.reconcile_finished(conn, api_jobs.load_job(conn, job_id)))

    @app.get('/api/cases/{case_id}/jobs', response_model=CaseJobPage)
    def case_jobs(case_id: Id, conn: DB, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        # A queued first run has no evidence/execution row yet. Discover its
        # receipt independently, including an active job older than this page.
        # Reconciliation proves local completion only; this read never dispatches.
        with transaction(conn):
            load_case(conn, case_id)
            active = api_jobs.active_job(conn, case_id)
            if active:
                active = api_jobs.reconcile_finished(conn, active)
                if active.status not in ('QUEUED', 'RUNNING'):
                    active = None
            rows = conn.execute('SELECT job_id FROM api_jobs WHERE case_id=? ORDER BY rowid DESC LIMIT ? OFFSET ?',
                                (case_id, limit + 1, offset)).fetchall()
            return CaseJobPage(case_id=case_id, active=job_view(active) if active else None,
                items=[job_view(api_jobs.load_job(conn, row[0])) for row in rows[:limit]],
                limit=limit, offset=offset, has_more=len(rows) > limit)

    @app.get('/api/cases/{case_id}/runs')
    def runs(case_id: Id, conn: DB, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        load_case(conn, case_id)
        rows = conn.execute('SELECT run_id,workflow_mode,result_json IS NOT NULL FROM evidence_runs '
                            'WHERE case_id=? ORDER BY rowid DESC LIMIT ? OFFSET ?', (case_id, limit, offset)).fetchall()
        return [{'run_id': row[0], 'workflow_mode': row[1], 'result_ready': bool(row[2])} for row in rows]

    def run_exists(conn, case_id, run_id):
        if not conn.execute('SELECT 1 FROM evidence_runs WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone():
            raise NotFound('run not found')

    @app.get('/api/cases/{case_id}/runs/{run_id}/status')
    def status(case_id: Id, run_id: Id, conn: DB):
        with transaction(conn):
            case = load_case(conn, case_id)
            row = conn.execute('SELECT job_id FROM api_jobs WHERE case_id=? AND run_id=? ORDER BY rowid DESC LIMIT 1',
                               (case_id, run_id)).fetchone()
            job = api_jobs.reconcile_finished(conn, api_jobs.load_job(conn, row[0])) if row else None
            execution = None
            if conn.execute('SELECT 1 FROM run_execution WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone():
                execution = execution_status(conn, case_id=case_id, run_id=run_id)
            elif job is None:
                run_exists(conn, case_id, run_id)
            return {'version': 'api-v1', 'case_id': case_id, 'run_id': run_id,
                'case_version': case.version, 'case_execution_state': case.execution_state,
                'is_current_run': case.run_id == run_id, 'job': job_view(job) if job else None,
                'execution': execution}

    @app.get('/api/cases/{case_id}/runs/{run_id}/result', response_model=InvestigationResult)
    def result(case_id: Id, run_id: Id, conn: DB):
        with transaction(conn):
            row = conn.execute('SELECT result_json FROM evidence_runs WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone()
            if row is None or row[0] is None:
                accepted = conn.execute('SELECT 1 FROM api_jobs WHERE case_id=? AND run_id=?', (case_id, run_id)).fetchone()
                if row is not None or accepted:
                    return error('RESULT_NOT_READY', 'This run has no saved review result yet.', 409)
                raise NotFound('run not found')
            return load_result(conn, case_id=case_id, run_id=run_id)

    @app.post('/api/cases/{case_id}/reviews', response_model=CaseState)
    def review(case_id: Id, body: ApiReviewRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            unused_action(conn, case_id, body.action_id)
            return review_case(conn, body)

    @app.post('/api/cases/{case_id}/resume', response_model=ApiJobResponse, status_code=202)
    def resume(case_id: Id, body: ResumeRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            prior = api_jobs.replay_job(conn, 'RESUME', body)
            if prior:
                return job_view(prior)
            plan = preflight_resume(conn, body, index=index)
            completed = isinstance(plan, InvestigationResult)
            if not completed:
                available()
            run_id = plan.run_id if completed else plan[1].child_run_id
            job = api_jobs.insert_job(conn, 'RESUME', body, run_id, runner.config, completed=completed)
        runner.notify()
        return job_view(job)

    @app.get('/api/cases/{case_id}/continuations/{review_action_id}')
    def continuation(case_id: Id, review_action_id: str, conn: DB):
        load_case(conn, case_id)
        if not conn.execute('SELECT 1 FROM continuation_requests WHERE case_id=? AND review_action_id=?',
                            (case_id, review_action_id)).fetchone():
            raise NotFound('continuation not found')
        record = load_continuation(conn, case_id=case_id, review_action_id=review_action_id)
        return record.model_dump(mode='json', exclude={'approved_budget', 'review_hash', 'resume_hash'})

    @app.get('/api/cases/{case_id}/runs/{run_id}/checks')
    def checks(case_id: Id, run_id: Id, conn: DB):
        with transaction(conn):
            run_exists(conn, case_id, run_id)
            return list_checks(conn, case_id=case_id, run_id=run_id)

    @app.post('/api/cases/{case_id}/recover', response_model=InvestigationResult)
    def recover(case_id: Id, body: RecoverRunRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            unused_action(conn, case_id, body.action_id)
            saved = recover_case(conn, case_id=case_id, run_id=body.run_id,
                expected_case_version=body.expected_case_version, recovery_id=body.action_id)
            rows = conn.execute("SELECT job_id FROM api_jobs WHERE case_id=? AND run_id=? AND status='RUNNING'",
                                (case_id, body.run_id)).fetchall()
            for row in rows:
                api_jobs.reconcile_finished(conn, api_jobs.load_job(conn, row[0]))
            return saved

    @app.post('/api/cases/{case_id}/cancel', response_model=CaseState)
    def cancel(case_id: Id, body: CancelCaseRequest, conn: DB):
        scope_case(case_id, body)
        with transaction(conn):
            saved = cancel_case(conn, case_id=case_id, expected_case_version=body.expected_case_version)
            api_jobs.cancel_jobs(conn, case_id)
            return saved

    @app.get('/api/cases/{case_id}/runs/{run_id}/exports/evidence')
    def evidence(case_id: Id, run_id: Id, conn: DB):
        with transaction(conn):
            run_exists(conn, case_id, run_id)
            return export_evidence(conn, case_id=case_id, run_id=run_id)

    @app.get('/api/cases/{case_id}/runs/{run_id}/exports/trace')
    def trace(case_id: Id, run_id: Id, conn: DB):
        with transaction(conn):
            run_exists(conn, case_id, run_id)
            return export_trace(conn, case_id=case_id, run_id=run_id)

    from adjudicator.ui.routes import install_ui
    install_ui(app)
    return app
