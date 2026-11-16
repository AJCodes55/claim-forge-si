import test from 'node:test';
import assert from 'node:assert/strict';
import {ProgressSession, scoped, selectionFromHash, runOptions, canStart, canCancel, shouldPoll} from '../../src/adjudicator/ui/progress-state.mjs';

const config = {offline:true,model_id:'fake-model',weather_mode:'REPLAYED'};
function detail(id='case-001', state='VALIDATED', version=1) {
  return {state:{case_id:id,execution_state:state,version,run_id:null,review_history:[]},claim:{case_id:id}};
}
function error(status) { return Object.assign(new Error('synthetic transport failure'), {status}); }
function fixture({queued=false, running=false, complete=false}={}) {
  const store = {detail:detail(), jobs:[], runs:[], posts:[], gets:[], rejectStart:false, rejectCancel:false};
  const job = {job_id:'job-001',case_id:'case-001',run_id:'run-001',operation:'INVESTIGATE',status:queued?'QUEUED':'RUNNING'};
  if (queued || running || complete) store.jobs=[job];
  if (running || complete) { store.detail.state.execution_state=complete?'AWAITING_REVIEW':'INVESTIGATING';
    store.detail.state.version=complete?3:2; store.detail.state.run_id='run-001'; store.runs=[{run_id:'run-001',workflow_mode:'ONE_PASS_BASELINE'}]; }
  if (complete) job.status='SUCCEEDED';
  const api = async (path, options={}) => {
    const method=options.method || 'GET', url=new URL(path,'http://localhost');
    if (method==='POST') {
      store.posts.push({path,body:structuredClone(options.body)});
      if (path.endsWith('/investigations')) {
        if (!store.jobs.length) store.jobs=[{...job,status:'QUEUED'}];
        if (store.rejectStart) { store.rejectStart=false; throw error(503); }
        return structuredClone(store.jobs[0]);
      }
      if (path.endsWith('/cancel')) {
        store.detail.state.execution_state='CANCELLED'; store.detail.state.version=3;
        store.jobs[0].status='CANCELLED';
        if (store.rejectCancel) { store.rejectCancel=false; throw error(503); }
        return structuredClone(store.detail.state);
      }
      assert.fail('unexpected mutation '+path);
    }
    store.gets.push(path);
    if (url.pathname==='/api/cases/case-001') return structuredClone(store.detail);
    if (url.pathname.endsWith('/jobs')) return {case_id:'case-001',active:store.jobs.find(j=>['QUEUED','RUNNING'].includes(j.status)) || null,
      items:structuredClone(store.jobs),has_more:false};
    if (url.pathname.endsWith('/runs')) return structuredClone(store.runs);
    if (url.pathname.endsWith('/status')) {
      const j=store.jobs[0];
      return {case_id:'case-001',run_id:'run-001',case_version:store.detail.state.version,
        case_execution_state:store.detail.state.execution_state,job:structuredClone(j),
        execution:store.runs.length?{case_id:'case-001',run_id:'run-001',status:complete?'REVIEW':j.status==='CANCELLED'?'CANCELLED':'ACTIVE',
          stop_reason:j.status==='CANCELLED'?'USER_CANCELLED':null,counters:{tokens_used:j.status==='CANCELLED'?null:0}}:null};
    }
    if (url.pathname.endsWith('/checks')) return [{case_id:'case-001',run_id:'run-001',revision:1,check:{name:'ARITHMETIC',status:'SATISFIED',evidence_ids:['ev_arith']}}];
    if (url.pathname.endsWith('/result')) {
      if (!complete) throw error(409);
      return {case_id:'case-001',run_id:'run-001',packet_hash:'a'.repeat(64),workflow_mode:'ONE_PASS_BASELINE'};
    }
    if (url.pathname.endsWith('/exports/evidence')) return {format:'adjudicator-shared-evidence-v1',source_packet_hash:'a'.repeat(64),evidence:[]};
    if (url.pathname.endsWith('/exports/trace')) return {format:'adjudicator-shared-trace-v1'};
    assert.fail('unexpected read '+path);
  };
  const timers=new Map(); let serial=0, ids=0;
  const session=new ProgressSession({api,makeId:()=>`start-${++ids}`,schedule:(fn,delay)=>{timers.set(++serial,{fn,delay});return serial;},unschedule:id=>timers.delete(id)});
  session.bind(store.detail,config);
  return {session,store,timers,api};
}

