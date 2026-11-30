import {mountInvestigation} from './progress-view.mjs';
import {selectionFromHash} from './progress-state.mjs';
import {InputError, idPattern, buildSubmission, claimFields, buildConfirmation, confirmationAttempt,
  submissionMatches, issuesFromApi, validatePdf, invoiceValues} from './intake.mjs';

const $ = id => document.getElementById(id);
const form = $('claim-form');
let config = null, detail = null, dirty = false, busy = false, uploaded = null;
let attemptedConfirmation = null, uncertain = null, deferred = null;
let page = 0, hasNext = false, view = 'intake', progressBusy = false, listGeneration = 0, devCases = [];
let intakeStage = 'welcome', libraryOpen = false;
const investigation = mountInvestigation({api, caseChanged:syncCase, selected:writeLocation, guardChanges,
  busyChanged:value => { progressBusy = value; updateView(); }});
const pageSize = 6;
const commonIds = ['case-id', 'incident-time', 'incident-timezone', 'latitude', 'longitude', 'narrative',
  'period-start', 'period-end', 'coverage-limit', 'deductible'];
const totals = {stated_subtotal:'stated-subtotal', tax_rate:'tax-rate', stated_tax_amount:'stated-tax',
  discount_amount:'discount-amount', discount_timing:'discount-timing', stated_total:'stated-total'};
const states = {AWAITING_INPUT_CONFIRMATION:'Awaiting invoice confirmation', VALIDATED:'Intake validated',
  INVESTIGATING:'Investigation in progress', AWAITING_REVIEW:'Awaiting human review',
  COMPLETED:'Human review completed', CANCELLED:'Cancelled', FAILED:'Needs recovery', RECEIVED:'Received'};

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value != null) element.textContent = String(value);
  if (className) element.className = className;
  return element;
}

class ApiFailure extends Error {
  constructor(value, status) { super('Request was not accepted.'); this.value = value; this.status = status; }
}

async function api(path, {method = 'GET', body, file, signal} = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), file ? 45000 : 20000);
  const cancel = () => controller.abort();
  signal?.addEventListener('abort', cancel, {once:true});
  if (signal?.aborted) controller.abort();
  try {
    const options = {method, signal:controller.signal, credentials:'same-origin', cache:'no-store',
      headers:{Accept:'application/json'}};
    if (file) { const data = new FormData(); data.append('file', file); options.body = data; }
    else if (body !== undefined) { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body); }
    const response = await fetch(path, options);
    let value;
    try { value = await response.json(); }
    catch { throw new ApiFailure({code:'INVALID_RESPONSE', message:'The server returned an unreadable response. Your input has been kept.'}, response.status); }
    if (!response.ok) throw new ApiFailure(value, response.status);
    return value;
  } finally { clearTimeout(timer); signal?.removeEventListener('abort', cancel); }
}

function clearErrors() {
  $('errors').hidden = true;
  $('error-list').replaceChildren();
  for (const input of document.querySelectorAll('[aria-invalid]')) input.removeAttribute('aria-invalid');
}

function showError(error) {
  clearErrors();
  let issues = [];
  $('error-title').textContent = 'Your changes are still here';
  if (error instanceof InputError) {
    $('error-description').textContent = 'Review these fields before continuing.';
    issues = error.issues;
  } else if (error instanceof ApiFailure) {
    $('error-description').textContent = ({CONFLICT:'The saved state or case ID conflicts with this request. Check the saved claim before trying again.',
      UNSUPPORTED_DOCUMENT:'This PDF could not be accepted. Use a valid, unencrypted PDF or enter the invoice manually.',
      UPLOAD_TOO_LARGE:'The file or request exceeds the server size limit.',
      NOT_FOUND:'No saved claim or document was found for that reference.',
      DATABASE_UNAVAILABLE:'Local storage is unavailable. Check the saved claim before retrying a save.',
      INVALID_INPUT:'The server rejected one or more fields. The incident offset must agree with its IANA timezone.',
      CONFIGURATION:'The local server configuration needs attention.'})[error.value?.code]
      || 'The request could not be completed. Your input has been kept.';
    issues = issuesFromApi(error.value);
  } else $('error-description').textContent = 'The connection was interrupted or timed out. Your input has been kept; check saved state before retrying.';
  const inputs = [...document.querySelectorAll('[data-path]')];
  // Guided screens reveal invalid fields, including closed event details,
  // without changing entered values or performing a submission.
  const firstInput = issues.map(item => inputs.find(element => element.dataset.path === item.path)).find(Boolean);
  if (firstInput?.closest('#claim-section')) intakeStage = 'details';
  else if (firstInput?.closest('#invoice-section')) intakeStage = 'invoice';
  if (firstInput?.closest('#load-case-form')) libraryOpen = true;
  updateView();
  for (const item of issues) {
    let parent = inputs.find(element => element.dataset.path === item.path)?.parentElement;
    while (parent) { if (parent.tagName === 'DETAILS') parent.open = true; parent = parent.parentElement; }
  }
  for (const item of issues.slice(0, 20)) {
    const input = inputs.find(element => element.dataset.path === item.path);
    const li = node('li');
    if (input && !input.closest('[hidden]')) {
      input.setAttribute('aria-invalid', 'true');
      const label = input.getAttribute('aria-label') || input.labels?.[0]?.childNodes[0]?.textContent?.trim() || 'Field';
      const link = node('a', `${label}: ${item.message}`);
      link.href = '#' + input.id;
      link.addEventListener('click', event => { event.preventDefault(); input.focus(); });
      li.append(link);
    } else li.textContent = item.message;
    $('error-list').append(li);
  }
  $('errors').hidden = false;
  $('errors').focus();
}

