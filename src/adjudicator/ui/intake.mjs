/* Pure intake builders. Financial strings stay strings; the server is authoritative. */
export class InputError extends Error {
  constructor(issues) { super('Check the highlighted fields.'); this.issues = issues; }
}

export const idPattern = /^[A-Za-z0-9_-]{3,64}$/;
const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
const text = value => value == null ? '' : String(value);
const issue = (issues, path, message) => issues.push({path, message});

// Labels for the exact development weather fixture points. Each is a real public
// (non-residential) OpenStreetMap address within about 600 m of the point; the claim
// keeps the exact fixture coordinates, not the building's own position.
// shortcut: Port Mansfield has no numbered OSM address nearby, so it is a street only.
const demoLocations = {
  '901 Bagby Street, Houston, TX 77002': [29.76, -95.37],
  'Mansfield Drive, Port Mansfield, TX 78598': [26.55, -97.43],
  '1321 Commerce Street, Dallas, TX 75202': [32.78, -96.8],
  '1019 West 6th Street, Freeport, TX 77541': [28.95, -95.36],
  '205 Border Street, Orange, TX 77630': [30.09, -93.74],
  '507 South Austin Street, Rockport, TX 78382': [28.02, -97.05],
  '200 East 8th Street, Austin, TX 78701': [30.27, -97.74],
};
export const propertyAddresses = Object.freeze(Object.keys(demoLocations));

export function propertyAddressFor(location) {
  return propertyAddresses.find(address => {
    const [latitude, longitude] = demoLocations[address];
    return latitude === location?.latitude && longitude === location?.longitude;
  }) || '';
}

// "Copy to new claim" (app.mjs): saved claims are immutable, so a copy becomes a new,
// unsaved structured-entry claim. Only human-confirmed invoice values are copied; an
// unconfirmed PDF draft is not, so copying never skips the confirmation gate.
export function copiedClaim(detail, suffix) {
  const base = detail.claim.case_id.replace(/-[0-9a-f]{8}$/, '').slice(0, 55);
  const {invoice: _saved, ...claim} = detail.claim;
  return {claim:{...claim, case_id:`${base}-${suffix}`, input_mode:'STRUCTURED_ENTRY'},
    declarations:detail.declarations ?? null,
    invoice:detail.confirmed_invoice || detail.claim.invoice || {}};
}
export function canonicalDecimal(value) {
  if (value == null || value === '') return null;
  const [whole, fraction = ''] = String(value).split('.');
  const tail = fraction.replace(/0+$/, '');
  return (whole.replace(/^0+(?=\d)/, '') || '0') + (tail ? '.' + tail : '');
}

function decimal(value, path, issues, {optional = false, places = 2, digits = 12, positive = false, rate = false} = {}) {
  const raw = text(value);
  if (raw === '' && optional) return null;
  if (!/^\d+(?:\.\d+)?$/.test(raw)) {
    issue(issues, path, 'Enter a nonnegative decimal using a dot, without commas, signs or exponents.');
    return raw;
  }
  const [whole, fraction = ''] = raw.split('.');
  if (fraction.length > places || (whole.replace(/^0+/, '').length || 1) > digits - places) {
    issue(issues, path, `Use at most ${digits - places} whole digits and ${places} decimal places; values are never rounded.`);
  }
  const canonical = canonicalDecimal(raw);
  if (positive && canonical === '0') issue(issues, path, 'Quantity must be greater than zero.');
  if (rate && (Number(whole) > 1 || (canonical.startsWith('1.') && /[1-9]/.test(fraction)))) {
    issue(issues, path, 'Use a fraction from 0 to 1 (for example, 0.0825 for 8.25%).');
  }
  return raw;
}

function bounded(value, path, issues, min, max, optional = false) {
  const raw = text(value);
  if (optional && raw === '') return null;
  if (raw.length < min || raw.length > max || !raw.trim()) {
    issue(issues, path, `Enter ${min}–${max} characters.`);
  }
  return raw;
}

export function validDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split('-').map(Number);
  if (year < 1) return false;
  const stamp = new Date(0);
  stamp.setUTCFullYear(year, month - 1, day);
  stamp.setUTCHours(0, 0, 0, 0);
  return stamp.getUTCFullYear() === year && stamp.getUTCMonth() === month - 1 && stamp.getUTCDate() === day;
}