test('bind, page load, reload and repeated refresh only read saved state', async () => {
  const {session,store}=fixture();
  assert.equal(store.gets.length,0); await session.setVisible(true);
  assert.equal(canStart(session.s),true); await session.refresh();
  session.bind(store.detail,config); await session.refresh();
  assert.equal(store.posts.length,0); session.dispose();
});
test('queued first run is discovered without an execution/history row or a duplicate start', async () => {
  const {session,store,timers}=fixture({queued:true}); await session.setVisible(true);
  assert.equal(session.s.selection.runId,'run-001'); assert.equal(session.s.status.execution,null);
  assert.equal(canStart(session.s),false); assert.equal(canCancel(session.s),true);
  assert.equal(timers.size,1); assert.equal(store.posts.length,0);
  const fresh=fixture({queued:true}); await fresh.session.setVisible(true);
  assert.equal(fresh.session.s.selection.jobId,'job-001'); assert.equal(fresh.store.posts.length,0);
  fresh.session.dispose(); session.dispose(); assert.equal(timers.size,0);
});
test('unknown start retains the exact action ID/version/body and retry recovers one receipt', async () => {
  const {session,store}=fixture(); await session.setVisible(true); store.rejectStart=true;
  await session.start('ONE_PASS_BASELINE');
  assert.equal(session.s.uncertain.kind,'start'); assert.equal(canStart(session.s),false);
  assert.equal(store.posts.length,1); assert.equal(store.jobs.length,1);
  await session.retry();
  assert.equal(session.s.uncertain,null); assert.equal(store.posts.length,2);
  assert.deepEqual(store.posts[0].body,store.posts[1].body);
  assert.equal(store.jobs.length,1); assert.equal(session.s.selection.runId,'run-001'); session.dispose();
});
test('rapid duplicate start and mode override cannot dispatch extra mutations', async () => {
  const {session,store}=fixture(); await session.setVisible(true);
  await session.start('UNTRUSTED_MODE'); assert.equal(store.posts.length,0);
  await Promise.all([session.start('ONE_PASS_BASELINE'),session.start('ONE_PASS_BASELINE')]);
  assert.equal(store.posts.length,1); assert.deepEqual(Object.keys(store.posts[0].body).sort(),
    ['action_id','case_id','expected_case_version','workflow_mode']); session.dispose();
});
test('current cancellation is version-bound; an old open dialog cannot cancel newer state', async () => {
  const {session,store}=fixture({running:true}); await session.setVisible(true);
  assert.equal(canCancel(session.s),true);
  await session.cancel({caseId:'case-001',runId:'run-001',version:1});
  assert.equal(store.posts.length,0);
  await session.cancel({caseId:'case-001',runId:'run-001',version:2});
  assert.deepEqual(store.posts[0].body,{case_id:'case-001',expected_case_version:2});
  assert.equal(session.s.case.execution_state,'CANCELLED'); assert.equal(canCancel(session.s),false);
  assert.equal(session.s.status.execution.counters.tokens_used,null); session.dispose();
});
test('lost cancellation acknowledgement retries the original version, not the newer one', async () => {
  const {session,store}=fixture({running:true}); await session.setVisible(true); store.rejectCancel=true;
  await session.cancel(); assert.equal(session.s.uncertain.kind,'cancel');
  assert.equal(session.s.case.version,3); await session.retry();
  assert.deepEqual(store.posts[0].body,store.posts[1].body);
  assert.equal(store.posts[1].body.expected_case_version,2); session.dispose();
});
test('historical selected runs cannot cancel the current run', async () => {
  const {session,store}=fixture({running:true}); await session.setVisible(true);
  session.s.selection.runId='run-historical';
  assert.equal(canCancel(session.s),false); await session.cancel(); assert.equal(store.posts.length,0); session.dispose();
});
test('terminal results stop polling and exports use only the selected scoped paths', async () => {
  const {session,store,timers}=fixture({complete:true}); await session.setVisible(true);
  assert.equal(timers.size,0); assert.equal(shouldPoll(session.s),false); assert.equal(canStart(session.s),false);
  await session.evidence(); await session.trace();
  assert.ok(store.gets.includes('/api/cases/case-001/runs/run-001/exports/evidence'));
  assert.ok(store.gets.includes('/api/cases/case-001/runs/run-001/exports/trace'));
  assert.equal(store.posts.length,0); session.dispose();
});
test('foreign scope and inconsistent hash references fail before enabling actions', async () => {
  assert.throws(()=>scoped({case_id:'foreign'},'case-001'));
  assert.throws(()=>scoped({case_id:'case-001',run_id:'foreign'},'case-001','run-001'));
  assert.throws(()=>selectionFromHash('#case=case-001&run=../../private','case-001'));
  assert.deepEqual(selectionFromHash('#case=foreign&run=run-001','case-001'),{runId:null,jobId:null});
  const {session,api}=fixture(); session.api=async(path,options)=>{
    const value=await api(path,options); if(path.endsWith('/case-001')) value.state.case_id='foreign'; return value;
  };
  await session.setVisible(true); assert.equal(session.s.healthy,false); assert.equal(canStart(session.s),false); session.dispose();
});
test('a late response after switching cases cannot replace the new case snapshot', async () => {
  let resolveOld;
  const held=new Promise(resolve=>{resolveOld=resolve;});
  const api=async(path)=>{
    if(path==='/api/cases/case-old') return held;
    const id=path.includes('case-old')?'case-old':'case-new';
    if(path.includes('/jobs?')) return {case_id:id,active:null,items:[],has_more:false};
    if(path.includes('/runs?')) return [];
    return detail(id);
  };
  const changed=[];
  const session=new ProgressSession({api,changed:s=>changed.push(s.case?.case_id)});
  session.bind(detail('case-old'),config); const old=session.setVisible(true);
  await session.bind(detail('case-new'),config); resolveOld(detail('case-old')); await old;
  assert.equal(session.s.case.case_id,'case-new'); assert.equal(session.s.healthy,true);
  assert.equal(changed.at(-1),'case-new'); session.dispose();
});
test('only one serial poll is scheduled; hidden views abort reads and backoff is bounded', async () => {
  const {session,timers}=fixture({running:true}); await session.setVisible(true);
  assert.equal(timers.size,1); await session.refresh(); assert.equal(timers.size,1);
  session.setPageVisible(false); assert.equal(timers.size,0);
  await session.setPageVisible(true); assert.equal(timers.size,1);
  session.api=async()=>{throw error(503);};
  for(let i=0;i<5;i++) await session.refresh();
  assert.equal(session.s.failures,5); assert.equal(timers.size,0);
  assert.equal(canCancel(session.s),false); session.dispose();
});
test('known interrupted receipts stop polling without automatic recovery or replay', async () => {
  const {session,store,timers}=fixture({running:true}); store.jobs[0].status='INTERRUPTED';
  await session.setVisible(true); assert.equal(shouldPoll(session.s),false);
  assert.equal(timers.size,0); assert.equal(store.posts.length,0); session.dispose();
});
test('run choices include an active queued receipt and preserve history without duplicate IDs', () => {
  const options=runOptions([{run_id:'run-old'}],[{run_id:'run-new',job_id:'job-new',status:'QUEUED'},
    {run_id:'run-old',job_id:'job-old',status:'SUCCEEDED'}],'run-selected');
  assert.deepEqual(new Set(options.map(o=>o.run_id)),new Set(['run-old','run-new','run-selected']));
});
test('a late evidence export after a run switch cannot attach to the next run', async () => {
  const {session,api}=fixture({complete:true}); await session.setVisible(true);
  let resolve;
  session.api=(path,options)=>path.endsWith('/exports/evidence')?new Promise(done=>{resolve=done;}):api(path,options);
  const old=session.evidence(); session.bind(detail('case-new'),config);
  resolve({format:'adjudicator-shared-evidence-v1',source_packet_hash:'a'.repeat(64),evidence:[]});
  assert.equal(await old,null); assert.equal(session.s.evidence,null); session.dispose();
});