function notice(message) { $('notice').textContent = message; $('notice').hidden = !message || view !== 'intake'; }
function mode() { return form.querySelector('[name="input-mode"]:checked').value; }
function awaiting() { return detail?.state.execution_state === 'AWAITING_INPUT_CONFIRMATION'; }
function editableInvoice() { return !detail || awaiting(); }

function updateView() {
  const locked = busy || progressBusy;
  const saved = !!detail;
  const pending = awaiting();
  const welcome = !saved && intakeStage === 'welcome';
  document.body.dataset.saved = String(saved);
  document.body.dataset.screen = welcome ? 'welcome' : view === 'investigation' ? 'results' : intakeStage;
  $('welcome').hidden = !welcome;
  $('case-sidebar').hidden = !libraryOpen;
  $('toggle-saved').setAttribute('aria-expanded', String(libraryOpen));
  $('new-claim').hidden = welcome;
  $('claim-section').hidden = intakeStage === 'invoice';
  $('invoice-section').hidden = intakeStage !== 'invoice';
  $('next-invoice').hidden = welcome || intakeStage !== 'details';
  $('next-invoice').disabled = locked || !config || !!uncertain;
  $('back-to-details').hidden = welcome || intakeStage !== 'invoice';
  $('back-to-details').disabled = locked;
  for (const id of ['start-sample','start-blank']) $(id).disabled = locked || !config;
  $('toggle-saved').disabled = locked || !config;
  $('intake-view').disabled = locked;
  $('investigation-view').disabled = locked || !saved;
  $('claim-fields').disabled = locked || !config || !!uncertain;
  for (const id of commonIds) $(id).readOnly = saved;
  $('declarations-enabled').disabled = locked || saved || !config;
  for (const radio of form.querySelectorAll('[name="input-mode"]')) radio.disabled = locked || saved || !config;
  $('pdf-file').disabled = locked || saved || !config;
  for (const input of $('invoice-editor').querySelectorAll('input')) input.readOnly = !editableInvoice();
  $('discount-timing').disabled = locked || !editableInvoice() || !config;
  $('add-line').disabled = locked || !editableInvoice() || !config || $('invoice-lines').children.length >= 100;
  for (const button of $('invoice-lines').querySelectorAll('button')) {
    button.disabled = locked || !editableInvoice() || !config || $('invoice-lines').children.length <= 1;
  }
  $('declarations-panel').hidden = !$('declarations-enabled').checked;
  $('pdf-panel').hidden = mode() !== 'PDF_UPLOAD' || saved;
  $('invoice-editor').hidden = mode() === 'PDF_UPLOAD' && !saved;
  $('extraction').hidden = !detail?.draft;
  $('confirmation-panel').hidden = !pending;
  $('save-claim').hidden = saved || intakeStage !== 'invoice';
  $('save-claim').disabled = locked || !config || !!uncertain;
  $('save-claim').textContent = locked && !saved ? 'Saving…' : mode() === 'PDF_UPLOAD' ? 'Upload and read the bill →' : 'Save and continue →';
  $('confirm-invoice').hidden = !pending;
  $('confirm-invoice').disabled = locked || !config || !!uncertain;
  $('confirm-invoice').textContent = locked && pending ? 'Confirming…' : 'Confirm invoice →';
  for (const id of ['new-claim', 'refresh-cases', 'load-case', 'load-example', 'check-saved', 'dev-case', 'load-dev-case']) $(id).disabled = locked || !config;
  $('load-example').hidden = saved;
  $('example-note').hidden = saved;
  $('dev-case-picker').hidden = saved || !devCases.length;
  document.querySelectorAll('.steps li').forEach((step, index) => {
    const stage = ['AWAITING_REVIEW','COMPLETED'].includes(detail?.state.execution_state) ? 2
      : saved && !pending ? 1 : 0;
    const active = index === stage;
    step.classList.toggle('active', active);
    step.classList.toggle('complete', index < stage);
    if (active) step.setAttribute('aria-current', 'step'); else step.removeAttribute('aria-current');
  });
  // Presentation follows the saved lifecycle only. These hints never dispatch
  // investigation or replace the existing intake/review confirmation gates.
  $('workspace-title').textContent = welcome ? 'Make sense of a repair claim.' : view === 'investigation' ? 'Your claim check' : intakeStage === 'invoice' ? 'What does the repair bill say?' : 'What happened to the roof?';
  $('workspace-intro').textContent = welcome ? 'A guided check for roof damage after a windstorm. No insurance experience needed.' : view === 'investigation'
    ? 'See what we found, understand why, and decide what should happen next.'
    : intakeStage === 'invoice' ? 'Keep the amounts exactly as printed, even if you think the math is wrong. We will check it for you.' : 'Start with the story. Open the event details or insurance information only if you need to review or change them.';
  $('workspace-next').textContent = !saved ? (intakeStage === 'invoice' ? 'Review the printed amounts, then save to continue. The checks will not run yet.' : 'Read the story, then continue to the repair bill.')
    : pending ? 'Check the extracted values against the PDF, then confirm the invoice.'
    : detail.state.execution_state === 'VALIDATED' ? 'Your claim is saved. Choose Check this claim when you are ready.'
    : detail.state.execution_state === 'AWAITING_REVIEW' ? 'Read the result and its evidence, then choose what should happen next.'
    : detail.state.execution_state === 'COMPLETED' ? 'Human review is complete. The saved result and decision remain available for inspection.'
    : detail.state.execution_state === 'INVESTIGATING' && investigation.s.continuation?.status === 'QUEUED'
      ? investigation.s.continuation.selected_checks.join(',')==='ARITHMETIC'
        ? 'Invoice explanation approved. Explicitly resume below to record the saved calculation explanation; no model or policy/weather calls will run.'
        : 'An evidence request is approved and saved. Inspect its scope and explicitly resume below; context-only plans require new supporting information.'
    : detail.state.execution_state === 'INVESTIGATING' ? 'Investigation is in progress. You can inspect saved progress or cancel; do not start a duplicate run.'
    : 'Inspect the saved state and any available review or recovery actions.';
  $('continue-investigation').hidden = !saved || pending || view !== 'intake';
  $('continue-investigation').disabled = locked;
  $('previous-cases').disabled = locked || !config || page === 0;
  $('next-cases').disabled = locked || !config || !hasNext;
  for (const button of $('saved-cases').querySelectorAll('button')) button.disabled = locked || !config;
  $('reconcile-panel').hidden = !uncertain;
  $('check-saved').textContent = uncertain?.kind === 'confirm' ? 'Retry the same confirmation' : 'Check saved claim';
  $('reconcile-message').textContent = uncertain?.kind === 'confirm'
    ? 'The confirmation response was interrupted. Retry the same approved values safely with the same saved action ID; your current edits will be kept if it fails.'
    : 'Your save could not be verified. Check whether these exact values were saved before changing the case ID or retrying.';
  $('narrative-count').textContent = `${$('narrative').value.length.toLocaleString()} / 4,000`;
  $('invoice-heading').textContent = saved ? (pending ? 'Verify the extracted values' : 'Saved invoice values') : 'How will you provide it?';
  $('save-caption').textContent = !saved ? 'Save the claim first.' : pending ? 'Human confirmation required.' : 'Claim saved · ' + (states[detail.state.execution_state] || 'Saved');
  $('save-hint').textContent = pending ? 'Check the original PDF and explain any corrections before confirming.'
    : saved ? 'Loading or refreshing this page never starts an investigation.' : 'Next, you can choose to run the checks. Saving alone does not start them.';
  if (!saved && intakeStage === 'details') {
    $('save-caption').textContent = 'First, review what happened.';
    $('save-hint').textContent = 'Next, you will review the repair bill. Nothing is submitted on this step.';
  }
}

