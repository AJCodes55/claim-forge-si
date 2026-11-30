/* Human drafts are memory-only; saved approval and explicit dispatch stay separate. */
import {buildReview, buildResume, canReview, canResume, canRecover, allowanceReason, checkNames, decisions, outcomes, confirmationMatches} from './review-state.mjs';
const $=id=>document.getElementById(id);
const label=value=>String(value ?? 'Not recorded').replaceAll('_',' ');
function node(tag,text) { const element=document.createElement(tag); element.textContent=String(text); return element; }
export function mountReview(session) {
  let bound=null, prepared=null, stale=false, lastChecks='';
  const key=s=>`${s.case?.case_id}/${s.selection.runId}/${s.case?.version}`;
  const error=text=>{ $('review-error').textContent=text; $('review-error').hidden=!text; };
  function reset(s) {
    $('review-form').reset(); $('resume-context').value=''; $('resume-confirmed').checked=false;
    bound=key(s); stale=false; session.s.reviewDirty=false; prepared=null; error('');
  }
  function conditional() {
    const decision=$('review-decision').value;
    $('review-action-help').textContent=decision==='ACCEPT_RECOMMENDATION'
      ? 'Keep the displayed recommendation and complete this human review. This does not approve a payment or change the check results.'
      : decision==='OVERRIDE_OUTCOME' ? 'Record a different human decision with a reason. No follow-up investigation starts.'
      : decision==='REQUEST_MORE_EVIDENCE' ? 'Approve a follow-up question first, then explicitly resume to start further work within the remaining limits.'
      : 'Keep or change the recorded decision, or approve a separate follow-up. Nothing is saved until you inspect and confirm.';
    $('review-override').hidden=decision!=='OVERRIDE_OUTCOME';
    $('review-followup').hidden=decision!=='REQUEST_MORE_EVIDENCE';
    $('review-checks').hidden=$('review-plan').value!=='SELECT';
    const plan=$('review-plan').value, invoice=plan==='INVOICE';
    $('followup-scope-help').textContent=invoice
      ? 'Explain saved invoice calculations only. No model calls or policy/weather rechecks. The reason for a billed amount still requires external evidence; the original figures stay unchanged.'
      : plan==='SELECT' ? 'Select the unresolved policy or weather checks related to your question. A resumed model assessment may leave policy checks unresolved and consumes the remaining budget.'
      : plan==='CONTEXT' ? 'Requires new supporting context at resume. No new sources are fetched, but model and policy verification use the remaining budget. Context does not amend the invoice.'
      : 'Choose the subject explicitly. An invoice question will not silently select unresolved policy checks.';
    $('invoice-followup-preview').hidden=!invoice;
    $('invoice-followup-preview').textContent=(session.s.result?.arithmetic?.checks || [])
      .filter(c=>!c.within_tolerance).map(c=>`${c.check_id}: bill ${c.stated} USD; calculated ${c.expected} USD; difference ${c.difference} USD.`).join(' ');
  }
  function open(attempt) {
    prepared=attempt;
    const body=attempt.body;
    const description=attempt.kind==='review' ? `${decisions[body.decision]}${body.final_outcome ? ': '+outcomes[body.final_outcome] : ''}. Reviewer: ${body.reviewer_id}.${body.reason ? ' Reason: '+body.reason : ''}${body.followup_question ? ' Question: '+body.followup_question+' Plan: '+(body.followup_checks==null?'derive from saved checks':body.followup_checks.join(',')==='ARITHMETIC'?'invoice amounts only; saved calculation, no model/source calls':body.followup_checks.length?body.followup_checks.join(', '):'context only')+'. No work dispatches yet.' : ''}`
      : attempt.kind==='resume' ? `Start the already approved child ${session.s.continuation.child_run_id}. Original cumulative budgets apply. ${session.s.continuation.selected_checks.join(',')==='ARITHMETIC'?'Invoice amounts only: saved calculations; no model or source calls. Policy checks stay inherited; additional context does not change them.':''} New context: ${body.additional_context || '(none)'}`
      : 'Recover this interrupted execution to review without making any external calls. Usage may remain unknown.';
    $('review-action-summary').textContent=`Case ${body.case_id}, version ${body.expected_case_version}, run ${body.run_id || body.parent_run_id}. ${description}`;
    $('review-action-dialog').showModal();
  }
  function inspect(action) { try { error(''); action(); } catch (reason) { error(reason.message); } }
  $('review-form').addEventListener('submit',event=>{event.preventDefault(); inspect(()=>open(buildReview(session.s,{
    reviewer:$('review-reviewer').value,decision:$('review-decision').value,outcome:$('review-outcome').value,
    reason:$('review-reason').value,question:$('review-question').value,plan:$('review-plan').value,
    checks:[...$('review-checks').querySelectorAll('input:checked')].map(input=>input.value), confirmed:$('review-confirmed').checked,
  },session.makeId)));});
  $('resume-submit').addEventListener('click',()=>inspect(()=>open(buildResume(session.s,$('resume-context').value,$('resume-confirmed').checked,session.makeId))));
  $('recover-submit').addEventListener('click',()=>inspect(()=>{
    if(!canRecover(session.s)) throw new Error('Refresh and inspect the current expired or failed execution first.');
    open({kind:'recover',body:{case_id:session.s.case.case_id,run_id:session.s.selection.runId,
      expected_case_version:session.s.case.version,action_id:session.makeId()}});
  }));
  $('review-action-back').addEventListener('click',()=>{prepared=null;$('review-action-dialog').close();});
  $('review-action-dialog').addEventListener('cancel',()=>{prepared=null;});
  $('review-action-confirm').addEventListener('click',()=>{
    const action=prepared; prepared=null; $('review-action-dialog').close();
    if(action) session.submitPrepared(action);
  });
  $('review-discard').addEventListener('click',()=>{reset(session.s); render(session.s);});
  $('continuation-open').addEventListener('click',()=>{
    if(session.s.reviewDirty) {error('Discard the unsaved context draft before switching runs.');return;}
    session.select(session.s.continuation.child_run_id);
  });
  for(const id of ['review-form','resume-fields']) $(id).addEventListener('input',()=>{
    session.s.reviewDirty=true; error(''); conditional();
    // Editing after inspecting a draft requires inspecting it again.
    prepared=null;
    render(session.s);
  });
  // Read-only navigation preserves the case/run hash and any unsaved review draft.
  $('back-to-recommendation').addEventListener('click',()=>{
    if(!session.s.result) return;
    $('progress-result').scrollIntoView({block:'start'}); $('recommendation-title').focus();
  });
  $('review-decision').addEventListener('change',conditional);
  $('review-plan').addEventListener('change',conditional);
  function render(s) {
    $('back-to-recommendation').hidden=!s.result;
    const currentKey=key(s), priorConfirmation=prepared;
    if(bound!==currentKey) {
      if(s.reviewDirty && bound && !s.uncertain) stale=true;
      else if(!s.uncertain) reset(s);
    }
    // A refresh can replace saved state while a dialog is open. Dismiss the old
    // summary explicitly rather than leaving a confirm button with no action.
    if(priorConfirmation && !confirmationMatches(s,priorConfirmation)) {
      prepared=null; $('review-action-dialog').close();
      error('Saved state changed. The old confirmation was closed; inspect the current case and prepare the action again.');
    }
    const locked=s.loading || s.mutating || !!s.uncertain || stale;
    $('review-discard').hidden=!s.reviewDirty || !!s.uncertain || s.mutating;
    $('review-fields').disabled=locked || !canReview(s);
    $('review-form').hidden=!(s.case.execution_state==='AWAITING_REVIEW' && s.selection.runId===s.case.run_id && s.result);
    $('review-state-help').textContent=stale ? 'Saved state changed while you were editing. Discard this draft and inspect the current state before acting.'
      : s.uncertain ? 'An action response is uncertain. Use Retry the same action above; do not submit a replacement.'
      : s.selection.runId!==s.case.run_id ? 'Historical run: inspect recorded human actions; new review requires the current saved run.'
      : canReview(s) ? 'Inspect the recommendation and sources before recording your human triage decision.'
      : s.case.execution_state==='COMPLETED' ? 'Human review is completed. The original recommendation and recorded decision remain available.'
      : 'Actions depend on verified saved state. Refresh to reconnect; approval never starts a continuation automatically.';
    const reason=allowanceReason(s);
    $('review-allowance').textContent=reason || 'Expand Usage & execution details below to inspect remaining allowance. The server validates saved receipts and selected operations before work starts.';
    $('review-decision').querySelector('option[value="REQUEST_MORE_EVIDENCE"]').disabled=!!reason;
    const signature=JSON.stringify(s.checks.map(r=>[r.check.name,r.check.status]));
    if(signature!==lastChecks) {
      const selected=new Set([...$('review-checks').querySelectorAll('input:checked')].map(input=>input.value));
      $('review-checks').replaceChildren();
      for(const name of checkNames) {
        const record=s.checks.find(r=>r.check.name===name); if(!record) continue;
        const row=node('label',''); row.className='check-field';
        const input=document.createElement('input'); input.type='checkbox'; input.value=name;
        input.disabled=name==='ARITHMETIC' || record.check.status==='SATISFIED'; input.checked=!input.disabled && selected.has(name);
        row.append(input,document.createTextNode(label(name)+' / '+label(record.check.status))); $('review-checks').append(row);
      }
      lastChecks=signature;
    }
    const history=$('review-history'); history.replaceChildren();
    const actions=s.case.review_history.filter(a=>a.run_id===s.selection.runId);
    for(const action of actions) {
      const card=node('article',''); card.className='review-record';
      card.append(node('h3',decisions[action.decision] || label(action.decision)),node('p',`Reviewer ${action.reviewer_id} · ${action.submitted_at} · reviewed version ${action.expected_case_version} · ${action.action_id}`));
      if(action.final_outcome) card.append(node('p','Human outcome: '+(outcomes[action.final_outcome] || label(action.final_outcome))));
      if(action.reason) card.append(node('p','Reason: '+action.reason));
      if(action.followup_question) card.append(node('p','Requested: '+action.followup_question));
      history.append(card);
    }
    const q=s.continuation;
    $('review-plan').querySelector('option[value="INVOICE"]').disabled=s.result?.arithmetic?.status!=='MISMATCH';
    $('continuation-panel').hidden=!q;
    if(q) {
      $('resume-context').closest('label').hidden=q.selected_checks.join(',')==='ARITHMETIC';
      const terms=$('continuation-state'); terms.replaceChildren();
      for(const [name,value] of [['Status',q.status],['Approval',q.review_action_id],['Parent run',q.parent_run_id],['Child run',q.child_run_id],['Approved case version',q.approved_case_version],['Approved scope',q.selected_checks.join(',')==='ARITHMETIC'?'Invoice amounts only (saved calculation; no model/source calls)':q.selected_checks.length?q.selected_checks.map(label).join(', '):'New context only']]) {
        const item=node('div','');item.append(node('dt',name),node('dd',value));terms.append(item);
      }
      $('continuation-question').textContent=s.case.review_history.find(a=>a.action_id===q.review_action_id)?.followup_question || '';
      $('continuation-help').textContent=q.status==='QUEUED' ? (reason || (q.selected_checks.join(',')==='ARITHMETIC'?'Invoice-only approval saved. Confirm and start to record the saved calculation explanation. No model or policy/weather source calls; original amounts and policy statuses remain unchanged.':'Approval is saved. No continuation runs until you explicitly confirm and start it.'))
        : q.status==='RUNNING' ? 'The saved child was already claimed. Inspect it; never submit a replacement resume.'
        : q.status==='DONE' ? 'This approved continuation is complete. Inspect the saved child result.' : 'This approval was cancelled.';
      $('resume-fields').hidden=q.status!=='QUEUED'; $('resume-fields').disabled=locked || !canResume(s);
      $('continuation-open').hidden=q.status==='QUEUED' || s.selection.runId===q.child_run_id;
      $('continuation-open').disabled=s.mutating || !!s.uncertain;
    }
    $('recovery-panel').hidden=!canRecover(s);
    conditional();
  }
  return {render};
}
