/* Human actions bind to saved state; these client gates never replace server preflight. */
import {idPattern} from './intake.mjs';
export const decisions = {ACCEPT_RECOMMENDATION:'Accept recommendation', OVERRIDE_OUTCOME:'Override triage outcome', REQUEST_MORE_EVIDENCE:'Request more evidence'};
export const outcomes = {READY_FOR_REVIEW:'Ready for human review', NEEDS_INFORMATION:'Needs information', FLAGGED_FOR_INVESTIGATION:'Flagged for investigation'};
export const checkNames = ['ARITHMETIC','WEATHER','POLICY_COVERAGE','POLICY_EXCLUSIONS','POLICY_DEDUCTIBLE','POLICY_PERIOD'];
const active = job => job && ['QUEUED','RUNNING'].includes(job.status);
const idle = s => s.healthy && !s.loading && !s.mutating && !s.uncertain;
// A confirmation describes one immutable saved gate. Loading/polling alone does
// not invalidate it; a different case, run or lifecycle version does.
export function confirmationMatches(s, attempt) {
  return !!attempt && attempt.body.case_id===s.case?.case_id
    && attempt.body.expected_case_version===s.case.version
    && (attempt.body.run_id || attempt.body.parent_run_id)===s.selection.runId;
}
export function canReview(s) {
  return idle(s) && !active(s.active) && s.case?.execution_state === 'AWAITING_REVIEW'
    && s.selection.runId === s.case.run_id && s.result?.run_id === s.case.run_id
    && s.result?.case_version === s.case.version - 1;
}
export function allowanceReason(s) {
  const e=s.status?.execution, c=e?.counters, l=e?.limits;
  if (!e || e.status!=='REVIEW' || !c || !l) return 'Original durable allowance is unavailable; automatic continuation is not offered.';
  if (e.unknown_usage || c.tokens_used == null || e.pending_output_reservations?.length
      || e.calls?.some(call=>call.status==='PENDING')) return 'Usage is uncertain or calls remain pending; further investigation is blocked.';
  if (s.result?.security_signals?.length) return 'Security review signals block additional automated work.';
  if (e.stop_reason && e.stop_reason!=='RECOVERY_REVIEW_REQUIRED') return 'The original execution stopped at a limit or safety boundary.';
  if (c.replans>=l.max_replans || c.tool_attempts>l.max_tool_attempts || c.tokens_used>=l.max_tokens
      || c.active_ms>=l.max_active_seconds*1000) return 'The original remaining allowance does not permit continuation.';
  return null;
}
export function canResume(s) {
  const q=s.continuation;
  return idle(s) && !active(s.active) && !allowanceReason(s) && q?.status==='QUEUED'
    && s.case?.execution_state==='INVESTIGATING' && q.parent_run_id===s.case.run_id
    && s.selection.runId===q.parent_run_id && q.approved_case_version===s.case.version;
}
export function canRecover(s, now=Date.now()/1000) {
  const e=s.status?.execution;
  return idle(s) && ['INVESTIGATING','FAILED'].includes(s.case?.execution_state)
    && s.selection.runId===s.case.run_id && !!e && (e.status==='FAILED'
      || (e.status==='ACTIVE' && Number.isFinite(e.lease_expires_at) && now>=e.lease_expires_at));
}
export function validContinuation(value, caseId, action, runId) {
  if (!value || value.version!=='human-continuation-v1' || value.case_id!==caseId
      || value.review_action_id!==action.action_id || value.parent_run_id!==action.run_id
      || !idPattern.test(value.child_run_id) || value.child_run_id===value.parent_run_id
      || ![value.parent_run_id,value.child_run_id].includes(runId)
      || !['QUEUED','RUNNING','DONE','CANCELLED'].includes(value.status)
      || !Array.isArray(value.selected_checks) || value.selected_checks.some(name=>!checkNames.includes(name))) {
    throw new Error('Saved continuation lineage does not match the selected run.');
  }
  return value;
}
export function buildReview(s, form, makeId, timestamp=new Date().toISOString()) {
  if (!canReview(s)) throw new Error('Refresh the current saved review gate before acting.');
  const reviewer=String(form.reviewer || '').trim();
  if (reviewer.length<2 || reviewer.length>64) throw new Error('Enter your name or reviewer ID (2–64 characters).');
  if (!form.confirmed) throw new Error('Check the box to confirm you reviewed the evidence.');
  if (!Object.hasOwn(decisions,form.decision)) throw new Error('Choose a supported review decision.');
  const body={action_id:makeId(),case_id:s.case.case_id,run_id:s.case.run_id,
    expected_case_version:s.case.version,reviewer_id:reviewer,decision:form.decision,submitted_at:timestamp};
  if (form.decision==='OVERRIDE_OUTCOME') {
    if (!Object.hasOwn(outcomes,form.outcome) || !form.reason || form.reason.trim().length<5 || form.reason.length>1000) throw new Error('An override needs an outcome and a reason of 5–1,000 characters.');
    body.final_outcome=form.outcome; body.reason=form.reason.trim();
  }
  if (form.decision==='REQUEST_MORE_EVIDENCE') {
    const blocked=allowanceReason(s); if (blocked) throw new Error(blocked);
    if (!form.question?.trim() || form.question.length>500) throw new Error('Enter a follow-up question of 1–500 characters.');
    body.followup_question=form.question.trim();
    if (form.plan==='INVOICE') {
      if (s.result.arithmetic?.status!=='MISMATCH') throw new Error('Invoice clarification requires a saved arithmetic mismatch.');
      body.followup_checks=['ARITHMETIC'];
    } else if (form.plan==='CONTEXT') body.followup_checks=[];
    else if (form.plan==='SELECT') {
      if (!form.checks?.length || new Set(form.checks).size!==form.checks.length || form.checks.some(name=>!checkNames.includes(name)
          || !s.checks.some(r=>r.check.name===name && r.check.status!=='SATISFIED'))) throw new Error('Select distinct, currently unsatisfied checks.');
      body.followup_checks=[...form.checks];
    } else if (form.plan!=='AUTO') throw new Error('Choose a bounded follow-up plan.');
  }
  return {kind:'review',body};
}
export function buildResume(s, context, confirmed, makeId) {
  if (!canResume(s) || !confirmed) throw new Error('Inspect the saved approval and explicitly confirm continuation.');
  const text=String(context || '');
  if (s.continuation.selected_checks.join(',')==='ARITHMETIC' && text.trim()) throw new Error('Invoice-only explanation uses saved amounts. Choose context reassessment to introduce new evidence.');
  if (text.length>2000 || (text && !text.trim()) || (!s.continuation.selected_checks.length && !text.trim())) throw new Error('Context-only continuation requires new context; use at most 2,000 characters.');
  return {kind:'resume',body:{action_id:makeId(),case_id:s.case.case_id,parent_run_id:s.continuation.parent_run_id,
    review_action_id:s.continuation.review_action_id,expected_case_version:s.case.version,
    ...(text ? {additional_context:text.trim()} : {})}};
}