function readInvoice() {
  const value = {line_items:[...$('invoice-lines').children].map(row => {
    const item = {};
    for (const input of row.querySelectorAll('[data-key]')) item[input.dataset.key] = input.value;
    return item;
  })};
  for (const [key, id] of Object.entries(totals)) value[key] = $(id).value;
  return value;
}

function readForm() {
  return {case_id:$('case-id').value, incident_time:$('incident-time').value,
    incident_timezone:$('incident-timezone').value, latitude:$('latitude').value, longitude:$('longitude').value,
    narrative:$('narrative').value, input_mode:mode(), invoice:readInvoice(),
    declarations_enabled:$('declarations-enabled').checked,
    declarations:{policy_period_start:$('period-start').value, policy_period_end:$('period-end').value,
      coverage_a_limit:$('coverage-limit').value, deductible_all_perils:$('deductible').value}};
}

function setInvoice(invoice = {}) {
  const list = $('invoice-lines');
  list.replaceChildren();
  const items = invoice.line_items?.length ? invoice.line_items : [{line_id:'L1'}];
  items.forEach((item, index) => {
    const row = node('div', null, 'invoice-line');
    const heading = node('div', null, 'line-heading');
    heading.append(node('span', `LINE ${String(index + 1).padStart(2, '0')}`));
    const remove = node('button', 'Remove', 'small-button');
    remove.type = 'button'; remove.setAttribute('aria-label', `Remove line ${index + 1}`);
    remove.addEventListener('click', () => {
      const current = readInvoice(); current.line_items.splice(index, 1);
      setInvoice(current); $('confirm-reviewed').checked = false; dirty = true; clearErrors(); updateView();
    });
    heading.append(remove); row.append(heading);
    const grid = node('div', null, 'line-grid');
    const numbers = node('div', null, 'line-numbers');
    for (const [key, label, max] of [['line_id','Line ID',32], ['description','Description',500],
      ['quantity','Quantity',32], ['unit','Unit (optional)',32], ['unit_price','Unit price (USD)',32], ['stated_amount','Stated amount (USD)',32]]) {
      const field = node('label', label, 'field');
      const input = document.createElement('input');
      input.id = `line-${index}-${key}`;
      input.dataset.path = `invoice.line_items.${index}.${key}`;
      input.dataset.key = key; input.maxLength = max;
      input.setAttribute('aria-label', `Line ${index + 1} ${label.toLowerCase()}`);
      input.value = item[key] == null ? '' : String(item[key]);
      if (['quantity','unit_price','stated_amount'].includes(key)) input.inputMode = 'decimal';
      if (key !== 'unit') input.setAttribute('aria-required', 'true');
      field.append(input);
      (['line_id','description'].includes(key) ? grid : numbers).append(field);
    }
    grid.append(numbers); row.append(grid); list.append(row);
  });
  for (const [key, id] of Object.entries(totals)) $(id).value = invoice[key] == null ? '' : String(invoice[key]);
}

