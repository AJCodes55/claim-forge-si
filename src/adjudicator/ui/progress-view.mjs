import {mountReview} from './review-view.mjs';
import {ProgressSession, modes, runOptions, currentSelection, canStart, canCancel, shouldPoll} from './progress-state.mjs';

const $ = id => document.getElementById(id);
const label = value => value == null ? 'Not recorded' : String(value).replaceAll('_', ' ');
const scalar = value => value == null ? 'Unknown' : String(value);
const money = value => value == null ? 'Unknown' : String(value) + ' USD';
const activeJobForView = s => ['QUEUED','RUNNING'].includes(s.status?.job?.status);
const outcomes = {READY_FOR_REVIEW:'Ready for human review', NEEDS_INFORMATION:'Needs information',
  FLAGGED_FOR_INVESTIGATION:'Flagged for investigation'};
const checkNames = {ARITHMETIC:'Invoice arithmetic', WEATHER:'Weather context', POLICY_COVERAGE:'Policy coverage',
  POLICY_EXCLUSIONS:'Policy exclusions', POLICY_DEDUCTIBLE:'Deductible', POLICY_PERIOD:'Policy dates'};
function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = String(text);
  if (className) element.className = className;
  return element;
}
function terms(target, values) {
  target.replaceChildren();
  for (const [name, value] of values) {
    const item = node('div'); item.append(node('dt', name), node('dd', value)); target.append(item);
  }
}
function list(target, title, values) {
  if (!values?.length) return;
  target.append(node('h3', title));
  const ul = node('ul'); for (const value of values) ul.append(node('li', value)); target.append(ul);
}
function table(headings, rows) {
  const wrap = node('div', null, 'data-table-wrap'), grid = node('table', null, 'data-table');
  const head = node('thead'), tr = node('tr');
  for (const text of headings) { const th = node('th', text); th.scope = 'col'; tr.append(th); }
  head.append(tr); grid.append(head); const body = node('tbody');
  for (const row of rows) { const line = node('tr'); for (const value of row) line.append(node('td', value)); body.append(line); }
  grid.append(body); wrap.append(grid); return wrap;
}
function stateTag(status) {
  return node('span', label(status), 'status-label ' + (status === 'SATISFIED' ? 'good'
    : ['FAILED','MISMATCH','CANCELLED'].includes(status) ? 'problem' : status === 'UNRESOLVED' ? 'warning' : ''));
}
function download(value, filename) {
  const blob = new Blob([JSON.stringify(value, null, 2)], {type:'application/json'});
  const url = URL.createObjectURL(blob), anchor = node('a');
  anchor.href = url; anchor.download = filename;
  document.body.append(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function mountInvestigation(callbacks) {
  let exportBusy = false, optionSignature = '', sourceView = null, cancelTarget = null;
  const session = new ProgressSession({...callbacks, changed:render});
  session.s.pageVisible = !document.hidden;
  const review = mountReview(session);
  function sourceButton(id) {
    const button = node('button', 'Source: ' + id, 'source-button'); button.type = 'button';
    button.addEventListener('click', () => loadSources(id)); return button;
  }
  function render(s) {
    if (!s.case) return;
    review.render(s);
    $('investigation-summary').textContent = s.error ? 'Refresh to verify the saved status.'
      : s.result && !currentSelection(s) ? 'Viewing a previous run.'
      : !s.result && activeJobForView(s) ? 'Checking claim…' : '';
    $('progress-error').hidden = !s.error; $('progress-error').textContent = s.error || '';
    $('progress-notice').hidden = !s.notice; $('progress-notice').textContent = s.notice || '';
    $('progress-uncertain').hidden = !s.uncertain;
    const retryNames={cancel:'cancellation',start:'start request',review:'human review',resume:'continuation request',recover:'recovery'};
    $('progress-retry').textContent = 'Retry the same ' + (retryNames[s.uncertain?.kind] || 'saved action');
    $('progress-retry').disabled = s.mutating;
    $('start-investigation').disabled = !canStart(s);
    $('start-investigation').textContent = s.mutating && !s.selection.runId ? 'Starting the checks…' : 'Check claim →';
    $('workflow-mode').disabled = !canStart(s);
    $('start-investigation').closest('.start-controls').hidden = !!s.selection.runId && !canStart(s);
    $('progress-start-help').hidden = !!s.selection.runId && !canStart(s);
    const savedMode = s.result?.workflow_mode || s.runs.find(run => run.run_id === s.selection.runId)?.workflow_mode
      || s.status?.job?.workflow_mode || s.jobs.find(job => job.run_id === s.selection.runId)?.workflow_mode;
    if (!canStart(s) && savedMode && Object.hasOwn(modes, savedMode)) $('workflow-mode').value = savedMode;
    $('progress-start-help').textContent = s.case.execution_state === 'AWAITING_INPUT_CONFIRMATION'
      ? 'Confirm the invoice in Your claim before starting.' : '';
    $('progress-refresh').disabled = s.loading || s.mutating;
    const options = runOptions(s.runs, s.jobs, s.selection.runId);
    const signature = JSON.stringify(options.map(run => [run.run_id, run.workflow_mode, run.job?.status]));
    if (signature !== optionSignature) {
      $('progress-run').replaceChildren();
      if (!options.length) $('progress-run').append(new Option('No saved runs yet', ''));
      for (const run of options) $('progress-run').append(new Option(
        `${run.run_id} · ${modes[run.workflow_mode] || label(run.job?.status)}`, run.run_id));
      optionSignature = signature;
    }
    $('progress-run').value = s.selection.runId || '';
    $('progress-run').disabled = s.loading || s.mutating || !!s.uncertain || !options.length;
    $('progress-current').hidden = !s.selection.runId || currentSelection(s);
    $('progress-current').disabled = s.loading || s.mutating || !!s.uncertain || !(s.active?.run_id || s.case.run_id);
    $('progress-older').hidden = !s.more; $('progress-older').disabled = s.loading || s.mutating;
    $('cancel-investigation').hidden = !canCancel(s); $('cancel-investigation').disabled = !canCancel(s);
    $('progress-polling').textContent = s.loading ? 'Checking saved progress…'
      : s.error ? 'Updates are unverified. Refresh to reconnect; no work will be restarted.'
      : shouldPoll(s) ? 'Automatic saved-state updates are active. No estimated completion percentage is available.'
      : 'Saved snapshot. No automatic dispatch or retry.';
    const execution = s.status?.execution, job = s.status?.job;
    const classification = !s.selection.runId ? 'No run yet' : currentSelection(s) ? s.selection.runId === s.case.run_id ? 'Current saved run' : 'Queued next run' : 'Historical run';
    terms($('progress-status'), [['Case state', label(s.case.execution_state)], ['Case version', s.case.version],
      ['Selected run', s.selection.runId || 'Not started'], ['Run context', classification],
      ['Request state', label(job?.status)], ['Execution state', label(execution?.status)],
      ['Workflow', modes[s.result?.workflow_mode] || modes[savedMode] || 'Not recorded'],
      ['Stop reason', label(execution?.stop_reason || s.result?.stop_reason || (currentSelection(s) ? s.case.stop_reason : null))]]);
    const checks = $('progress-checks'); checks.replaceChildren();
    if (!s.checks.length) checks.append(node('p', s.selection.runId
      ? 'No check revisions are saved for this run yet. Queued/preparation work may not have created its evidence snapshot.'
      : 'Start an investigation to create its saved checks.', 'muted'));
    for (const record of s.checks) {
      const card = node('div', null, 'check-card'), heading = node('div', null, 'check-heading');
      heading.append(node('strong', checkNames[record.check.name] || label(record.check.name)), stateTag(record.check.status)); card.append(heading);
      card.append(node('p', `Revision ${record.revision} · ${record.check.evidence_ids.length} evidence reference(s)`, 'hint'));
      if (record.check.note) card.append(node('p', record.check.note));
      if (s.result && record.check.status !== 'SATISFIED') card.append(node('p',
        'Saved unresolved result; no verification is still running. Review the stop reason and findings.', 'hint'));
      if (record.check.name === 'ARITHMETIC' && s.result?.arithmetic.status === 'MISMATCH') {
        card.append(node('p', 'Check completed with a discrepancy. See stated vs calculated amounts in the recommendation.', 'check-discrepancy'));
      }
      const sources = node('details', null, 'check-sources');
      sources.append(node('summary', 'View source references'));
      for (const id of record.check.evidence_ids) sources.append(s.result ? sourceButton(id) : node('span', id + ' ', 'tiny'));
      card.append(sources);
      checks.append(card);
    }
    const counters = execution?.counters || s.result?.counters, limits = execution?.limits;
    terms($('progress-budget'), [['Model calls', scalar(counters?.model_calls)],
      ['Tool attempts / original limit', `${scalar(counters?.tool_attempts)} / ${scalar(limits?.max_tool_attempts)}`],
      ['Replans / original limit', `${scalar(counters?.replans)} / ${scalar(limits?.max_replans)}`],
      ['Reported tokens used', scalar(counters?.tokens_used)],
      ['Cumulative output reservations', scalar(counters?.tokens_reserved)],
      ['Pending output reservations', execution ? execution.pending_output_reservations.join(', ') || 'None' : 'Not recorded'],
      ['Original token allowance', scalar(limits?.max_tokens)],
      ['Remaining output allowance', scalar(execution?.remaining?.output_allowance)],
      ['Active time at checkpoint', counters ? `${(counters.active_ms / 1000).toFixed(3)} s / ${scalar(limits?.max_active_seconds)} s limit` : 'Not recorded'],
      ['Usage certainty', execution ? execution.unknown_usage ? 'Unknown consumption; reservations retained' : 'Reported / accounted at checkpoint' : activeJobForView(s) ? 'Execution not created yet; queue receipt saved' : s.selection.runId ? 'Original durable accounting not recorded' : 'No execution started']]);
    const calls = $('progress-calls'); calls.replaceChildren();
    if (execution?.calls?.length) calls.append(table(['Kind / operation','Saved status','Reserved output','Source'], execution.calls.map(call =>
      [`${call.kind} / ${label(call.operation)}`, label(call.status), scalar(call.reserved_output), call.origin_run_id ? 'Inherited from ' + call.origin_run_id : 'This run'])));
    else calls.append(node('p', 'No call statuses recorded yet.', 'muted'));
    $('progress-result').hidden = !s.result;
    $('progress-result').dataset.outcome = s.result?.triage_outcome || '';
    $('go-review').hidden = !s.result || !currentSelection(s) || !(s.case.execution_state === 'AWAITING_REVIEW' || s.continuation?.status === 'QUEUED');
    $('go-review').textContent = s.continuation?.status === 'QUEUED' ? 'Resume follow-up ↓' : 'Review recommendation ↓';
    if (s.result) renderResult(s);
    for (const id of ['view-evidence','download-evidence','download-trace']) $(id).disabled = exportBusy || s.mutating || !s.result;
    $('progress-evidence').hidden = !s.evidence;
    if (s.evidence !== sourceView) { sourceView = s.evidence; renderSources(s.evidence); }
  }

  function renderResult(s) {
    const result = s.result;
    $('recommendation-title').textContent = outcomes[result.triage_outcome] || label(result.triage_outcome);
    // Explain the saved code outcome. These summaries do not classify the claim
    // or change any required check; the complete source record stays expandable.
    const invoiceFlag = result.findings.some(f => f.finding_id === 'rule-m1') || (!result.findings.length && result.arithmetic.status === 'MISMATCH');
    const periodFlag = result.findings.some(f => f.finding_id === 'rule-m2');
    $('result-explanation').textContent = result.triage_outcome === 'FLAGGED_FOR_INVESTIGATION'
      ? invoiceFlag ? 'The billed amount differs from the calculation.'
        : periodFlag ? 'The incident date falls outside the declared policy period.'
        : 'A policy condition needs review.'
      : result.triage_outcome === 'READY_FOR_REVIEW' ? 'The required checks are complete. An adjuster still needs to review the recommendation.'
      : 'Some evidence is missing or could not be verified.';
    const needs = $('result-needs'); needs.replaceChildren();
    if (String(result.stop_reason).startsWith('BUDGET_')) needs.append(node('li', 'Stopped at the run limit: ' + label(result.stop_reason) + '.'));
    if (result.prompt_version === 'invoice-clarification-v1') needs.append(node('li', 'Invoice follow-up uses saved calculations. Policy checks carry forward from the original run.'));
    // Display the server's Decimal results verbatim; never recompute money in JS.
    for (const check of result.arithmetic.checks.filter(c => !c.within_tolerance)) {
      needs.append(node('li', `${check.check_id} · Billed ${money(check.stated)} · Calculated ${money(check.expected)} · Difference ${money(check.difference)}`));
    }
    if (result.security_signals?.length) needs.append(node('li', 'Document text needs security review.'));
    if (String(result.stop_reason || '').startsWith('MODEL_')) needs.append(node('li', 'Model response unavailable. Review the saved evidence.'));
    $('recommendation-context').textContent = `${currentSelection(s) ? 'Saved recommendation' : 'Historical recommendation'} · ${modes[result.workflow_mode] || result.workflow_mode} · ${result.prompt_version === 'invoice-clarification-v1' ? 'Code-only invoice clarification; no new model call' : 'model ' + (result.model_id || 'not reported')}.`;
    const review = [...s.case.review_history].reverse().find(action => action.run_id === result.run_id);
    $('human-decision').hidden = !review;
    if (review) $('human-decision').textContent = review.decision === 'REQUEST_MORE_EVIDENCE'
      ? 'Saved human action: more evidence requested. A controlled continuation requires a separate explicit action.'
      : `Saved human action: ${label(review.decision)}${review.final_outcome ? ' · ' + label(review.final_outcome) : ''}.`;
    const issues = $('progress-issues'); issues.replaceChildren();
    list(issues, 'Unresolved information', result.unresolved_issues);
    list(issues, 'Validation limitations', result.validation_errors);
    list(issues, 'Security review signals', result.security_signals);
    const findings = $('progress-findings'); findings.replaceChildren();
    findings.append(node('h3', 'Findings'));
    if (!result.findings.length) findings.append(node('p', 'No validated findings recorded.', 'muted'));
    for (const finding of result.findings) {
      const card = node('article', null, 'finding-card'); card.append(node('h3', label(finding.category)), node('p', finding.summary));
      for (const citation of finding.citations) {
        card.append(node('blockquote', citation.excerpt, 'citation'));
        card.append(node('p', `${citation.policy_id} / ${citation.policy_version} · page ${citation.page_number} · ${citation.section || 'section not recorded'}`, 'citation-metadata'));
        card.append(node('p', `Source location: ${citation.location_verified ? 'verified' : 'not verified'} · Semantic support: ${citation.support_status} · Method: ${citation.support_method || 'not recorded'}`, 'citation-metadata'));
      }
      for (const id of finding.evidence_ids) card.append(sourceButton(id));
      findings.append(card);
    }
    const arithmetic = $('progress-arithmetic'); arithmetic.replaceChildren(node('p', `Saved status: ${label(result.arithmetic.status)} · Tolerance: ${money(result.arithmetic.tolerance_usd)}`, 'muted'));
    arithmetic.append(table(['Check','Expected','Stated','Stated − expected','Within tolerance'], result.arithmetic.checks.map(check =>
      [check.check_id, money(check.expected), money(check.stated), money(check.difference), check.within_tolerance ? 'Yes' : 'No'])));
    list(arithmetic, 'Arithmetic gaps', result.arithmetic.unresolved);
    list(arithmetic, 'Arithmetic limitations', [result.arithmetic.rounding, ...result.arithmetic.limitations]);
    const weather = $('progress-weather'); weather.replaceChildren();
    const recorded = result.weather;
    if (!recorded) weather.append(node('p', 'No wind evidence recorded for this run.', 'muted'));
    else {
      weather.append(node('p', `${recorded.provenance_mode === 'REPLAYED' ? 'Recorded weather (replayed)' : 'Weather source: ' + (recorded.provenance_mode || 'not recorded')} · ${label(recorded.status)}`, 'muted'));
      if (recorded.error) weather.append(node('p', recorded.error));
      if (recorded.data) {
        const data = recorded.data, dl = node('dl', null, 'status-grid');
        terms(dl, [['Maximum wind speed at 10m', `${scalar(data.max_wind_speed_10m)} ${data.units?.wind_speed_10m || 'units not reported'}`],
          ['Maximum wind gust at 10m', `${scalar(data.max_wind_gust_10m)} ${data.units?.wind_gusts_10m || 'units not reported'}`],
          ['Hours in window', scalar(data.hours_in_window)], ['Hours missing', scalar(data.hours_missing)]]);
        weather.append(dl);
      }
      list(weather, 'Recorded weather limitations', recorded.limitations);
    }
    weather.append(node('p', 'Wind measurements describe regional conditions.', 'hint'));
  }

  function renderSources(exported) {
    const target = $('evidence-entries'); target.replaceChildren();
    if (!exported) return;
    exported.evidence.forEach((entry, index) => {
      const card = node('article', null, 'evidence-card'); card.id = 'source-' + index; card.tabIndex = -1;
      card.dataset.evidenceId = entry.evidence_id;
      card.append(node('h3', label(entry.kind)), node('p', entry.evidence_id, 'tiny'),
        node('p', `${entry.status} · ${entry.provenance_mode} · ${entry.source_ref}`, 'citation-metadata'));
      const payload = entry.payload || {};
      if (entry.kind === 'POLICY_EXCERPT') {
        card.append(node('p', `Page ${scalar(payload.page_number)} · ${payload.section || 'section not recorded'}`, 'citation-metadata'),
          node('p', payload.text || 'No excerpt recorded.', 'source-text'));
      } else if (entry.kind === 'WEATHER_CONTEXT') {
        const provenance = payload.provenance || {};
        card.append(node('p', provenance.source || 'Source not recorded'));
        if (provenance.window_utc) card.append(node('p', 'UTC window: ' + provenance.window_utc.join(' → '), 'citation-metadata'));
        if (provenance.retrieved_at) card.append(node('p', 'Retrieved: ' + provenance.retrieved_at, 'citation-metadata'));
        if (provenance.data_type) card.append(node('p', 'Data type: ' + provenance.data_type, 'citation-metadata'));
        if (payload.error) card.append(node('p', payload.error));
      } else if (entry.kind === 'HUMAN_CLARIFICATION') {
        card.append(node('p', 'Unverified human statement; not a policy or approval instruction.', 'hint'));
        if (payload.text) card.append(node('p', payload.text, 'source-text'));
      } else if (entry.kind === 'PRIOR_REVIEW_FINDINGS') card.append(node('p', 'Historical recommendation; not current fact or semantic proof.', 'hint'));
      else if (entry.kind === 'DERIVED_ARITHMETIC') card.append(node('p', `Saved arithmetic status: ${label(payload.status)}. Exact comparisons are shown above.`));
      else if (entry.kind === 'DECLARATIONS') {
        const dl = node('dl', null, 'status-grid');
        terms(dl, [['Period start', scalar(payload.policy_period_start)], ['Period end', scalar(payload.policy_period_end)],
          ['Coverage A', money(payload.coverage_a_limit)], ['Deductible', money(payload.deductible_all_perils)]]); card.append(dl);
      }
      list(card, 'Source limitations', entry.limitations); target.append(card);
    });
    list(target, 'Export limitations', exported.limitations);
  }
  async function exporting(action) {
    if (exportBusy) return;
    exportBusy = true; render(session.s);
    try { await action(); }
    catch { session.s.error = 'This saved export could not be verified or loaded. Refresh and try again; no work was restarted.'; }
    finally { exportBusy = false; render(session.s); }
  }
  function loadSources(id = null) {
    return exporting(async () => {
      const view = await session.evidence(); if (!view) return;
      const card = [...$('evidence-entries').children].find(element => !id || element.dataset.evidenceId === id);
      if (card) { card.focus(); card.scrollIntoView({block:'start'}); }
      else session.s.error = 'That evidence reference is not present in the selected saved export.';
    });
  }
  $('progress-refresh').addEventListener('click', () => session.refresh({manual:true}));
  $('progress-run').addEventListener('change', () => {
    const target=$('progress-run').value; $('progress-run').value=session.s.selection.runId || '';
    callbacks.guardChanges(() => session.select(target));
  });
  $('progress-current').addEventListener('click', () => callbacks.guardChanges(() => session.select(session.s.active?.run_id || session.s.case.run_id)));
  $('progress-older').addEventListener('click', () => session.refresh({older:true}));
  $('start-investigation').addEventListener('click', () => session.start($('workflow-mode').value));
  $('progress-retry').addEventListener('click', () => session.retry());
  $('cancel-investigation').addEventListener('click', () => {
    if (!canCancel(session.s)) return;
    cancelTarget = {caseId:session.s.case.case_id, runId:session.s.selection.runId, version:session.s.case.version};
    $('cancel-dialog').showModal();
  });
  $('keep-running').addEventListener('click', () => { cancelTarget = null; $('cancel-dialog').close(); });
  $('cancel-dialog').addEventListener('cancel', () => { cancelTarget = null; });
  $('confirm-cancel').addEventListener('click', () => {
    const target = cancelTarget; cancelTarget = null; $('cancel-dialog').close(); if (target) session.cancel(target);
  });
  $('view-evidence').addEventListener('click', () => loadSources());
  // Navigation only: keep the saved case/run hash and all approval gates intact.
  $('go-review').addEventListener('click', () => { $('human-review').scrollIntoView({block:'start'}); $('review-heading').focus(); });
  $('download-evidence').addEventListener('click', () => exporting(async () => {
    const value = await session.evidence(); if (value) download(value, 'adjudicator-evidence.json');
  }));
  $('download-trace').addEventListener('click', () => exporting(async () => {
    const value = await session.trace(); if (value) download(value, 'adjudicator-trace.json');
  }));
  document.addEventListener('visibilitychange', () => session.setPageVisible(!document.hidden));
  window.addEventListener('pagehide', () => session.dispose());
  // A back/forward-cache restore keeps the document but pagehide stopped reads.
  // Resume only visible read-only state; never repeat a saved mutation.
  window.addEventListener('pageshow', event => {
    if (event.persisted) session.setVisible(!$('investigation-content').hidden);
  });
  return session;
}