export function incidentWallTime(raw, issues = []) {
  const {incident_date: date, incident_hour: hour, incident_minute: minute, incident_period: period} = raw;
  const firstIssue = issues.length;
  if (!validDate(date)) issue(issues, 'incident_date', 'Choose a valid calendar date.');
  if (!/^(?:[1-9]|1[0-2])$/.test(hour)) issue(issues, 'incident_hour', 'Choose an hour from 1 to 12.');
  if (!/^[0-5]\d$/.test(minute)) issue(issues, 'incident_minute', 'Choose the minute.');
  if (!['AM', 'PM'].includes(period)) issue(issues, 'incident_period', 'Choose AM or PM.');
  if (issues.length !== firstIssue) return '';
  const hour24 = Number(hour) % 12 + (period === 'PM' ? 12 : 0);
  return date + 'T' + String(hour24).padStart(2, '0') + ':' + minute;
}

export function incidentOffsets(wallTime, timezone) {
  if (!wallTime || !timezone) return [];
  let formatter;
  try { formatter = new Intl.DateTimeFormat('en', {timeZone: timezone, timeZoneName: 'longOffset'}); }
  catch { return []; }
  function offsetAt(instant) {
    const part = formatter.formatToParts(instant).find(part => part.type === 'timeZoneName');
    return part.value.slice(3) || '+00:00';
  }
  // Probe both sides of a possible clock change and keep only offsets that map
  // the chosen local minute back to itself. Sort repeats by actual instant.
  const wallUtc = Date.parse(wallTime + ':00Z');
  const day = 86400000;
  const offsets = new Set([offsetAt(wallUtc - day), offsetAt(wallUtc), offsetAt(wallUtc + day)]);
  const instant = offset => Date.parse(wallTime + ':00' + offset);
  return [...offsets].filter(offset => /^[+-]\d{2}:\d{2}$/.test(offset) && offsetAt(instant(offset)) === offset)
    .sort((a, b) => instant(a) - instant(b));
}

export function buildInvoice(raw, prefix = 'invoice') {
  const issues = [];
  const items = raw.line_items || [];
  if (items.length < 1 || items.length > 100) issue(issues, prefix + '.line_items', 'Provide 1–100 invoice lines.');
  const seen = new Set();
  const line_items = items.map((item, index) => {
    const path = `${prefix}.line_items.${index}`;
    const line_id = bounded(item.line_id, path + '.line_id', issues, 1, 32);
    if (seen.has(line_id)) issue(issues, path + '.line_id', 'Each line ID must be unique.');
    seen.add(line_id);
    return {line_id, description: bounded(item.description, path + '.description', issues, 1, 500),
      quantity: decimal(item.quantity, path + '.quantity', issues, {places: 4, positive: true}),
      unit: bounded(item.unit, path + '.unit', issues, 1, 32, true),
      unit_price: decimal(item.unit_price, path + '.unit_price', issues, {places: 4}),
      stated_amount: decimal(item.stated_amount, path + '.stated_amount', issues)};
  });
  const result = {currency: 'USD', line_items};
  for (const key of ['stated_subtotal', 'stated_tax_amount', 'discount_amount', 'stated_total']) {
    result[key] = decimal(raw[key], prefix + '.' + key, issues, {optional: key !== 'stated_total'});
  }
  result.tax_rate = decimal(raw.tax_rate, prefix + '.tax_rate', issues, {optional: true, places: 6, digits: 7, rate: true});
  result.discount_timing = raw.discount_timing || null;
  if (result.discount_timing !== null && !['BEFORE_TAX', 'AFTER_TAX'].includes(result.discount_timing)) {
    issue(issues, prefix + '.discount_timing', 'Choose the stated discount timing or leave it unknown.');
  }
  if (issues.length) throw new InputError(issues);
  return result;
}