function setClaim(claim, declarations = null) {
  for (const [id, key] of [['case-id','case_id'], ['incident-time','incident_time'],
    ['incident-timezone','incident_timezone'], ['narrative','narrative']]) $(id).value = claim[key] || '';
  $('latitude').value = claim.location?.latitude == null ? '' : String(claim.location.latitude);
  $('longitude').value = claim.location?.longitude == null ? '' : String(claim.location.longitude);
  for (const radio of form.querySelectorAll('[name="input-mode"]')) radio.checked = radio.value === claim.input_mode;
  $('declarations-enabled').checked = !!declarations;
  for (const [id, key] of [['period-start','policy_period_start'], ['period-end','policy_period_end'],
    ['coverage-limit','coverage_a_limit'], ['deductible','deductible_all_perils']]) {
    $(id).value = declarations?.[key] == null ? '' : String(declarations[key]);
  }
}

function renderExtraction() {
  const diagnostics = $('extraction-diagnostics');
  const lines = $('source-lines');
  diagnostics.replaceChildren(); lines.replaceChildren();
  if (!detail?.draft) return;
  const draft = detail.draft;
  $('extraction-heading').textContent = awaiting() ? 'Review the extracted invoice' : 'Original extraction record';
  $('extraction-description').textContent = awaiting()
    ? 'The extraction is a draft. Check every value against your original PDF; values only become authoritative after confirmation.'
    : 'This is the original extraction, preserved for reference. The invoice fields below show the confirmed values.';
  if (detail.artifact) {
    diagnostics.append(node('div', `Private PDF · ${detail.artifact.page_count} page(s) · ${detail.artifact.size_bytes.toLocaleString()} bytes\nArtifact: ${detail.artifact.artifact_id}\nSHA-256: ${detail.artifact.sha256}`, 'receipt'));
  }
  const list = node('ul');
  for (const gap of draft.gaps) list.append(node('li', (awaiting() ? 'Needs completion: ' : 'Original extraction gap: ') + gap));
  for (const warning of draft.warnings) list.append(node('li', warning));
  for (const p of draft.pages) list.append(node('li', `Page ${p.page_number}: ${p.text_chars} extracted text characters${p.has_images ? '; contains images whose text may be missing' : ''}.`));
  if (draft.security_signals.length) list.append(node('li', 'Document text requires security review. Invoice confirmation does not clear the security checks.'));
  if (!draft.gaps.length && !draft.warnings.length) diagnostics.append(node('p', 'The extractor found invoice values. Verify them against your original PDF.'));
  diagnostics.append(list);
  for (const source of draft.fields) lines.append(node('div', `Page ${source.page_number} · ${source.field}\n${source.line_text}`, 'source-line'));
  if (!draft.fields.length) lines.append(node('p', 'No source lines were extracted. Enter the invoice values manually and explain the gaps.'));
}

