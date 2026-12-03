import {mountInvestigation} from './progress-view.mjs';
import {selectionFromHash} from './progress-state.mjs';
import {InputError, idPattern, buildSubmission, claimFields, buildConfirmation, confirmationAttempt,
  submissionMatches, issuesFromApi, validatePdf, invoiceValues, incidentWallTime, incidentOffsets,
  propertyAddresses, propertyAddressFor, copiedClaim} from './intake.mjs';

const $ = id => document.getElementById(id);
const form = $('claim-form');
let config = null, detail = null, dirty = false, busy = false, uploaded = null;
let attemptedConfirmation = null, uncertain = null, deferred = null;
let page = 0, hasNext = false, view = 'intake', progressBusy = false, listGeneration = 0, devCases = [];
let intakeStage = 'welcome', libraryOpen = false;
let originalIncident = null;
let addressMatches = [], demoPropertyAddress = '';
const investigation = mountInvestigation({api, caseChanged:syncCase, selected:writeLocation, guardChanges,
  busyChanged:value => { progressBusy = value; updateView(); }});
const pageSize = 6;
const commonIds = ['incident-date', 'property-address', 'narrative',
  'period-start', 'period-end', 'coverage-limit', 'deductible'];
const incidentSelects = ['incident-hour', 'incident-minute', 'incident-period', 'incident-timezone'];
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
      INVALID_INPUT:'The server rejected one or more fields. Check the highlighted fields.',
      ADDRESS_LOOKUP_UNAVAILABLE:'Address lookup is temporarily unavailable. Try again shortly.',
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
function liveAddressLookup() { return config?.address_lookup === 'PHOTON'; }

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
  $('copy-claim').hidden = !saved;
  $('copy-claim').disabled = locked || !config;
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
  $('live-address-lookup').hidden = saved || !liveAddressLookup();
  for (const id of commonIds) $(id).readOnly = saved;
  for (const id of [...incidentSelects, 'incident-occurrence']) $(id).disabled = saved;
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
  $('save-claim').textContent = locked && !saved ? 'Saving…' : mode() === 'PDF_UPLOAD' ? 'Upload invoice →' : 'Save claim →';
  $('confirm-invoice').hidden = !pending;
  $('confirm-invoice').disabled = locked || !config || !!uncertain;
  $('confirm-invoice').textContent = locked && pending ? 'Confirming…' : 'Confirm invoice →';
  for (const id of ['new-claim', 'refresh-cases', 'load-case', 'load-example', 'check-saved', 'dev-case', 'load-dev-case']) $(id).disabled = locked || !config;
  $('load-example').hidden = saved;
  $('dev-case-picker').hidden = saved || !devCases.length;
  document.querySelectorAll('.steps li').forEach((step, index) => {
    const stage = ['AWAITING_REVIEW','COMPLETED'].includes(detail?.state.execution_state) ? 2
      : saved && !pending ? 1 : 0;
    const active = index === stage;
    step.classList.toggle('active', active);
    step.classList.toggle('complete', index < stage);
    if (active) step.setAttribute('aria-current', 'step'); else step.removeAttribute('aria-current');
  });
  $('workspace-title').textContent = welcome ? 'Roof claim review' : view === 'investigation'
    ? 'Claim check' : intakeStage === 'invoice' ? 'Repair bill' : 'Claim details';
  $('workspace-intro').textContent = welcome ? 'Review wind-related roof damage claims.' : '';
  const canContinue = saved && !pending && view === 'intake';
  $('continue-investigation').closest('.next-step').hidden = !canContinue;
  $('continue-investigation').hidden = !canContinue;
  $('continue-investigation').disabled = locked;
  $('previous-cases').disabled = locked || !config || page === 0;
  $('next-cases').disabled = locked || !config || !hasNext;
  for (const button of $('saved-cases').querySelectorAll('button')) button.disabled = locked || !config;
  $('reconcile-panel').hidden = !uncertain;
  $('check-saved').textContent = uncertain?.kind === 'confirm' ? 'Retry the same confirmation' : 'Check saved claim';
  $('reconcile-message').textContent = uncertain?.kind === 'confirm'
    ? 'The confirmation response was interrupted. Retry the same approved values safely with the same saved action ID; your current edits will be kept if it fails.'
    : 'Your save could not be verified. Check whether these exact values were saved before retrying.';
  $('narrative-count').textContent = `${$('narrative').value.length.toLocaleString()} / 4,000`;
  $('invoice-heading').textContent = saved ? (pending ? 'Verify the extracted values' : 'Saved invoice values') : 'Invoice details';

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

