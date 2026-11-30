import {mountReview} from '../../src/adjudicator/ui/review-view.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {canReview,canResume,canRecover,buildReview,buildResume,validContinuation,allowanceReason,confirmationMatches} from '../../src/adjudicator/ui/review-state.mjs';
import {ProgressSession,canCancel} from '../../src/adjudicator/ui/progress-state.mjs';
function ready() {
  return {healthy:true,loading:false,mutating:false,uncertain:null,active:null,
    case:{case_id:'case-001',run_id:'run-parent',version:3,execution_state:'AWAITING_REVIEW',review_history:[]},
    selection:{runId:'run-parent',jobId:'job-parent'},
    result:{case_id:'case-001',run_id:'run-parent',case_version:2,security_signals:[]},
    status:{execution:{status:'REVIEW',counters:{tokens_used:20,replans:0,tool_attempts:2,active_ms:1000},
      limits:{max_tokens:36000,max_replans:2,max_tool_attempts:8,max_active_seconds:120},
      pending_output_reservations:[],unknown_usage:false,calls:[]}},
    checks:[{check:{name:'ARITHMETIC',status:'SATISFIED'}},{check:{name:'WEATHER',status:'PENDING'}}]};
}
const form={reviewer:'synthetic-reviewer',confirmed:true,decision:'REQUEST_MORE_EVIDENCE',question:'Inspect synthetic roof evidence.',plan:'CONTEXT'};
const id=()=> 'review-action-001';
function approval() {return {version:'human-continuation-v1',case_id:'case-001',parent_run_id:'run-parent',child_run_id:'run-child',review_action_id:'review-action-001',approved_case_version:4,status:'QUEUED',selected_checks:[]};}
function queued() { const s=ready(); s.case.execution_state='INVESTIGATING';s.case.version=4;s.continuation=approval();return s; }
function liveSession(s,api) {const session=new ProgressSession({api});Object.assign(session.s,s);return session;}