function context() {
  const target = $('case-context'); target.replaceChildren();
  $('context-title').textContent = detail ? detail.state.case_id : 'New claim';
  if (!detail) target.append(node('p', 'Your claim will be saved locally. A human remains responsible for every decision.', 'muted'));
  else {
    const queued = investigation.s.active?.case_id === detail.state.case_id && detail.state.execution_state === 'VALIDATED';
    target.append(node('span', queued ? 'Investigation queued / starting' : states[detail.state.execution_state] || detail.state.execution_state, 'state-pill'));
    target.append(node('p', `Saved version ${detail.state.version} · ${detail.state.input_mode === 'PDF_UPLOAD' ? 'PDF invoice' : 'Structured invoice'}\nPolicy ${detail.claim.policy_id} / ${detail.claim.policy_version}`, 'case-metadata'));
    target.append(node('p', queued ? 'An investigation request is already saved. Open Investigation & evidence to inspect it; do not submit another start.' : awaiting() ? 'The invoice is still a draft. Your explicit confirmation is required.'
      : detail.state.execution_state === 'VALIDATED' ? 'Intake is complete and saved for investigation. No investigation has been started by this page.'
      : 'This claim has moved beyond intake. The saved state is shown without starting or repeating any work.', 'muted'));
  }
}

function adopt(saved, message) {
  // Apply only a complete response; failed loads must never erase in-page edits.
  if (!saved?.state || !saved?.claim || saved.state.case_id !== saved.claim.case_id) throw new Error('Invalid saved detail');
  const restored = selectionFromHash(location.hash, saved.state.case_id);
  const requestedView = saved.state.execution_state === 'AWAITING_INPUT_CONFIRMATION' ? 'intake' : 'investigation';
  detail = saved; uploaded = null; attemptedConfirmation = null; uncertain = null;
  intakeStage = 'invoice'; libraryOpen = false;
  setClaim(saved.claim, saved.declarations);
  setInvoice(saved.confirmed_invoice || saved.draft?.invoice || saved.claim.invoice || {});
  $('discrepancy-note').value = ''; $('confirm-reviewed').checked = false;
  renderExtraction(); context(); dirty = false;
  investigation.bind(saved, config, restored);
  setView(requestedView);
  clearErrors(); notice(message); updateView();
}

async function loadCase(caseId) {
  if (!idPattern.test(caseId)) throw new InputError([{path:'load_case_id', message:'Enter a valid saved case ID (3–64 letters, digits, underscores or hyphens).'}]);
  const saved = await api('/api/cases/' + encodeURIComponent(caseId));
  adopt(saved, 'Saved claim loaded. No investigation was started or repeated.');
}

function newClaim() {
  intakeStage = 'welcome'; libraryOpen = false;
  detail = null; uploaded = null; attemptedConfirmation = null; uncertain = null;
  investigation.bind(null, config); setView('intake');
  form.reset(); setInvoice(); $('upload-receipt').replaceChildren(); $('upload-receipt').hidden = true;
  $('file-description').textContent = 'The PDF stays private on the local server. Its filename is never used as a storage path.';
  history.replaceState(null, '', location.pathname); dirty = false;
  clearErrors(); notice(''); context(); updateView(); $('start-sample').focus();
}

function example() {
  newClaim();
  setClaim({case_id:'demo-' + crypto.randomUUID().slice(0, 8), input_mode:'STRUCTURED_ENTRY',
    incident_time:'2024-05-28T17:00:00-05:00', incident_timezone:'America/Chicago',
    location:{latitude:32.78, longitude:-96.8},
    narrative:'SYNTHETIC: Strong winds lifted shingles on the north roof slope. Damage was noticed the next morning.'});
  setInvoice({line_items:[{line_id:'L1', description:'Synthetic roof shingle repair', quantity:'4', unit:'square',
    unit_price:'250.00', stated_amount:'1000.00'}], stated_subtotal:'1000.00', tax_rate:'0',
    stated_tax_amount:'0.00', stated_total:'1000.00'});
  intakeStage = 'details'; dirty = true; notice('Example loaded. Start by reading what happened.'); updateView();
}

async function loadDevCaseList() {
  // Optional: a server without the development dataset simply hides the picker.
  try { devCases = await api('/api/dev-cases'); } catch { devCases = []; }
  if (!Array.isArray(devCases)) devCases = [];
  const select = $('dev-case'); select.replaceChildren(node('option', 'Choose a development case'));
  select.firstChild.value = '';
  for (const item of devCases) {
    const option = node('option', `${item.source_case_id} · ${item.input_mode === 'PDF_UPLOAD' ? 'PDF invoice' : 'Line items'}`);
    option.value = item.source_case_id; select.append(option);
  }
}