test('paired bookmark references cannot select a different run even when the job is cached', async () => {
  const {session,store}=fixture({complete:true});
  session.s.selection={runId:'run-foreign',jobId:'job-001'};
  await session.setVisible(true);
  assert.equal(session.s.healthy,false); assert.equal(canCancel(session.s),false);
  assert.equal(store.gets.some(path=>path.includes('/runs/run-foreign/')),false);
  assert.equal(store.posts.length,0); session.dispose();
});

test('late mutation acknowledgement cannot attach its run to another case', async () => {
  const {session,api}=fixture(); await session.setVisible(true);
  let resolve;
  session.api=(path,options)=>options?.method==='POST'?new Promise(done=>{resolve=done;}):api(path,options);
  const pending=session.start('ONE_PASS_BASELINE');
  await session.setVisible(false); session.bind(detail('case-new'),config);
  resolve({case_id:'case-001',run_id:'run-old',job_id:'job-old',operation:'INVESTIGATE',status:'QUEUED'});
  await pending;
  assert.equal(session.s.case.case_id,'case-new'); assert.equal(session.s.selection.runId,null);
  assert.equal(session.s.mutating,false); session.dispose();
});

test('result committed between reads refreshes ACTIVE status before display', async () => {
  const {session,api}=fixture({complete:true}); let reads=0;
  session.api=async(path,options)=>{
    const value=await api(path,options);
    if(path.endsWith('/status') && ++reads===1) value.execution.status='ACTIVE';
    return value;
  };
  await session.setVisible(true);
  assert.equal(reads,2); assert.equal(session.s.status.execution.status,'REVIEW');
  assert.ok(session.s.result); session.dispose();
});