function readIncident() {
  return {incident_date:$('incident-date').value, incident_hour:$('incident-hour').value,
    incident_minute:$('incident-minute').value, incident_period:$('incident-period').value,
    incident_timezone:$('incident-timezone').value, incident_occurrence:$('incident-occurrence').value};
}

function refreshIncidentOccurrences() {
  const raw = readIncident();
  const wallTime = incidentWallTime(raw);
  const offsets = incidentOffsets(wallTime, raw.incident_timezone);
  const select = $('incident-occurrence');
  $('incident-occurrence-field').hidden = offsets.length < 2;
  select.replaceChildren();
  if (offsets.length < 2) return;
  select.add(new Option('Choose an occurrence', ''));
  offsets.forEach((offset, i) => select.add(new Option(
    `${i === 0 ? 'First' : 'Second'} occurrence (UTC${offset})`, offset)));
  if (originalIncident?.incident_timezone === raw.incident_timezone &&
    originalIncident.incident_time?.startsWith(wallTime + ':')) {
    const originalOffset = originalIncident.incident_time.slice(-6);
    if (offsets.includes(originalOffset)) select.value = originalOffset;
  }
}

function readForm() {
  return {case_id:$('case-id').value, ...readIncident(), originalIncident,
    property_address:$('property-address').value,
    live_address_lookup:liveAddressLookup(), demo_property_address:demoPropertyAddress,
    address_match:selectedAddress,
    narrative:$('narrative').value, input_mode:mode(), invoice:readInvoice(),
    declarations_enabled:$('declarations-enabled').checked,
    declarations:{policy_period_start:$('period-start').value, policy_period_end:$('period-end').value,
      coverage_a_limit:$('coverage-limit').value, deductible_all_perils:$('deductible').value}};
}