async function devCase() {
  const sourceId = $('dev-case').value;
  if (!idPattern.test(sourceId)) throw new InputError([{path:'dev_case', message:'Choose a development case to load.'}]);
  // Fetch everything before touching the form so a failed load keeps current values.
  const value = await api('/api/dev-cases/' + encodeURIComponent(sourceId));
  let file = null;
  if (value.claim.input_mode === 'PDF_UPLOAD') {
    const response = await fetch(`/api/dev-cases/${encodeURIComponent(sourceId)}/invoice.pdf`, {credentials:'same-origin', cache:'no-store'});
    if (!response.ok) throw new ApiFailure({code:'NOT_FOUND'}, response.status);
    file = new File([await response.blob()], `${sourceId}.pdf`, {type:'application/pdf'});
  }
  newClaim();
  // A fresh suffix gives each load its own case/run identity; the prefix keeps source lineage.
  setClaim({...value.claim, case_id:`${sourceId}-${crypto.randomUUID().slice(0, 8)}`}, value.declarations);
  setInvoice(value.claim.invoice || {});
  if (file) {
    // The PDF still goes through the normal server upload, extraction and human confirmation.
    const transfer = new DataTransfer(); transfer.items.add(file);
    $('pdf-file').files = transfer.files; $('pdf-file').dispatchEvent(new Event('change'));
  }
  dirty = true;
  intakeStage = 'details';
  notice('Example loaded. Review what happened, then continue to the repair bill.'); updateView();
}

async function refreshCases() {
  const generation = ++listGeneration;
  try {
    const list = await api(`/api/cases?limit=${pageSize + 1}&offset=${page * pageSize}`);
    if (generation !== listGeneration) return;
    hasNext = list.length > pageSize;
    $('saved-cases').replaceChildren();
    if (!list.length) $('saved-cases').append(node('p', page ? 'No claims on this page. Use Previous or load by ID.' : 'No saved claims yet.', 'muted'));
    for (const item of list.slice(0, pageSize)) {
      const button = node('button', null, 'saved-case'); button.type = 'button';
      button.append(node('strong', item.case_id), node('span', (item.case_id === detail?.state.case_id && investigation.s.active && item.execution_state === 'VALIDATED')
        ? 'Investigation queued / starting' : states[item.execution_state] || item.execution_state));
      button.addEventListener('click', () => guardChanges(() => task(() => loadCase(item.case_id))));
      $('saved-cases').append(button);
    }
    $('case-page').textContent = `Page ${page + 1}`;
  } catch { if (generation !== listGeneration) return; $('saved-cases').replaceChildren(node('p', 'Saved claims could not be refreshed. Your form is unchanged. Try Refresh or load a case by ID.', 'muted')); hasNext = false; }
  updateView();
}

async function task(action) {
  if (busy || progressBusy) return;
  busy = true; clearErrors(); updateView();
  try { await action(); return true; }
  catch (error) { showError(error); return false; }
  finally { busy = false; updateView(); }
}

function guardChanges(action) {
  if (busy || progressBusy) return;
  if (!dirty && !uncertain && !investigation.s.uncertain && !investigation.s.reviewDirty) return action();
  $('discard-message').textContent = investigation.s.uncertain
    ? 'The investigation request may already be saved or running. Leaving discards only this page’s retry reference; it does not cancel saved work. Returning will inspect saved state.'
    : 'The current edits are only in this page. Continuing will discard them.';
  deferred = action; $('discard-dialog').showModal();
}

async function submitClaim() {
  const raw = readForm();
  claimFields(raw, config);
  if (raw.input_mode === 'PDF_UPLOAD') {
    const file = $('pdf-file').files[0];
    validatePdf(file, config.upload_max_bytes);
    if (!uploaded || uploaded.file !== file || uploaded.artifact.case_id !== raw.case_id) {
      const artifact = await api(`/api/cases/${encodeURIComponent(raw.case_id)}/uploads`, {method:'POST', file});
      uploaded = {artifact, file};
      $('upload-receipt').textContent = `Private upload saved · ${artifact.page_count} page(s)\nArtifact: ${artifact.artifact_id}\nSHA-256: ${artifact.sha256}`;
      $('upload-receipt').hidden = false;
    }
  }
  const body = buildSubmission(raw, config, uploaded?.artifact);
  try {
    await api('/api/cases', {method:'POST', body});
    const saved = await api('/api/cases/' + encodeURIComponent(raw.case_id));
    if (!submissionMatches(body, saved)) throw new Error('Saved input differs');
    adopt(saved, saved.state.execution_state === 'AWAITING_INPUT_CONFIRMATION'
      ? 'Claim saved. Check the extracted invoice below and explicitly confirm it.' : 'Claim saved and intake validated. No investigation has started.');
    await refreshCases();
  } catch (error) {
    // Intake has no blind repeat-create. A lost response or ID conflict must be
    // reconciled against the exact original values before adopting saved state.
    if (!(error instanceof ApiFailure) || error.status === 409 || error.status >= 500) uncertain = {kind:'submit', body};
    throw error;
  }
}

