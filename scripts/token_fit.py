"""Measure live token use per model call on the 12 development cases (DYNAMIC mode, replayed weather).

Runs with a generous temporary budget so nothing is cut off, records every model call's reported usage,
then replays the budget arithmetic to say whether each case would have fit the configured MAX_TOKENS.
Development set only: never reads core/attack cases. Labels are compared after the run, never sent to the model.
Needs the course key in local .env (never printed). Output stays in gitignored var/.

    uv run python scripts/token_fit.py [--max-tokens 100000] [--max-seconds 600] [--cases DEV-001,DEV-003]
"""
import argparse
import io
import json
import time
from datetime import datetime
from pathlib import Path
from adjudicator.cli import _live_client
from adjudicator.contracts.schemas import ClaimInput, InvoicePayload, PDFConfirmationRequest, PolicyDeclarations
from adjudicator.ingestion.intake import confirm_invoice, load_draft, submit_claim
from adjudicator.ingestion.pdf import store_upload
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import Settings
from adjudicator.storage.checks import list_checks
from adjudicator.storage.assessments import list_assessments
from adjudicator.storage.db import connect
from adjudicator.verification.policy import SYSTEM_PROMPT as CHECKER_PROMPT
from adjudicator.workflows.baseline import SYSTEM_PROMPT as RECOMMEND_PROMPT
from adjudicator.workflows.investigation import investigate_case

ROOT = Path(__file__).parents[1]
CANDIDATE_LIMITS = (12000, 24000, 36000, 48000, 64000)  # possible MAX_TOKENS values for the team decision


class RecordingClient:
    """Pass-through to the live client that keeps per-call usage; content is not stored."""
    def __init__(self, inner, keep_content=False):
        self.inner, self.calls, self.keep_content = inner, [], keep_content

    @property
    def model_id(self):
        return self.inner.model_id

    def complete(self, system, user, *, max_output_tokens, deadline_s):
        reply = self.inner.complete(system, user, max_output_tokens=max_output_tokens, deadline_s=deadline_s)
        kind = ('checker' if system == CHECKER_PROMPT else
                'correction' if '<validation_errors>' in user else
                'recommendation' if system == RECOMMEND_PROMPT else 'other')
        usage = reply.usage if isinstance(reply.usage, dict) else {}
        details = usage.get('completion_tokens_details') or {}
        self.calls.append(dict(kind=kind, output_cap=max_output_tokens, ok=reply.ok, error_kind=reply.error_kind,
            prompt_tokens=usage.get('prompt_tokens'), completion_tokens=usage.get('completion_tokens'),
            reasoning_tokens=details.get('reasoning_tokens'), total_tokens=usage.get('total_tokens'),
            latency_ms=reply.latency_ms, model=reply.model_id,
            **({'content': reply.content} if self.keep_content else {})))  # synthetic dev replies, var/ only
        return reply


def fit(calls, target):
    """Replay RunBudget at `target`: a call dispatches only while allowance remains, its output cap shrinks to
    what is left, and reported usage above the limit stops the run. Unknown usage stops later calls."""
    used = 0
    for i, call in enumerate(calls):
        if used >= target:
            return dict(fits=False, stops_before_call=i, kind=call['kind'], reason='no allowance left', used=used)
        cap = min(call['output_cap'], target - used)
        if call['total_tokens'] is None:
            return dict(fits=False, stops_before_call=i + 1, kind=call['kind'], reason='usage unknown', used=used)
        if (call['completion_tokens'] or 0) > cap:
            return dict(fits=False, stops_before_call=i, kind=call['kind'], used=used,
                        reason=f'output cap would shrink to {cap} < {call["completion_tokens"]} used')
        used += call['total_tokens']
        if used > target:
            return dict(fits=False, stops_before_call=i + 1, kind=call['kind'], reason='reported total over limit', used=used)
    return dict(fits=True, used=used)


