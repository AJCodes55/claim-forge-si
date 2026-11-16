/* Saved-run state machine. Reads never dispatch; mutation retries keep their identity. */
import {idPattern} from './intake.mjs';
import {canReview, canResume, canRecover, validContinuation, confirmationMatches} from './review-state.mjs';

export const modes = {
  ONE_PASS_BASELINE:'One-pass baseline', FIXED_SEQUENCE_CONTROL:'Fixed-sequence control',
  DYNAMIC_ADAPTIVE_WORKFLOW:'Bounded dynamic workflow',
};
export const activeJob = job => !!job && ['QUEUED','RUNNING'].includes(job.status);
export function scoped(value, caseId, runId = null) {
  if (!value || value.case_id !== caseId || (runId !== null && value.run_id !== runId)) {
    throw new Error('Saved response scope does not match the selected case/run.');
  }
  return value;
}
export function selectionFromHash(hash, caseId) {
  const params = new URLSearchParams(hash.replace(/^#/, ''));
  if (params.get('case') !== caseId) return {runId:null, jobId:null};
  const runId = params.get('run'), jobId = params.get('job');
  if ((runId && !idPattern.test(runId)) || (jobId && !idPattern.test(jobId))) throw new Error('Invalid saved run reference.');
  return {runId:runId || null, jobId:jobId || null};
}
export function runOptions(runs, jobs, current) {
  const result = new Map();
  for (const run of runs) {
    if (!idPattern.test(run.run_id)) throw new Error('Invalid stored run reference.');
    result.set(run.run_id, {...run, job:null});
  }
  for (const job of [...jobs].reverse()) {
    if (!idPattern.test(job.run_id) || !idPattern.test(job.job_id)) throw new Error('Invalid stored job reference.');
    result.set(job.run_id, {...result.get(job.run_id), run_id:job.run_id,
      workflow_mode:result.get(job.run_id)?.workflow_mode || job.workflow_mode, job});
  }
  if (current && !result.has(current)) result.set(current, {run_id:current, job:null});
  return [...result.values()];
}
export function currentSelection(s) {
  return !!s.selection.runId && (s.selection.runId === s.case?.run_id
    || s.selection.runId === s.active?.run_id);
}
export function canStart(s) {
  return s.healthy && !s.loading && !s.mutating && !s.uncertain && !activeJob(s.active)
    && s.case?.execution_state === 'VALIDATED';
}
export function canCancel(s) {
  if (!s.healthy || s.loading || s.mutating || s.uncertain || !currentSelection(s)) return false;
  return (s.case.execution_state==='INVESTIGATING' && s.continuation?.status==='QUEUED'
      && s.continuation.parent_run_id===s.selection.runId && s.case.run_id===s.selection.runId)
    || (activeJob(s.active) && s.active.run_id === s.selection.runId)
    || (s.case.execution_state === 'INVESTIGATING' && s.status?.execution?.status === 'ACTIVE'
        && s.case.run_id === s.selection.runId);
}
export function shouldPoll(s) {
  if (!s.visible || !s.pageVisible || s.failures >= 5 || s.mutating || s.uncertain) return false;
  if (activeJob(s.active)) return true;
  if (s.status?.job && !activeJob(s.status.job)) return false;
  return s.case?.execution_state === 'INVESTIGATING' && (!s.status
    || (s.selection.runId === s.case.run_id && s.status.execution?.status === 'ACTIVE'));
}

export class ProgressSession {
  constructor({api, changed = () => {}, caseChanged = () => {}, busyChanged = () => {},
    selected = () => {}, makeId = () => 'action-' + crypto.randomUUID(),
    schedule = (fn, delay) => setTimeout(fn, delay), unschedule = timer => clearTimeout(timer)}) {
    Object.assign(this, {api, changed, caseChanged, busyChanged, selected, makeId, schedule, unschedule});
    this.generation = 0; this.timer = null; this.reader = null;
    this.s = {visible:false, pageVisible:true, case:null, config:null, selection:{runId:null, jobId:null},
      active:null, jobs:[], runs:[], status:null, checks:[], result:null, evidence:null, continuation:null, reviewDirty:false,
      loading:false, mutating:false, uncertain:null, healthy:false, error:null, notice:'', failures:0,
      more:false, historyOffset:0};
  }
  emit() { this.changed(this.s); }
  stopReads() {
    if (this.timer !== null) this.unschedule(this.timer);
    this.timer = null; this.reader?.abort(); this.reader = null;
  }
  bind(detail, config, selection = {runId:null, jobId:null}) {
    this.stopReads(); this.generation++; this.busyChanged(false);
    const {visible, pageVisible} = this.s;
    this.s = {...this.s, visible, pageVisible, case:detail?.state || null, config, selection,
      active:null, jobs:[], runs:[], status:null, checks:[], result:null, evidence:null, continuation:null, reviewDirty:false,
      loading:false, mutating:false, uncertain:null, healthy:false, error:null, notice:'', failures:0,
      more:false, historyOffset:0};
    this.emit();
    if (visible && detail) return this.refresh();
  }
  dispose() { this.stopReads(); this.generation++; this.s.visible = false; }
  setVisible(value) {
    this.s.visible = value;
    if (!value) { this.stopReads(); this.s.loading = false; this.emit(); return; }
    return this.refresh();
  }
  setPageVisible(value) {
    this.s.pageVisible = value;
    if (!value) { this.stopReads(); this.s.loading = false; return; }
    if (this.s.visible) return this.refresh();
  }
  select(runId) {
    if (this.s.mutating || this.s.uncertain || !idPattern.test(runId)) return;
    this.stopReads(); this.generation++;
    this.s.selection = {runId, jobId:null}; this.s.loading = false;
    this.s.status = null; this.s.result = null; this.s.evidence = null; this.s.checks = []; this.s.continuation = null;
    this.s.error = null; this.s.failures = 0; this.s.healthy = false;
    this.selected(this.s.selection); this.emit(); return this.refresh();
  }
  planPoll() {
    if (this.timer !== null) this.unschedule(this.timer);
    this.timer = null;
    if (shouldPoll(this.s)) {
      const delay = Math.min(30000, 1500 * 2 ** this.s.failures);
      this.timer = this.schedule(() => { this.timer = null; this.refresh(); }, delay);
    }
  }
  async refresh({older = false, manual = false} = {}) {
    if (!this.s.case || !this.s.visible || !this.s.pageVisible || this.s.loading || this.s.mutating) return;
    this.stopReads();
    const generation = this.generation, caseId = this.s.case.case_id;
    const reader = new AbortController(); this.reader = reader;
    const valid = () => generation === this.generation && !reader.signal.aborted;
    const base = '/api/cases/' + encodeURIComponent(caseId);
    const get = path => this.api(path, {signal:reader.signal});
    const offset = older ? this.s.historyOffset + 20 : 0;
    if (manual) this.s.failures = 0;
    this.s.loading = true; this.emit();
    try {
      let [detail, page, runs] = await Promise.all([get(base), get(`${base}/jobs?limit=20&offset=${offset}`),
        get(`${base}/runs?limit=20&offset=${offset}`)]);
      if (!valid()) return;
      scoped(detail.state, caseId); scoped(detail.claim, caseId); scoped(page, caseId);
      for (const job of [...page.items, ...(page.active ? [page.active] : [])]) scoped(job, caseId);
      let jobs = [...new Map([...this.s.jobs, ...page.items].map(job => [job.job_id, job])).values()];
      if (page.active) jobs = [page.active, ...jobs.filter(job => job.job_id !== page.active.job_id)];
      runs = [...new Map([...this.s.runs, ...runs].map(run => [run.run_id, run])).values()];
      const options = runOptions(runs, jobs, detail.state.run_id);
      let {runId, jobId} = this.s.selection;
      if (jobId) {
        const existing = jobs.find(job => job.job_id === jobId);
        const job = existing || scoped(await get('/api/jobs/' + encodeURIComponent(jobId)), caseId);
        if (!valid()) return;
        if (runId && job.run_id !== runId) throw new Error('Saved run/job references disagree.');
        runId ||= job.run_id;
        if (!existing) jobs.unshift(job);
      }
      runId ||= page.active?.run_id || detail.state.run_id || page.items[0]?.run_id || runs[0]?.run_id || null;
      if (runId && !idPattern.test(runId)) throw new Error('Invalid selected run.');
      const chosenJob = jobs.find(job => job.run_id === runId && (!jobId || job.job_id === jobId));
      jobId = chosenJob?.job_id || null;
      let status = null, checks = [], result = null;
      if (runId) {
        const runBase = `${base}/runs/${encodeURIComponent(runId)}`;
        status = scoped(await get(runBase + '/status'), caseId, runId);
        if (!valid()) return;
        if (status.execution) scoped(status.execution, caseId, runId);
        if (status.job) scoped(status.job, caseId, runId);
        if (status.execution || !status.job || status.job.status === 'SUCCEEDED') {
          checks = await get(runBase + '/checks');
          for (const check of checks) scoped(check, caseId, runId);
        }
        try { result = scoped(await get(runBase + '/result'), caseId, runId); }
        catch (error) { if (error.status !== 409 && error.status !== 404) throw error; }
        if (!valid()) return;
        // A review result can commit between the status and result reads.
        // Re-read that run's state rather than showing ACTIVE with a final result.
        if (result && status.execution?.status === 'ACTIVE') status = scoped(await get(runBase + '/status'), caseId, runId);
        if (status.case_version !== detail.state.version || status.case_execution_state !== detail.state.execution_state) {
          detail = await get(base); scoped(detail.state, caseId); scoped(detail.claim, caseId);
        }
      }
      let continuation = null;
      // Human approval is saved independently of dispatch. Reload only its finite
      // lineage projection, including when the selected run is its saved child.
      const approval = [...(detail.state.review_history || [])].reverse().find(action =>
        action.decision === 'REQUEST_MORE_EVIDENCE' && (action.run_id === runId || detail.state.run_id === runId));
      if (approval && runId) {
        continuation = validContinuation(await get(`${base}/continuations/${encodeURIComponent(approval.action_id)}`), caseId, approval, runId);
      }
      if (!valid()) return;
      // Do not carry terminal-job states backward from an earlier jobs read.
      if (status?.job) jobs = [status.job, ...jobs.filter(job => job.job_id !== status.job.job_id)];
      let active = page.active;
      if (active && status?.job?.job_id === active.job_id) active = activeJob(status.job) ? status.job : null;
      Object.assign(this.s, {case:detail.state, active, jobs, runs, status, checks, result, continuation,
        selection:{runId, jobId:status?.job?.job_id || jobId}, healthy:true, error:null, failures:0,
        historyOffset:older ? offset : this.s.historyOffset,
        more:older ? page.has_more || runs.length >= offset + 20
          : this.s.historyOffset ? this.s.more : page.has_more || options.length >= 20});
      if (this.s.evidence && this.s.evidence.source_packet_hash !== result?.packet_hash) this.s.evidence = null;
      this.caseChanged(detail); this.selected(this.s.selection);
    } catch (error) {
      if (valid()) { this.s.error = 'Updates could not be verified. The last saved snapshot is shown; refresh before acting.';
        this.s.healthy = false; this.s.failures++; }
    } finally {
      if (valid()) { this.s.loading = false; this.reader = null; this.emit(); this.planPoll(); }
    }
  }
  async start(mode) {
    if (!canStart(this.s) || !Object.hasOwn(modes, mode)) return;
    const body = {case_id:this.s.case.case_id, action_id:this.makeId(),
      expected_case_version:this.s.case.version, workflow_mode:mode};
    return this.sendMutation({kind:'start', body});
  }
  async cancel(expected = null) {
    if (expected && (expected.caseId !== this.s.case?.case_id || expected.runId !== this.s.selection.runId
        || expected.version !== this.s.case.version)) {
      this.s.notice = 'Saved state changed while cancellation was open. Inspect the current run before cancelling.';
      this.emit(); return;
    }
    if (!canCancel(this.s)) return;
    return this.sendMutation({kind:'cancel', body:{case_id:this.s.case.case_id, expected_case_version:this.s.case.version}});
  }
  async submitPrepared(attempt) {
    const {kind,body}=attempt;
    const allowed=kind==='review' ? canReview(this.s) : kind==='resume' ? canResume(this.s) : kind==='recover' ? canRecover(this.s) : false;
    if (!allowed || !confirmationMatches(this.s, attempt)) {
      this.s.notice='The saved state changed while confirmation was open. Refresh and inspect it before acting.';
      this.emit(); return;
    }
    return this.sendMutation(structuredClone(attempt));
  }
  retry() {
    if (!this.s.uncertain || this.s.mutating) return;
    return this.sendMutation(this.s.uncertain);
  }
  async sendMutation(attempt) {
    const generation = this.generation, caseId = this.s.case.case_id;
    if (attempt.body.case_id !== caseId) return;
    this.stopReads(); this.s.loading = false; this.s.mutating = true; this.s.error = null;
    this.busyChanged(true); this.emit();
    try {
      const endpoints={start:'investigations',cancel:'cancel',review:'reviews',resume:'resume',recover:'recover'};
      const path = `/api/cases/${encodeURIComponent(caseId)}/${endpoints[attempt.kind]}`;
      const value = await this.api(path, {method:'POST', body:attempt.body});
      if (generation !== this.generation) return;
      scoped(value, caseId);
      if (['start','resume'].includes(attempt.kind)) {
        if (!idPattern.test(value.run_id) || !idPattern.test(value.job_id) || value.operation !== (attempt.kind==='resume' ? 'RESUME' : 'INVESTIGATE')) throw new Error('Invalid start receipt.');
        this.s.selection = {runId:value.run_id, jobId:value.job_id};
        this.s.active = activeJob(value) ? value : null;
        this.s.status = null; this.s.result = null; this.s.evidence = null; this.s.checks = []; this.s.continuation = null;
        this.s.notice = attempt.kind==='resume' ? 'Approved continuation request saved. Original cumulative limits remain in force.' : 'Investigation request saved. A workflow result still requires human review.';
        this.selected(this.s.selection);
      } else if (attempt.kind==='review') {
        this.s.reviewDirty=false;
        this.s.notice=attempt.body.decision==='REQUEST_MORE_EVIDENCE' ? 'Evidence request approved and saved. No continuation was dispatched; inspect its saved plan and explicitly resume.' : 'Human review saved. The original workflow recommendation remains unchanged.';
      } else if (attempt.kind==='recover') {
        scoped(value,caseId,attempt.body.run_id);
        this.s.notice='Interrupted work recovered to human review without replaying calls. Usage uncertainty and original limits are preserved.';
      } else this.s.notice = 'Cancellation saved. In-flight usage may remain unknown; saved evidence is retained.';
      this.s.reviewDirty = false;
      this.s.uncertain = null;
    } catch (error) {
      if (generation !== this.generation) return;
      this.s.healthy = false;
      if (![400, 403, 404, 409, 415, 422].includes(error.status)) {
        this.s.uncertain = attempt;
        this.s.error = 'The response is uncertain. Retry the same saved action; do not start another request.';
      } else {
        this.s.uncertain = null;
        this.s.notice = 'The action was rejected by saved-state or configuration checks. Refresh and inspect the current state.';
        this.s.error = this.s.notice;
      }
    } finally {
      if (generation === this.generation) {
        this.s.mutating = false; this.busyChanged(false); this.emit();
        // Reconcile read-only state, never infer that a failed response authorizes
        // another mutation. The uncertain request itself remains retained.
        await this.refresh();
      }
    }
  }
  async evidence() {
    const {runId} = this.s.selection;
    if (!this.s.result || !runId || this.s.loading || this.s.mutating) return null;
    const generation = this.generation;
    const value = await this.api(`/api/cases/${encodeURIComponent(this.s.case.case_id)}/runs/${encodeURIComponent(runId)}/exports/evidence`);
    if (generation !== this.generation || runId !== this.s.selection.runId) return null;
    if (value.format !== 'adjudicator-shared-evidence-v1' || value.source_packet_hash !== this.s.result.packet_hash || !Array.isArray(value.evidence)) throw new Error('Evidence view does not match the saved result.');
    this.s.evidence = value; this.emit(); return value;
  }
  async trace() {
    const {runId} = this.s.selection;
    if (!this.s.result || !runId || this.s.mutating) return null;
    const generation = this.generation;
    const value = await this.api(`/api/cases/${encodeURIComponent(this.s.case.case_id)}/runs/${encodeURIComponent(runId)}/exports/trace`);
    if (generation !== this.generation || runId !== this.s.selection.runId) return null;
    if (value.format !== 'adjudicator-shared-trace-v1') throw new Error('Invalid saved trace projection.');
    return value;
  }
}