async function confirmInvoice() {
  if (!$('confirm-reviewed').checked) throw new InputError([{path:'confirmation', message:'Confirm that you reviewed the values against the original PDF.'}]);
  const body = buildConfirmation(detail, readInvoice(), $('discrepancy-note').value);
  attemptedConfirmation = confirmationAttempt(attemptedConfirmation, body, () => 'confirm-' + crypto.randomUUID());
  await sendConfirmation(attemptedConfirmation.body);
}

async function sendConfirmation(body) {
  try {
    await api(`/api/cases/${encodeURIComponent(body.case_id)}/confirm`, {method:'POST', body});
    const saved = await api('/api/cases/' + encodeURIComponent(body.case_id));
    adopt(saved, 'Invoice confirmation saved. The current saved state is shown; no investigation has started from this page.');
    await refreshCases();
  } catch (error) {
    if (!(error instanceof ApiFailure) || error.status >= 500) uncertain = {kind:'confirm', body};
    throw error;
  }
}

function nextInvoice() {
  try { claimFields(readForm(), config); clearErrors(); intakeStage = 'invoice'; updateView(); $('invoice-heading').scrollIntoView({block:'start'}); }
  catch (error) { showError(error); }
}
form.addEventListener('submit', event => {
  event.preventDefault();
  if (intakeStage === 'details') { nextInvoice(); return; }
  if (!detail && !uncertain && intakeStage === 'invoice') task(submitClaim);
});
$('confirm-invoice').addEventListener('click', () => { if (!uncertain) task(confirmInvoice); });
form.addEventListener('input', event => {
  if (!detail || awaiting()) dirty = true;
  if (awaiting() && event.target.closest('#invoice-editor')) $('confirm-reviewed').checked = false;
  updateView();
});
form.addEventListener('change', event => {
  if (awaiting() && event.target.closest('#invoice-editor')) $('confirm-reviewed').checked = false;
  updateView();
});
$('case-id').addEventListener('input', () => { uploaded = null; $('upload-receipt').hidden = true; });
$('pdf-file').addEventListener('change', () => {
  uploaded = null; $('upload-receipt').hidden = true;
  const file = $('pdf-file').files[0];
  $('file-description').textContent = file ? `Selected: ${file.name} · ${file.size.toLocaleString()} bytes. The server will validate the PDF.`
    : 'Choose one PDF. No file has been uploaded yet.';
});
$('add-line').addEventListener('click', () => {
  if (!editableInvoice() || busy) return;
  const invoice = readInvoice();
  if (invoice.line_items.length >= 100) return;
  const used = new Set(invoice.line_items.map(item => item.line_id));
  let next = 1; while (used.has('L' + next)) next++;
  invoice.line_items.push({line_id:'L' + next}); setInvoice(invoice); $('confirm-reviewed').checked = false; dirty = true; clearErrors(); updateView();
});
$('intake-view').addEventListener('click', () => setView('intake'));
$('investigation-view').addEventListener('click', () => setView('investigation'));
$('continue-investigation').addEventListener('click', () => setView('investigation'));
$('next-invoice').addEventListener('click', nextInvoice);
$('back-to-details').addEventListener('click', () => { intakeStage = 'details'; clearErrors(); updateView(); });
$('toggle-saved').addEventListener('click', () => { libraryOpen = !libraryOpen; updateView(); });
$('start-sample').addEventListener('click', () => guardChanges(() => task(async () => {
  if (devCases.some(item => item.source_case_id === 'DEV-009')) { $('dev-case').value = 'DEV-009'; await devCase(); }
  else example();
})));
$('start-blank').addEventListener('click', () => guardChanges(() => {
  newClaim(); intakeStage = 'details'; $('case-id').value = 'practice-' + crypto.randomUUID().slice(0,8);
  dirty = true; $('event-details').open = true; updateView(); $('narrative').focus();
}));
$('new-claim').addEventListener('click', () => guardChanges(newClaim));
$('load-example').addEventListener('click', () => guardChanges(example));
$('load-dev-case').addEventListener('click', () => guardChanges(() => task(devCase)));
$('load-case-form').addEventListener('submit', event => {
  event.preventDefault(); const caseId = $('load-case-id').value;
  guardChanges(() => task(() => loadCase(caseId)));
});
$('refresh-cases').addEventListener('click', () => task(refreshCases));
$('previous-cases').addEventListener('click', () => task(async () => { if (page) page--; await refreshCases(); }));
$('next-cases').addEventListener('click', () => task(async () => { if (hasNext) page++; await refreshCases(); }));
$('check-saved').addEventListener('click', () => task(async () => {
  const attempt = uncertain;
  if (!attempt) return;
  if (attempt.kind === 'confirm') return sendConfirmation(attempt.body);
  let saved;
  try { saved = await api('/api/cases/' + encodeURIComponent(attempt.body.claim.case_id)); }
  catch (error) {
    if (error instanceof ApiFailure && error.status === 404) {
      uncertain = null;
      notice('No saved claim exists for this ID. Your values are unchanged; you can retry saving them.');
      return;
    }
    throw error;
  }
  if (!submissionMatches(attempt.body, saved)) {
    uncertain = null;
    throw new InputError([{path:'case_id', message:'This ID belongs to a saved claim with different values. Your input has been kept. Choose a different case ID, or explicitly load the saved case.'}]);
  }
  adopt(saved, 'These exact claim values are saved. The current saved state has been loaded.');
  await refreshCases();
}));
$('keep-editing').addEventListener('click', () => { deferred = null; $('discard-dialog').close(); writeLocation(); });
$('discard-changes').addEventListener('click', () => {
  const action = deferred; deferred = null; investigation.s.reviewDirty=false; $('discard-dialog').close(); if (action) action();
});
$('discard-dialog').addEventListener('cancel', () => { deferred = null; writeLocation(); });