test('review needs verified current saved version and confirmation; historic runs cannot mutate',()=>{
  const s=ready(); assert.equal(canReview(s),true);
  for(const patch of [{healthy:false},{loading:true},{uncertain:{kind:'review'}},{selection:{runId:'run-old'}},{case:{...s.case,version:4}},{case:{...s.case,execution_state:'COMPLETED'}}]) assert.equal(canReview({...s,...patch}),false);
  assert.throws(()=>buildReview(s,{...form,confirmed:false},id));
  assert.throws(()=>buildReview(s,{...form,reviewer:'x'},id));
});
test('review payloads have finite decision-specific fields and stable timestamp',()=>{
  const s=ready(), at='2026-11-16T12:00:00Z';
  const accept=buildReview(s,{...form,decision:'ACCEPT_RECOMMENDATION',reason:'ignored'},id,at).body;
  assert.equal(accept.submitted_at,at);assert.equal(accept.action_id,id()); assert.ok(!('final_outcome' in accept));assert.ok(!('followup_checks' in accept));assert.ok(!('reason' in accept));
  assert.throws(()=>buildReview(s,{...form,decision:'OVERRIDE_OUTCOME',outcome:'NEEDS_INFORMATION',reason:'x'},id));
  const override=buildReview(s,{...form,decision:'OVERRIDE_OUTCOME',outcome:'FLAGGED_FOR_INVESTIGATION',reason:'Synthetic arithmetic requires review.'},id).body;
  assert.equal(override.final_outcome,'FLAGGED_FOR_INVESTIGATION');assert.ok(!('followup_question' in override));
});
test('follow-up plans distinguish omitted defaults, context-only [] and unsatisfied named checks',()=>{
  const s=ready();assert.deepEqual(buildReview(s,form,id).body.followup_checks,[]);
  assert.ok(!('followup_checks' in buildReview(s,{...form,plan:'AUTO'},id).body));
  assert.deepEqual(buildReview(s,{...form,plan:'SELECT',checks:['WEATHER']},id).body.followup_checks,['WEATHER']);
  for(const checks of [[],['ARITHMETIC'],['WEATHER','WEATHER'],['UNTRUSTED_TOOL']]) assert.throws(()=>buildReview(s,{...form,plan:'SELECT',checks},id));
});
test('invoice subject creates only the explicit invoice plan, never unresolved policy defaults',()=>{
  const s=ready();s.result.arithmetic={status:'MISMATCH'};
  s.checks.push({check:{name:'POLICY_EXCLUSIONS',status:'UNRESOLVED'}});
  assert.deepEqual(buildReview(s,{...form,plan:'INVOICE',question:'Explain why six items at 92.50 are billed as 600.'},id).body.followup_checks,['ARITHMETIC']);
  assert.throws(()=>buildReview(s,{...form,plan:''},id));
  s.result.arithmetic.status='CONSISTENT';
  assert.throws(()=>buildReview(s,{...form,plan:'INVOICE'},id));
});
test('invoice-only resume accepts no new facts and retains the explicit approval',()=>{
  const s=queued();s.continuation.selected_checks=['ARITHMETIC'];
  assert.throws(()=>buildResume(s,'The contractor says a different amount.',true,id));
  const attempt=buildResume(s,'',true,id);
  assert.equal(attempt.body.review_action_id,s.continuation.review_action_id);
  assert.ok(!('additional_context' in attempt.body));
});
test('unknown usage, pending reservations, safety signals and exhausted original budgets block new work',()=>{
  for(const change of [s=>s.status.execution.unknown_usage=true,s=>s.status.execution.pending_output_reservations=[100],s=>s.result.security_signals=['synthetic signal'],s=>s.status.execution.counters.replans=2,s=>s.status.execution.counters.tokens_used=36000,s=>s.status.execution.counters.active_ms=120000,s=>s.status.execution.stop_reason='BUDGET_TOOLS_EXHAUSTED']) {
    const s=ready(); change(s); assert.ok(allowanceReason(s));assert.throws(()=>buildReview(s,form,id));
    // Ordinary human completion remains possible: safety flags do not fabricate an approval.
    assert.equal(buildReview(s,{...form,decision:'ACCEPT_RECOMMENDATION'},id).kind,'review');
  }
});
test('saved approval is lineage-bound and context-only resume requires actual new text',()=>{
  const s=queued();assert.equal(canResume(s),true); assert.equal(canCancel(s),true);
  const action={action_id:'review-action-001',run_id:'run-parent'};
  assert.equal(validContinuation(approval(),'case-001',action,'run-parent').child_run_id,'run-child');
  for(const patch of [{case_id:'foreign'},{parent_run_id:'run-foreign'},{child_run_id:'run-parent'},{selected_checks:['EXECUTE']}]) assert.throws(()=>validContinuation({...approval(),...patch},'case-001',action,'run-parent'));
  assert.throws(()=>buildResume(s,'',true,id));assert.throws(()=>buildResume(s,'New synthetic context',false,id));
  const body=buildResume(s,'New synthetic context',true,()=> 'resume-action-001').body;
  assert.equal(body.parent_run_id,'run-parent');assert.equal(body.expected_case_version,4);
  assert.ok(!('limits' in body));assert.ok(!('run_id' in body));
  s.continuation.status='RUNNING';assert.equal(canResume(s),false);
});
test('recovery gates historical, cancelled, live and missing execution state; server still owns clock',()=>{
  const s=ready();s.case.execution_state='INVESTIGATING';s.status.execution.status='ACTIVE';s.status.execution.lease_expires_at=100;
  assert.equal(canRecover(s,99),false);assert.equal(canRecover(s,100),true);
  s.status.execution.status='FAILED';assert.equal(canRecover(s,0),true);
  s.selection.runId='run-old';assert.equal(canRecover(s,1000),false);
});
test('stale review confirmation and 50-click submit burst cannot replace an original action',async()=>{
  const s=ready();const attempt=buildReview(s,{...form,decision:'ACCEPT_RECOMMENDATION'},id);
  const posts=[];const session=liveSession(s,async(path,options)=>{posts.push(structuredClone(options.body));return {case_id:'case-001'};});
  session.s.case.version=4; await session.submitPrepared(attempt);assert.equal(posts.length,0);
  session.s.case.version=3;await Promise.all(Array.from({length:50},()=>session.submitPrepared(attempt)));
  assert.equal(posts.length,1);assert.deepEqual(posts[0],attempt.body);session.dispose();
});
test('unknown review reply retry preserves the original timestamp/version even after case advances',async()=>{
  const s=ready(),attempt=buildReview(s,form,id),posts=[];
  const session=liveSession(s,async(path,options)=>{posts.push(structuredClone(options.body));if(posts.length===1)throw Object.assign(new Error('lost response'),{status:503});return {case_id:'case-001'};});
  await session.submitPrepared(attempt);assert.equal(session.s.uncertain.kind,'review');
  session.s.case.version=4;session.s.case.execution_state='INVESTIGATING';await session.retry();
  assert.deepEqual(posts[0],posts[1]);assert.equal(session.s.uncertain,null);session.dispose();
});
test('read-only reload discovers saved approval but never posts a resume',async()=>{
  const s=queued();s.case.review_history=[{action_id:'review-action-001',run_id:'run-parent',decision:'REQUEST_MORE_EVIDENCE'}];
  const posts=[];
  const session=new ProgressSession({api:async(path,options={})=>{
    if(options.method==='POST') {posts.push(path);assert.fail('reload mutated');}
    if(path.endsWith('/case-001')) return {state:s.case,claim:{case_id:'case-001'}};
    if(path.includes('/jobs?')) return {case_id:'case-001',active:null,items:[],has_more:false};
    if(path.includes('/runs?')) return [{run_id:'run-parent'}];
    if(path.endsWith('/status')) return {case_id:'case-001',run_id:'run-parent',case_version:4,case_execution_state:'INVESTIGATING',job:null,execution:{...s.status.execution,case_id:'case-001',run_id:'run-parent'}};
    if(path.endsWith('/checks')) return [];
    if(path.endsWith('/result')) return s.result;
    if(path.includes('/continuations/')) return approval();
    assert.fail(path);
  }});
  session.bind({state:s.case},{});await session.setVisible(true);
  assert.equal(session.s.continuation.child_run_id,'run-child');assert.equal(posts.length,0);assert.equal(canResume(session.s),true);session.dispose();
});