test('history pagination stays exhausted after a normal refresh', async () => {
  const {session,api}=fixture();
  session.api=async(path,options)=>{
    if(path.includes('/runs?')) {
      const offset=Number(new URL(path,'http://localhost').searchParams.get('offset'));
      return Array.from({length:offset===0?20:3},(_,i)=>({run_id:'run-history-'+(offset+i)}));
    }
    return api(path,options);
  };
  // Keep the selected run unset so this probe isolates history page boundaries.
  session.api=((read)=>async(path,options)=>path.endsWith('/runs/run-history-0/status')?
    {case_id:'case-001',run_id:'run-history-0',case_version:1,case_execution_state:'VALIDATED',job:null,execution:null}:
    path.endsWith('/checks')?[]:path.endsWith('/result')?Promise.reject(error(404)):read(path,options))(session.api);
  await session.setVisible(true); assert.equal(session.s.more,true);
  await session.refresh({older:true}); assert.equal(session.s.runs.length,23); assert.equal(session.s.more,false);
  await session.refresh(); assert.equal(session.s.more,false); session.dispose();
});

test('unverified evidence hashes and trace formats never become exportable', async () => {
  const {session,api}=fixture({complete:true}); await session.setVisible(true);
  session.api=async(path,options)=>{
    const value=await api(path,options);
    if(path.endsWith('/exports/evidence')) value.source_packet_hash='b'.repeat(64);
    if(path.endsWith('/exports/trace')) value.format='raw-private-journal';
    return value;
  };
  await assert.rejects(session.evidence(),/does not match/);
  assert.equal(session.s.evidence,null); await assert.rejects(session.trace(),/Invalid saved trace/);
  session.dispose();
});


test('50-click bursts across lost start and cancel acknowledgements keep one request identity', async () => {
  const {session,store}=fixture(); await session.setVisible(true); store.rejectStart=true;
  await Promise.all(Array.from({length:50},()=>session.start('ONE_PASS_BASELINE')));
  assert.equal(store.posts.length,1); assert.equal(store.jobs.length,1);
  await Promise.all(Array.from({length:50},()=>session.retry()));
  assert.equal(store.posts.length,2); assert.deepEqual(store.posts[0].body,store.posts[1].body);
  store.rejectCancel=true;
  await Promise.all(Array.from({length:50},()=>session.cancel()));
  assert.equal(store.posts.length,3); assert.equal(session.s.uncertain.kind,'cancel');
  await Promise.all(Array.from({length:50},()=>session.retry()));
  assert.equal(store.posts.length,4); assert.deepEqual(store.posts[2].body,store.posts[3].body);
  assert.equal(store.jobs.length,1); assert.equal(store.jobs[0].status,'CANCELLED');
  assert.equal(session.s.uncertain,null); session.dispose();
});

test('30 obsolete case reads resolving or failing in reverse order cannot replace the final case', async () => {
  const held=[], completions=[];
  const session=new ProgressSession({api:async path=>{
    const id=path.split('/')[3].split('?')[0];
    if(path.includes('/jobs?')) return {case_id:id,items:[],active:null,has_more:false};
    if(path.includes('/runs?')) return [];
    if(id==='case-final') return detail(id);
    return new Promise((resolve,reject)=>held.push({id,resolve,reject}));
  }});
  session.bind(detail('case-old-0'),config);
  completions.push(session.setVisible(true));
  for(let i=1;i<30;i++) completions.push(session.bind(detail('case-old-'+i),config));
  await session.bind(detail('case-final'),config);
  for(const [i,pending] of held.reverse().entries()) {
    if(i%2) pending.reject(error(503)); else pending.resolve(detail(pending.id));
  }
  await Promise.all(completions);
  assert.equal(session.s.case.case_id,'case-final'); assert.equal(session.s.healthy,true);
  assert.equal(session.s.error,null); assert.equal(session.s.loading,false);
  assert.equal(canStart(session.s),true); session.dispose();
});