// Real fragment navigation is an explicit read of a bookmarked case/run, not a
// start. Programmatic replaceState does not fire hashchange or loop into this.
window.addEventListener('hashchange', () => {
  const params = new URLSearchParams(location.hash.slice(1));
  const caseId = params.get('case');
  if (!caseId || busy || progressBusy) { writeLocation(); return; }
  guardChanges(async () => {
    const succeeded = await task(() => loadCase(caseId));
    if (!succeeded) writeLocation();
  });
});
document.querySelector('.skip-link').addEventListener('click', event => {
  event.preventDefault(); $('main').focus(); $('main').scrollIntoView({block:'start'});
});

window.addEventListener('beforeunload', event => { if (dirty || uncertain || investigation.s.uncertain || investigation.s.reviewDirty) { event.preventDefault(); event.returnValue = ''; } });


function writeLocation(selection = investigation.s.selection) {
  if (!detail) { history.replaceState(null, '', location.pathname); return; }
  const params = new URLSearchParams({case:detail.state.case_id});
  if (view === 'investigation') params.set('view', view);
  if (selection.runId) params.set('run', selection.runId);
  if (selection.jobId) params.set('job', selection.jobId);
  history.replaceState(null, '', '#' + params.toString());
}

function setView(next) {
  view = next === 'investigation' && detail ? next : 'intake';
  $('intake-content').hidden = view !== 'intake';
  $('investigation-content').hidden = view !== 'investigation';
  $('intake-view').setAttribute('aria-pressed', String(view === 'intake'));
  $('investigation-view').setAttribute('aria-pressed', String(view === 'investigation'));
  $('notice').hidden = view !== 'intake' || !$('notice').textContent;
  clearErrors(); investigation.setVisible(view === 'investigation'); writeLocation();
  updateView();
}

function syncCase(saved) {
  if (!detail || saved.state.case_id !== detail.state.case_id || dirty) return;
  const changed = saved.state.version !== detail.state.version;
  detail = saved;
  if (changed) {
    setClaim(saved.claim, saved.declarations);
    setInvoice(saved.confirmed_invoice || saved.draft?.invoice || saved.claim.invoice || {});
    renderExtraction();
    notice('Saved case state updated. The investigation view shows run progress.');
    refreshCases();
  }
  context(); updateView();
}

async function initialize() {
  setInvoice(); context(); updateView();
  for (const id of ['case-id','incident-time','incident-timezone','latitude','longitude','narrative','stated-total']) $(id).setAttribute('aria-required', 'true');
  try {
    config = await api('/api/config');
    if (!config || !idPattern.test(config.policy_id) || !config.policy_version || !Number.isSafeInteger(config.upload_max_bytes)) throw new Error('Invalid server configuration');
    $('environment').textContent = config.offline ? 'Offline demo · Synthetic data only' : 'Course model · Synthetic data only';
    $('policy').textContent = `${config.policy_id} / ${config.policy_version}`;
    $('upload-limit').textContent = `${config.upload_max_bytes / 1048576} MiB`;
    await loadDevCaseList();
    await refreshCases();
    const params = new URLSearchParams(location.hash.slice(1));
    if (params.has('case')) await task(() => loadCase(params.get('case')));
  } catch (error) {
    config = null; $('environment').textContent = 'Local server unavailable';
    showError(error);
    $('error-description').append(document.createTextNode(' Reconnect the local server and reload this page.'));
  } finally { updateView(); }
}
initialize();