test('lost resume acknowledgement reuses approved parent/action/context after case advances',async()=>{
  const s=queued(),attempt=buildResume(s,'New synthetic observations.',true,()=> 'resume-action-001'),posts=[];
  const session=liveSession(s,async(path,options)=>{
    posts.push({path,body:structuredClone(options.body)});
    if(posts.length===1) throw Object.assign(new Error('lost response'),{status:503});
    return {case_id:'case-001',run_id:'run-child',job_id:'job-child',operation:'RESUME',status:'SUCCEEDED'};
  });
  await session.submitPrepared(attempt);assert.equal(session.s.uncertain.kind,'resume');
  session.s.case.version=6;session.s.case.run_id='run-child';session.s.case.execution_state='AWAITING_REVIEW';
  await Promise.all(Array.from({length:50},()=>session.retry()));
  assert.equal(posts.length,2);assert.deepEqual(posts[0],posts[1]);
  assert.equal(session.s.selection.runId,'run-child');assert.equal(session.s.reviewDirty,false);session.dispose();
});
test('lost recovery acknowledgement retries only the original no-call recovery request',async()=>{
  const s=ready();s.case.execution_state='FAILED';s.status.execution.status='FAILED';const posts=[];
  const attempt={kind:'recover',body:{case_id:'case-001',run_id:'run-parent',expected_case_version:3,action_id:'recover-action-001'}};
  const session=liveSession(s,async(path,options)=>{
    posts.push({path,body:structuredClone(options.body)});
    if(posts.length===1)throw Object.assign(new Error('lost response'),{status:503});
    return {case_id:'case-001',run_id:'run-parent'};
  });
  await session.submitPrepared(attempt);session.s.case.version=5;session.s.case.execution_state='AWAITING_REVIEW';await session.retry();
  assert.equal(posts.length,2);assert.deepEqual(posts[0],posts[1]);
  assert.equal(posts[0].path,'/api/cases/case-001/recover');assert.equal(session.s.uncertain,null);session.dispose();
});
test('foreign saved approval fails closed on reload without creating a continuation action',async()=>{
  const s=queued();s.continuation.approved_case_version=99;assert.equal(canResume(s),false);
  s.continuation=approval();s.selection.runId='run-old';assert.equal(canResume(s),false);
  s.selection.runId='run-parent';s.active={status:'QUEUED'};assert.equal(canResume(s),false);
  s.active=null;s.healthy=false;assert.equal(canResume(s),false);
});


test('confirmation survives read refresh but expires on case/run/version changes',()=>{
  const s=ready(),attempt=buildReview(s,form,id);
  assert.equal(confirmationMatches({...s,loading:true},attempt),true);
  for(const changed of [{...s,case:{...s.case,version:4}},{...s,case:{...s.case,case_id:'case-other'}},{...s,selection:{runId:'run-other'}}]) assert.equal(confirmationMatches(changed,attempt),false);
  const resume=buildResume(queued(),'Synthetic new observations',true,()=> 'resume-action-001');
  assert.equal(confirmationMatches(queued(),resume),true);
  assert.equal(confirmationMatches(ready(),null),false);
});