// Live mode only: the property address input is a combobox. Typing asks the
// server (which asks Photon) for suggestions after a short pause; choosing one
// keeps its coordinates. Any later edit clears the choice, and claimFields in
// intake.mjs only accepts coordinates whose label still matches the input.
let selectedAddress = null, activeSuggestion = -1, suggestTimer = 0, suggestController = null;
function closeSuggestions() {
  clearTimeout(suggestTimer); suggestController?.abort();
  addressMatches = [];
  renderSuggestions();
}
function clearAddressMatches() {
  closeSuggestions();
  selectedAddress = null;
  $('address-status').textContent = '';
}
function renderSuggestions(active = -1) {
  activeSuggestion = active;
  const list = $('address-suggestions'), input = $('property-address');
  list.replaceChildren(...addressMatches.map((match, index) => {
    const option = node('li', match.address);
    option.id = 'address-option-' + index;
    option.setAttribute('role', 'option');
    option.setAttribute('aria-selected', String(index === active));
    // mousedown keeps focus in the input, so blur does not close the list first.
    option.addEventListener('mousedown', event => { event.preventDefault(); chooseAddress(index); });
    return option;
  }));
  list.hidden = !addressMatches.length;
  if (liveAddressLookup()) input.setAttribute('aria-expanded', String(!list.hidden));
  if (active >= 0) {
    input.setAttribute('aria-activedescendant', 'address-option-' + active);
    $('address-option-' + active).scrollIntoView({block:'nearest'});
  } else input.removeAttribute('aria-activedescendant');
}
function chooseAddress(index) {
  const match = addressMatches[index];
  closeSuggestions();
  $('property-address').value = match.address;
  selectedAddress = match;
  $('address-status').textContent = 'Address selected.';
}
function suggestAddresses() {
  clearAddressMatches();
  const address = $('property-address').value.trim();
  if (!liveAddressLookup() || $('property-address').readOnly || address.length < 5) return;
  suggestTimer = setTimeout(async () => {
    const controller = suggestController = new AbortController();
    try {
      const matches = await api('/api/address-lookup', {method:'POST', body:{address}, signal:controller.signal});
      if (controller.signal.aborted) return;
      addressMatches = matches;
      renderSuggestions();
      $('address-status').textContent = matches.length
        ? `${matches.length} ${matches.length === 1 ? 'suggestion' : 'suggestions'}. Use the arrow keys or click to choose one.`
        : 'No matching US address yet. Keep typing the street, city, state or ZIP code.';
    } catch (error) {
      if (controller.signal.aborted) return;
      $('address-status').textContent = error?.value?.code === 'ADDRESS_LOOKUP_UNAVAILABLE'
        ? 'Address suggestions are unavailable right now. Try again shortly.'
        : 'Address suggestions could not be loaded. Keep typing to try again.';
    }
  }, 300);
}
function addressKeys(event) {
  const count = addressMatches.length;
  if ($('address-suggestions').hidden || !count) return;
  if (event.key === 'ArrowDown') renderSuggestions((activeSuggestion + 1) % count);
  else if (event.key === 'ArrowUp') renderSuggestions(activeSuggestion <= 0 ? count - 1 : activeSuggestion - 1);
  else if (event.key === 'Enter' && activeSuggestion >= 0) chooseAddress(activeSuggestion);
  else if (event.key === 'Escape') closeSuggestions();
  else return;
  event.preventDefault();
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
  for (const [id, key] of [['case-id','case_id'], ['narrative','narrative']]) $(id).value = claim[key] || '';
  const {incident_time, incident_timezone} = claim;
  originalIncident = {incident_time, incident_timezone};
  const [date, time] = (incident_time || '').split('T');
  const hour = time ? Number(time.slice(0, 2)) : null;
  $('incident-date').value = date;
  $('incident-hour').value = hour === null ? '' : String(hour % 12 || 12);
  $('incident-minute').value = time?.slice(3, 5) || '';
  $('incident-period').value = hour === null || hour < 12 ? 'AM' : 'PM';
  const zoneSelect = $('incident-timezone');
  // Valid saved aliases may be omitted from the browser's primary zone list.
  if (incident_timezone && ![...zoneSelect.options].some(option => option.value === incident_timezone)) {
    zoneSelect.add(new Option(incident_timezone, incident_timezone));
  }
  zoneSelect.value = incident_timezone || '';
  refreshIncidentOccurrences();
  const address = propertyAddressFor(claim.location);
  clearAddressMatches();
  demoPropertyAddress = detail ? '' : address;
  $('property-address').value = address || (detail && claim.location ? 'Address unavailable for this saved location' : '');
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
    ? 'Compare the extracted values with the original PDF before confirming.'
    : 'Confirmed values are shown below.';
  if (detail.artifact) {
    lines.append(node('div', `Private PDF · ${detail.artifact.page_count} page(s) · ${detail.artifact.size_bytes.toLocaleString()} bytes\nArtifact: ${detail.artifact.artifact_id}\nSHA-256: ${detail.artifact.sha256}`, 'receipt'));
  }
  const list = node('ul');
  for (const gap of draft.gaps) list.append(node('li', (awaiting() ? 'Needs completion: ' : 'Original extraction gap: ') + gap));
  for (const warning of draft.warnings) list.append(node('li', warning));
  for (const p of draft.pages) {
    lines.append(node('p', `Page ${p.page_number}: ${p.text_chars} extracted characters`, 'muted'));
    if (p.has_images) list.append(node('li', `Page ${p.page_number} contains images. Check for missing text.`));
  }
  if (draft.security_signals.length) list.append(node('li', 'Document text requires security review.'));
  if (list.childElementCount) diagnostics.append(list);
  for (const source of draft.fields) lines.append(node('div', `Page ${source.page_number} · ${source.field}\n${source.line_text}`, 'source-line'));
  if (!draft.fields.length) lines.append(node('p', 'No source lines were extracted. Enter the invoice values manually and explain the gaps.'));
}