def submit(conn, case, settings, uploads):
    data = dict(case['claim'])
    assert data['narrative'].startswith('SYNTHETIC:')
    if data['input_mode'] == 'PDF_UPLOAD':
        artifact = store_upload(conn, uploads, case['case_id'], io.BytesIO((ROOT / case['invoice_pdf']).read_bytes()),
                                settings.upload_max_bytes)
        data['artifact_id'] = artifact.artifact_id
    claim = ClaimInput.model_validate(data)
    state = submit_claim(conn, uploads, claim, PolicyDeclarations(case_id=claim.case_id, **case['declarations']))
    if data['input_mode'] == 'PDF_UPLOAD':
        # Stands in for the human confirmation step with the labeled expected invoice.
        draft = load_draft(conn, state.case_id, state.draft_version)
        state = confirm_invoice(conn, PDFConfirmationRequest(action_id='token-fit-confirm', case_id=state.case_id,
            artifact_id=state.artifact_id, draft_version=state.draft_version, expected_case_version=state.version,
            confirmed_invoice=InvoicePayload.model_validate(case['expected_confirmed_invoice']),
            discrepancy_note=None if draft.invoice == case['expected_confirmed_invoice'] else 'token-fit: labeled invoice used'))
    return state


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--max-tokens', type=int, default=100000)
    p.add_argument('--max-seconds', type=int, default=600)
    p.add_argument('--cases', default='')
    p.add_argument('--save-replies', action='store_true', help='keep raw model replies in var/ for debugging')
    args = p.parse_args()
    settings = Settings()
    target_tokens, target_seconds = settings.max_tokens, settings.max_active_seconds
    dataset = json.loads((ROOT / 'data/cases/dev_cases.json').read_text())
    assert dataset['split'] == 'development'
    wanted = set(filter(None, args.cases.split(',')))
    cases = [c for c in dataset['cases'] if not wanted or c['case_id'] in wanted]
    index = load_policy(settings.policy_manifest_path)
    live = _live_client(settings)
    out = ROOT / 'var' / f"token-fit-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True)
    rows = []
    for case in cases:
        conn = connect(out / f"{case['case_id']}.sqlite3")
        state = submit(conn, case, settings, out / 'uploads')
        client = RecordingClient(live, args.save_replies)
        t0 = time.monotonic()
        error = None
        try:
            result = investigate_case(conn, case_id=state.case_id, run_id=f"fit-{case['case_id']}",
                expected_case_version=state.version, client_factory=lambda: client, index=index,
                workflow_mode='DYNAMIC_ADAPTIVE_WORKFLOW', weather_mode='REPLAYED',
                max_tokens=args.max_tokens, max_active_seconds=args.max_seconds,
                max_replans=settings.max_replans, max_tool_attempts=settings.max_tool_attempts)
        except Exception as exc:  # keep the failed case in the results
            result, error = None, f'{type(exc).__name__}: {exc}'[:300]
        row = dict(case_id=case['case_id'], label=case['expected_outcome'], rule_ids=case['rule_ids'],
                   wall_s=round(time.monotonic() - t0, 1), calls=client.calls, error=error,
                   fit=fit(client.calls, target_tokens),
                   fits_at={n: fit(client.calls, n)['fits'] for n in CANDIDATE_LIMITS})
        if result is not None:
            run = dict(case_id=result.case_id, run_id=result.run_id)
            row.update(outcome=result.triage_outcome, stop_reason=result.stop_reason,
                active_s=round(result.counters.active_ms / 1000, 1),
                fits_time=result.counters.active_ms <= target_seconds * 1000,
                schema_errors=[e for e in result.validation_errors if 'schema' in e],
                checker=[a.support_status.value for a in list_assessments(conn, **run) if a.method == 'COURSE_MODEL'],
                checks={r.check.name: r.check.status.value for r in list_checks(conn, **run)})
            (out / f"{case['case_id']}.result.json").write_text(result.model_dump_json(indent=1))
        rows.append(row)
        conn.close()
        print(json.dumps({k: row.get(k) for k in ('case_id', 'label', 'outcome', 'stop_reason', 'fit', 'active_s', 'error')}), flush=True)
    summary = dict(target_tokens=target_tokens, target_seconds=target_seconds, measured_with_tokens=args.max_tokens,
                   measured_with_seconds=args.max_seconds, cases=len(rows),
                   fit_cases=sum(r['fit']['fits'] for r in rows),
                   fit_cases_at={n: sum(r['fits_at'][n] for r in rows) for n in CANDIDATE_LIMITS},
                   fit_time_cases=sum(bool(r.get('fits_time')) for r in rows),
                   total_tokens=sum(c['total_tokens'] or 0 for r in rows for c in r['calls']),
                   calls=sum(len(r['calls']) for r in rows))
    (out / 'results.json').write_text(json.dumps(dict(summary=summary, rows=rows), indent=1, default=str))
    print('SUMMARY', json.dumps(summary), '\nresults:', out / 'results.json')


if __name__ == '__main__':
    main()