export function claimFields(raw, config) {
  const issues = [];
  if (!config || !idPattern.test(config.policy_id) || !config.policy_version) {
    throw new InputError([{path: 'policy', message: 'The verified policy configuration is unavailable. Reconnect before saving.'}]);
  }
  const case_id = text(raw.case_id);
  if (!idPattern.test(case_id)) issue(issues, 'case_id', 'Use 3–64 letters, digits, underscores or hyphens.');
  const incident_timezone = text(raw.incident_timezone);
  let timezoneValid = false;
  try {
    timezoneValid = incident_timezone.length >= 2 && incident_timezone.length <= 64 &&
      !!new Intl.DateTimeFormat('en', {timeZone: incident_timezone}).resolvedOptions().timeZone;
  } catch { /* The field error below covers unsupported zones. */ }
  if (!timezoneValid) issue(issues, 'incident_timezone', 'Choose the time zone at the incident location.');
  const wallTime = incidentWallTime(raw, issues);
  let incident_time = '';
  if (wallTime && timezoneValid) {
    const original = raw.originalIncident;
    const originalOffset = original?.incident_time?.match(/(Z|[+-]\d{2}:\d{2})$/)?.[1]?.replace('Z', '+00:00');
    if (originalOffset && original.incident_timezone === incident_timezone && original.incident_time.startsWith(wallTime + ':')
      && (!raw.incident_occurrence || raw.incident_occurrence === originalOffset)) {
      // Retain saved seconds, fractional precision and the exact fall-back occurrence.
      incident_time = original.incident_time;
    } else {
      const offsets = incidentOffsets(wallTime, incident_timezone);
      if (!offsets.length) issue(issues, 'incident_hour', 'This time does not occur in the selected time zone. Check the date and time.');
      else if (offsets.length > 1 && !offsets.includes(raw.incident_occurrence)) {
        issue(issues, 'incident_occurrence', 'Choose the first or second occurrence of this time.');
      } else incident_time = wallTime + ':00' + (offsets.length === 1 ? offsets[0] : raw.incident_occurrence);
    }
  }
  const enteredAddress = text(raw.property_address).trim().replace(/\s+/g, ' ').toLowerCase();
  const demo = !raw.live_address_lookup || raw.property_address === raw.demo_property_address;
  const matchedAddress = demo && propertyAddresses.find(address => address.toLowerCase() === enteredAddress);
  const selected = raw.address_match?.address === raw.property_address ? raw.address_match?.location : null;
  const [latitude, longitude] = demo ? demoLocations[matchedAddress] || [] : [selected?.latitude, selected?.longitude];
  const location = {latitude, longitude};
  if (!Number.isFinite(latitude) || Math.abs(latitude) > 90
    || !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
    issue(issues, 'property_address', demo ? 'Choose a matching demo address from the suggestions.'
      : 'Choose a suggested address for the property.');
  }
  const narrative = bounded(raw.narrative, 'narrative', issues, 10, 4000);
  const claim = {case_id, policy_id: config.policy_id, policy_version: config.policy_version,
    incident_time, incident_timezone, location, narrative};
  let declarations = null;
  if (raw.declarations_enabled) {
    const d = raw.declarations || {};
    for (const key of ['policy_period_start', 'policy_period_end']) {
      if (text(d[key]) && !validDate(text(d[key]))) issue(issues, 'declarations.' + key, 'Enter a valid calendar date.');
    }
    if (d.policy_period_start && d.policy_period_end && d.policy_period_end <= d.policy_period_start) issue(issues, 'declarations.policy_period_end', 'The end date must be after the start date.');
    declarations = {case_id, policy_period_start: d.policy_period_start || null, policy_period_end: d.policy_period_end || null,
      coverage_a_limit: decimal(d.coverage_a_limit, 'declarations.coverage_a_limit', issues, {optional: true}),
      deductible_all_perils: decimal(d.deductible_all_perils, 'declarations.deductible_all_perils', issues, {optional: true})};
  }
  if (issues.length) throw new InputError(issues);
  return {claim, declarations};
}

export function buildSubmission(raw, config, artifact = null) {
  const body = claimFields(raw, config);
  if (raw.input_mode === 'STRUCTURED_ENTRY') {
    body.claim.input_mode = raw.input_mode;
    body.claim.invoice = buildInvoice(raw.invoice);
  } else if (raw.input_mode === 'PDF_UPLOAD') {
    if (!artifact || artifact.case_id !== body.claim.case_id || !/^art_[a-f0-9]{32}$/.test(artifact.artifact_id)) {
      throw new InputError([{path: 'file', message: 'Upload a PDF for this case before saving.'}]);
    }
    body.claim.input_mode = raw.input_mode;
    body.claim.artifact_id = artifact.artifact_id;
  } else throw new InputError([{path: 'input_mode', message: 'Choose exactly one invoice input mode.'}]);
  return body;
}