// A minimal DOM double tests renderer event/confirmation lifetime without a new
// browser-test dependency. Real layout and full flows are checked separately.
function reviewDom(t) {
  class Element {
    constructor(){this.value='';this.checked=false;this.hidden=false;this.disabled=false;this.open=false;this.children=[];this.events=new Map();}
    addEventListener(type,fn){this.events.set(type,fn);}
    fire(type){return this.events.get(type)?.({preventDefault(){}});}
    reset(){} append(...items){this.children.push(...items);} replaceChildren(...items){this.children=items;}
    querySelector(){return this.option ||= new Element();} querySelectorAll(){return [];}
    showModal(){this.open=true;} close(){this.open=false;} focus(){this.focused=true;}
  }
  const previous=globalThis.document, elements=new Map();
  const get=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  globalThis.document={getElementById:get,createElement:()=>new Element(),createTextNode:text=>text};
  t.after(()=>{if(previous===undefined)delete globalThis.document;else globalThis.document=previous;});
  return get;
}
test('draft discard appears on input and changed saved version closes the old review dialog',t=>{
  const get=reviewDom(t), s=ready();s.checks=[];let sent=0;
  const view=mountReview({s,makeId:id,submitPrepared:()=>sent++,select:()=>{}});view.render(s);
  assert.equal(get('review-discard').hidden,true);
  get('review-reviewer').value='synthetic-reviewer';get('review-form').fire('input');
  assert.equal(get('review-discard').hidden,false);
  get('review-decision').value='ACCEPT_RECOMMENDATION';get('review-confirmed').checked=true;
  get('review-form').fire('submit');assert.equal(get('review-action-dialog').open,true);
  s.case.version=4;s.case.execution_state='COMPLETED';view.render(s);
  assert.equal(get('review-action-dialog').open,false);assert.match(get('review-error').textContent,/old confirmation was closed/);
  get('review-action-confirm').fire('click');assert.equal(sent,0);
});
test('changed recovery gate dismisses its confirmation even when no editable draft exists',t=>{
  const get=reviewDom(t),s=ready();s.checks=[];s.case.execution_state='FAILED';s.status.execution.status='FAILED';
  const view=mountReview({s,makeId:id,submitPrepared:()=>assert.fail('obsolete recovery'),select:()=>{}});view.render(s);
  get('recover-submit').fire('click');assert.equal(get('review-action-dialog').open,true);assert.equal(s.reviewDirty,false);
  s.case.version=5;s.case.execution_state='AWAITING_REVIEW';s.status.execution.status='REVIEW';view.render(s);
  assert.equal(get('review-action-dialog').open,false);assert.match(get('review-error').textContent,/old confirmation was closed/);
});

test('review explains missing fields and opens a confirmation before saving',t=>{
  const get=reviewDom(t), s=ready(), sent=[];s.checks=[];
  const view=mountReview({s,makeId:id,submitPrepared:action=>sent.push(action),select:()=>{}});
  view.render(s);

  const review=get('review-form'), alert=get('review-error'), dialog=get('review-action-dialog');
  get('review-decision').value='ACCEPT_RECOMMENDATION';
  get('review-confirmed').checked=true;
  review.fire('submit');
  assert.match(alert.textContent,/Enter your name or reviewer ID/);
  assert.equal(alert.hidden,false);
  assert.equal(alert.focused,true);
  assert.equal(dialog.open,false);
  assert.equal(sent.length,0);

  get('review-reviewer').value='QA';
  get('review-confirmed').checked=false;
  review.fire('input');
  assert.equal(alert.hidden,true);
  review.fire('submit');
  assert.match(alert.textContent,/Check the box/);
  assert.equal(dialog.open,false);

  get('review-confirmed').checked=true;
  review.fire('submit');
  assert.equal(alert.hidden,true);
  assert.equal(dialog.open,true);
  assert.equal(get('review-action-title').textContent,'Confirm review decision');
  assert.equal(sent.length,0);
  get('review-action-confirm').fire('click');
  assert.equal(dialog.open,false);
  assert.equal(sent.length,1);
  assert.equal(sent[0].body.reviewer_id,'QA');
  assert.equal(sent[0].body.decision,'ACCEPT_RECOMMENDATION');
});