function context() {
  const target = $('case-context'); target.replaceChildren();
  $('context-title').textContent = detail ? detail.state.case_id : 'New claim';
  if (detail) {
    const queued = investigation.s.active?.case_id === detail.state.case_id && detail.state.execution_state === 'VALIDATED';
    target.append(node('span', queued ? 'Investigation queued / starting' : states[detail.state.execution_state] || detail.state.execution_state, 'state-pill'));
    target.append(node('p', `Saved version ${detail.state.version} · ${detail.state.input_mode === 'PDF_UPLOAD' ? 'PDF invoice' : 'Structured invoice'}\nPolicy ${detail.claim.policy_id} / ${detail.claim.policy_version}`, 'case-metadata'));
    if (awaiting()) target.append(node('p', 'Confirm the draft invoice to continue.', 'muted'));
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
  adopt(saved, 'Saved claim loaded.');
}

function newClaim() {
  intakeStage = 'welcome'; libraryOpen = false;
  detail = null; uploaded = null; attemptedConfirmation = null; uncertain = null;
  investigation.bind(null, config); setView('intake');
  originalIncident = null;
  demoPropertyAddress = '';
  clearAddressMatches();
  form.reset(); refreshIncidentOccurrences(); setInvoice();
  $('upload-receipt').replaceChildren(); $('upload-receipt').hidden = true;
  $('file-description').textContent = '';
  history.replaceState(null, '', location.pathname); dirty = false;
  clearErrors(); notice(''); context(); updateView(); $('start-blank').focus();
}

function copyClaim() {
  const copy = copiedClaim(detail, crypto.randomUUID().slice(0, 8));
  const source = detail.claim.case_id;
  newClaim();
  setClaim(copy.claim, copy.declarations);
  setInvoice(copy.invoice);
  // Catalog locations resolve through the demo address (set by setClaim). Any other
  // saved location keeps its exact coordinates as a pre-selected live match.
  if (!$('property-address').value && liveAddressLookup() && copy.claim.location) {
    const {latitude, longitude} = copy.claim.location;
    selectedAddress = {address:`Copied location ${latitude}, ${longitude}`, location:copy.claim.location};
    $('property-address').value = selectedAddress.address;
  }
  dirty = true; intakeStage = 'details';
  notice(`Copied from ${source}. Edit and save as a new claim; ${source} stays unchanged.`);
  updateView();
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
  intakeStage = 'details'; dirty = true; notice(''); updateView();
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
  notice(''); updateView();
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
      ? 'Claim saved. Review and confirm the extracted invoice.' : 'Claim saved.');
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
    adopt(saved, 'Invoice confirmed.');
    await refreshCases();
  } catch (error) {
    if (!(error instanceof ApiFailure) || error.status >= 500) uncertain = {kind:'confirm', body};
    throw error;
  }
}

function nextInvoice() {
  try {
    // Saved claim details are read-only and may use a location outside the demo catalog.
    if (!detail) claimFields(readForm(), config);
    clearErrors(); intakeStage = 'invoice'; updateView(); $('invoice-heading').scrollIntoView({block:'start'});
  }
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
for (const id of ['incident-date', ...incidentSelects]) {
  $(id).addEventListener('input', refreshIncidentOccurrences);
}
$('property-address').addEventListener('input', suggestAddresses);
$('property-address').addEventListener('keydown', addressKeys);
$('property-address').addEventListener('blur', closeSuggestions);
$('pdf-file').addEventListener('change', () => {
  uploaded = null; $('upload-receipt').hidden = true;
  const file = $('pdf-file').files[0];
  $('file-description').textContent = file ? `${file.name} · ${file.size.toLocaleString()} bytes`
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
$('copy-claim').addEventListener('click', () => guardChanges(copyClaim));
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
    // A confirmed collision can use a new ID without losing the current draft.
    const prefix = attempt.body.claim.case_id.slice(0, -8);
    $('case-id').value = prefix + crypto.randomUUID().slice(0, 8);
    uploaded = null; $('upload-receipt').hidden = true;
    uncertain = null;
    notice('The first case ID belongs to another claim. A new ID was assigned and your draft was kept. Save again to use it.');
    return;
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
  $('property-address-options').replaceChildren(...propertyAddresses.map(address => new Option(address, address)));
  for (let hour = 1; hour <= 12; hour++) $('incident-hour').add(new Option(String(hour), String(hour)));
  for (let minute = 0; minute < 60; minute++) {
    const value = String(minute).padStart(2, '0');
    $('incident-minute').add(new Option(value, value));
  }
  const commonZones = ['America/New_York', 'America/Chicago', 'America/Denver', 'America/Phoenix',
    'America/Los_Angeles', 'America/Anchorage', 'Pacific/Honolulu', 'UTC'];
  for (const zone of new Set([...commonZones, ...(Intl.supportedValuesOf?.('timeZone') || [])])) {
    $('incident-timezone').add(new Option(zone.replaceAll('_', ' '), zone));
  }
  setInvoice(); context(); updateView();
  for (const id of ['incident-date', ...incidentSelects,'property-address','narrative','stated-total']) $(id).setAttribute('aria-required', 'true');
  try {
    config = await api('/api/config');
    if (!config || !idPattern.test(config.policy_id) || !config.policy_version || !Number.isSafeInteger(config.upload_max_bytes)) throw new Error('Invalid server configuration');
    if (liveAddressLookup()) {
      const input = $('property-address');
      input.removeAttribute('list');
      input.setAttribute('role', 'combobox');
      input.setAttribute('aria-autocomplete', 'list');
      input.setAttribute('aria-controls', 'address-suggestions');
      input.setAttribute('aria-expanded', 'false');
      input.placeholder = 'Start typing a US street address';
      $('property-address-help').textContent = 'Type part of the address, then choose a suggestion.';
    }
    $('environment').textContent = config.offline ? 'Offline demo · Synthetic claims' : 'Course model · Synthetic claims';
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