export function invoiceValues(invoice = {}) {
  const result = {};
  const decimalKeys = ['quantity', 'unit_price', 'stated_amount', 'stated_subtotal', 'tax_rate',
    'stated_tax_amount', 'discount_amount', 'stated_total'];
  for (const key of ['currency', 'line_items', ...decimalKeys.slice(3), 'discount_timing']) {
    if (key === 'line_items') result[key] = (invoice.line_items || []).map(item => ({
      line_id: item.line_id, description: item.description, unit: item.unit || null,
      quantity: canonicalDecimal(item.quantity), unit_price: canonicalDecimal(item.unit_price),
      stated_amount: canonicalDecimal(item.stated_amount)}));
    else if (decimalKeys.includes(key)) result[key] = canonicalDecimal(invoice[key]);
    else result[key] = invoice[key] || (key === 'currency' ? 'USD' : null);
  }
  return result;
}

export function buildConfirmation(detail, invoice, note) {
  const state = detail?.state;
  if (!state || state.execution_state !== 'AWAITING_INPUT_CONFIRMATION' || !detail.draft
      || state.artifact_id !== detail.draft.artifact_id || state.draft_version !== detail.draft.draft_version) {
    throw new InputError([{path: 'confirmation', message: 'Reload the current saved extraction before confirming.'}]);
  }
  const confirmed_invoice = buildInvoice(invoice);
  const changed = detail.draft.gaps.length > 0 || JSON.stringify(invoiceValues(confirmed_invoice)) !== JSON.stringify(invoiceValues(detail.draft.invoice));
  const discrepancy_note = note === '' ? null : note;
  if (changed && !text(note).trim()) throw new InputError([{path: 'discrepancy_note', message: 'Explain the corrections or extraction gaps before confirming.'}]);
  if (text(note).length > 1000) throw new InputError([{path: 'discrepancy_note', message: 'Use at most 1,000 characters.'}]);
  return {case_id: state.case_id, artifact_id: state.artifact_id, draft_version: state.draft_version,
    expected_case_version: state.version, confirmed_invoice, discrepancy_note};
}

export function confirmationAttempt(previous, body, makeId) {
  const signature = JSON.stringify(body);
  return previous?.signature === signature ? previous : {signature, body: {...body, action_id: makeId()}};
}

export function submissionMatches(body, detail) {
  if (!detail?.claim || !detail?.state || detail.state.case_id !== body.claim.case_id) return false;
  function canonical(claim) {
    const value = {};
    for (const key of ['case_id', 'policy_id', 'policy_version', 'incident_timezone', 'narrative', 'input_mode']) value[key] = claim[key];
    value.incident_time = text(claim.incident_time).replace(/Z$/, '+00:00');
    value.location = {latitude: claim.location?.latitude, longitude: claim.location?.longitude};
    value.invoice = claim.input_mode === 'STRUCTURED_ENTRY' ? invoiceValues(claim.invoice) : null;
    value.artifact_id = claim.artifact_id || null;
    return value;
  }
  function declaration(value) {
    return value ? {case_id: value.case_id, policy_period_start: value.policy_period_start || null,
      policy_period_end: value.policy_period_end || null, coverage_a_limit: canonicalDecimal(value.coverage_a_limit),
      deductible_all_perils: canonicalDecimal(value.deductible_all_perils)} : null;
  }
  return JSON.stringify(canonical(body.claim)) === JSON.stringify(canonical(detail.claim))
    && JSON.stringify(declaration(body.declarations)) === JSON.stringify(declaration(detail.declarations));
}

export function issuesFromApi(value) {
  const messages = {REQUIRED: 'This field is required.', UNEXPECTED_FIELD: 'An unexpected field was rejected.',
    INVALID_VALUE: 'Check this value and its required format.'};
  return (Array.isArray(value?.issues) ? value.issues : []).slice(0, 20).map(item => {
    let path = (item.location || []).filter(part => part !== 'body' && part !== 'claim').join('.');
    if (path === 'address' || path === 'location' || path.startsWith('location.')) path = 'property_address';
    if (path.startsWith('confirmed_invoice')) path = path.replace('confirmed_invoice', 'invoice');
    if (path === 'incident_time') path = 'incident_hour';
    return {path, message: own(messages, item.code) ? messages[item.code] : 'Check this field.'};
  });
}

export function validatePdf(file, maximum) {
  const issues = [];
  if (!file) issue(issues, 'file', 'Choose one PDF invoice.');
  else {
    if (!/\.pdf$/i.test(file.name)) issue(issues, 'file', 'Choose a .pdf file. The server also validates its contents.');
    if (file.size < 1 || file.size > maximum) issue(issues, 'file', `Choose a nonempty PDF no larger than ${maximum / 1048576} MiB.`);
  }
  if (issues.length) throw new InputError(issues);
}
