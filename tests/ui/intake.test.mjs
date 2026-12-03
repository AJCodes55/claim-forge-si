import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {InputError, buildInvoice, buildSubmission, claimFields, buildConfirmation,
  confirmationAttempt, submissionMatches, validDate, issuesFromApi, validatePdf,
  propertyAddressFor, copiedClaim} from '../../src/adjudicator/ui/intake.mjs';

const config = {policy_id:'HO3_TX_WIND_V1', policy_version:'2026.1', upload_max_bytes:10485760};
const invoice = () => ({line_items:[{line_id:'L1', description:'Synthetic roof repair', quantity:'4',
  unit:'square', unit_price:'250.0000', stated_amount:'1000.00'}], stated_subtotal:'1000.00', tax_rate:'0',
  stated_tax_amount:'0.00', discount_amount:'', discount_timing:'', stated_total:'1000.00'});
const raw = () => ({case_id:'ui-case-001', incident_date:'2024-05-28', incident_hour:'5', incident_minute:'00', incident_period:'PM',
  incident_timezone:'America/Chicago', property_address:'1321 Commerce Street, Dallas, TX 75202', narrative:'SYNTHETIC: Wind lifted shingles.',
  input_mode:'STRUCTURED_ENTRY', invoice:invoice(), declarations_enabled:false});
const draft = () => ({state:{case_id:'ui-case-001', version:2, execution_state:'AWAITING_INPUT_CONFIRMATION',
  artifact_id:'art_'+'a'.repeat(32), draft_version:1}, draft:{artifact_id:'art_'+'a'.repeat(32), draft_version:1,
  invoice:buildInvoice(invoice()), gaps:[]}});
function hasIssue(fn, path) { assert.throws(fn, error => error instanceof InputError && error.issues.some(i => i.path === path)); }

test('financial values remain exact strings and blank remains distinct from zero', () => {
  const input = invoice();
  const body = buildInvoice(input);
  assert.equal(body.line_items[0].unit_price, '250.0000');
  assert.equal(body.stated_total, '1000.00');
  assert.equal(body.discount_amount, null);
  assert.equal(body.tax_rate, '0');
  assert.deepEqual(input, invoice());
});

test('a stated arithmetic mismatch is preserved for deterministic investigation', () => {
  const input = invoice(); input.line_items[0].stated_amount = '999.99';
  const output = buildInvoice(input);
  assert.equal(output.line_items[0].stated_amount, '999.99');
  assert.equal(output.stated_total, '1000.00');
});

for (const value of ['-1', '1e3', '1,000', '1.001', 'NaN', 'Infinity', ' 1.00', '1.00 ', '', '10000000000.00']) {
  test(`reject unrepresentable money ${JSON.stringify(value)} without mutating it`, () => {
    const input = invoice(); input.stated_total = value;
    hasIssue(() => buildInvoice(input), 'invoice.stated_total');
    assert.equal(input.stated_total, value);
  });
}
for (const value of ['0', '0.0000', '-1', '1.00001']) {
  test(`reject invalid quantity ${value}`, () => {
    const input = invoice(); input.line_items[0].quantity = value;
    hasIssue(() => buildInvoice(input), 'invoice.line_items.0.quantity');
  });
}
for (const value of ['1.000001', '8.25', '0.0000001', '-0.1']) {
  test(`reject invalid fractional tax rate ${value}`, () => {
    const input = invoice(); input.tax_rate = value;
    hasIssue(() => buildInvoice(input), 'invoice.tax_rate');
  });
}

test('zero rates, zero unit prices and upper permitted amounts are accepted', () => {
  const input = invoice(); input.stated_total = '9999999999.99'; input.tax_rate = '1.000000';
  input.line_items[0].unit_price = '0.0000';
  assert.equal(buildInvoice(input).stated_total, '9999999999.99');
});
test('missing unit remains unknown, duplicate line IDs conflict, maximum lines are bounded', () => {
  const input = invoice(); input.line_items[0].unit = '';
  assert.equal(buildInvoice(input).line_items[0].unit, null);
  input.line_items.push({...input.line_items[0]});
  hasIssue(() => buildInvoice(input), 'invoice.line_items.1.line_id');
  input.line_items = Array.from({length:101}, (_, i) => ({...invoice().line_items[0], line_id:'L'+i}));
  hasIssue(() => buildInvoice(input), 'invoice.line_items');
});
test('structured and PDF submission are exclusive and policy comes from config', () => {
  const input = raw(); input.policy_id = 'untrusted-policy'; input.artifact_id = 'untrusted-path';
  const structured = buildSubmission(input, config);
  assert.equal(structured.claim.policy_id, config.policy_id);
  assert.ok(!('artifact_id' in structured.claim));
  input.input_mode = 'PDF_UPLOAD';
  const pdf = buildSubmission(input, config, {case_id:input.case_id, artifact_id:'art_'+'a'.repeat(32)});
  assert.ok(!('invoice' in pdf.claim));
  assert.equal(pdf.claim.artifact_id, 'art_'+'a'.repeat(32));
  hasIssue(() => buildSubmission(input, config, {case_id:'other-case', artifact_id:'art_'+'a'.repeat(32)}), 'file');
  hasIssue(() => buildSubmission(input, config, {case_id:input.case_id, artifact_id:'../../.env'}), 'file');
});
test('policy availability, mode and identifiers fail closed', () => {
  hasIssue(() => buildSubmission(raw(), null), 'policy');
  const input = raw(); input.input_mode = 'auto';
  hasIssue(() => buildSubmission(input, config), 'input_mode');
  input.case_id = '../../other'; hasIssue(() => claimFields(input, config), 'case_id');
});
for (const [field, value] of [['incident_date', '2024-02-30'], ['incident_hour', '13'],
  ['incident_minute', '60'], ['incident_period', '']]) {
  test(`reject invalid incident control ${field}=${value}`, () => {
    hasIssue(() => claimFields({...raw(), [field]:value}, config), field);
  });
}
test('calendar checks preserve leap dates and early years', () => {
  assert.equal(validDate('2024-02-29'), true); assert.equal(validDate('2023-02-29'), false);
  assert.equal(validDate('0001-01-01'), true); assert.equal(validDate('2024-00-01'), false);
});

const local = (date, hour, minute, period, incident_timezone = 'America/Chicago') => ({
  ...raw(), incident_timezone,
  incident_date: date, incident_hour: hour, incident_minute: minute, incident_period: period,
});

test('incident controls produce offset-aware timestamps for the selected date and zone', () => {
  for (const [input, expected] of [
    [local('2024-05-28', '5', '00', 'PM'), '2024-05-28T17:00:00-05:00'],
    [local('2024-01-28', '12', '05', 'AM'), '2024-01-28T00:05:00-06:00'],
    [local('2024-01-28', '12', '09', 'PM', 'UTC'), '2024-01-28T12:09:00+00:00'],
    [local('2024-05-28', '5', '00', 'PM', 'Asia/Kathmandu'), '2024-05-28T17:00:00+05:45'],
  ]) assert.equal(buildSubmission(input, config).claim.incident_time, expected);
});

test('incident controls reject skipped times and preserve the exact saved fall-back instant', () => {
  hasIssue(() => claimFields(local('2024-03-10', '2', '30', 'AM'), config), 'incident_hour');
  hasIssue(() => claimFields(local('2024-05-28', '5', '', 'PM'), config), 'incident_minute');
  const repeated = local('2024-11-03', '1', '30', 'AM');
  hasIssue(() => claimFields(repeated, config), 'incident_occurrence');
  assert.equal(claimFields({...repeated, incident_occurrence:'-05:00'}, config).claim.incident_time,
    '2024-11-03T01:30:00-05:00');
  assert.equal(claimFields({...repeated, incident_occurrence:'-06:00'}, config).claim.incident_time,
    '2024-11-03T01:30:00-06:00');
  const originalIncident = {incident_time: '2024-11-03T01:30:47.123456-06:00', incident_timezone: 'America/Chicago'};
  assert.equal(claimFields({...repeated, originalIncident}, config).claim.incident_time, originalIncident.incident_time);
  assert.equal(claimFields({...repeated, originalIncident, incident_timezone: 'UTC'}, config).claim.incident_time,
    '2024-11-03T01:30:00+00:00');
});
test('offline property address resolves to coordinates without adding the address to the claim', () => {
  const input = raw();
  input.property_address = '  1321 commerce street,  dallas, tx 75202  ';
  const {claim} = buildSubmission(input, config);
  assert.deepEqual(claim.location, {latitude:32.78, longitude:-96.8});
  assert.ok(!('property_address' in claim));
  for (const address of ['', '1321 Commerce Street', '9999 Commerce Street, Dallas, TX 75202']) {
    hasIssue(() => claimFields({...input, property_address:address}, config), 'property_address');
  }
});
test('each development case round trips its original coordinates through the offline address catalog', () => {
  const dataset = JSON.parse(readFileSync(new URL('../../data/cases/dev_cases.json', import.meta.url), 'utf8'));
  for (const {claim} of dataset.cases) {
    const property_address = propertyAddressFor(claim.location);
    const rebuilt = claimFields({...raw(), property_address}, config).claim;
    assert.deepEqual(rebuilt.location, claim.location);
  }
  assert.equal(propertyAddressFor({latitude:0, longitude:0}), '');
});
test('live claims require a selected match for the current address and only submit its coordinates', () => {
  const address = '4600 SILVER HILL RD, WASHINGTON, DC, 20233';
  const location = {latitude:38.84, longitude:-76.92};
  const input = {...raw(), live_address_lookup:true, property_address:address};
  hasIssue(() => claimFields(input, config), 'property_address');
  const matched = {...input, address_match:{address, location}};
  const {claim} = buildSubmission(matched, config);
  assert.deepEqual(claim.location, location);
  assert.ok(!JSON.stringify(claim).includes(address));
  hasIssue(() => claimFields({...matched, property_address:'4601 SILVER HILL RD'}, config), 'property_address');
  const demo = raw();
  hasIssue(() => claimFields({...demo, live_address_lookup:true}, config), 'property_address');
  assert.deepEqual(claimFields({...demo, live_address_lookup:true, demo_property_address:demo.property_address}, config).claim.location,
    {latitude:32.78, longitude:-96.8});
});
test('unknown timezone and invalid declaration dates are explicit errors', () => {
  const input = {...raw(), incident_timezone:'Synthetic/Invalid'};
  hasIssue(() => claimFields(input, config), 'incident_timezone');
  const declared = raw(); declared.declarations_enabled = true;
  declared.declarations = {policy_period_start:'2024-01-01', policy_period_end:'2024-01-01'};
  hasIssue(() => claimFields(declared, config), 'declarations.policy_period_end');
});
test('optional declarations never substitute unknown money with zero', () => {
  const input = raw(); input.declarations_enabled = true;
  input.declarations = {policy_period_start:'2024-01-01', policy_period_end:'2025-01-01', coverage_a_limit:'', deductible_all_perils:'0.00'};
  const result = claimFields(input, config);
  assert.equal(result.declarations.coverage_a_limit, null);
  assert.equal(result.declarations.deductible_all_perils, '0.00');
});
test('confirmation requires current scope/version, notes for edits/gaps, no financial rewriting', () => {
  const saved = draft(); const changed = invoice(); changed.stated_total = '999.99';
  hasIssue(() => buildConfirmation(saved, changed, ''), 'discrepancy_note');
  assert.equal(buildConfirmation(saved, changed, 'Synthetic correction reviewed.').confirmed_invoice.stated_total, '999.99');
  const clean = buildConfirmation(saved, invoice(), '');
  assert.equal(clean.expected_case_version, 2); assert.equal(clean.discrepancy_note, null);
  saved.draft.gaps.push('missing original tax');
  hasIssue(() => buildConfirmation(saved, invoice(), ''), 'discrepancy_note');
  saved.state.draft_version = 2;
  hasIssue(() => buildConfirmation(saved, invoice(), 'Filled gap.'), 'confirmation');
});
test('confirmation keeps one action ID for identical retry and uses a new ID only for changed body', () => {
  const body = buildConfirmation(draft(), invoice(), '');
  const first = confirmationAttempt(null, body, () => 'confirm-first-001');
  const retry = confirmationAttempt(first, structuredClone(body), () => assert.fail('retry generated a new action'));
  assert.equal(first, retry);
  const changed = confirmationAttempt(first, {...body, discrepancy_note:'Edited note'}, () => 'confirm-second-001');
  assert.equal(changed.body.action_id, 'confirm-second-001');
  assert.equal(first.body.action_id, 'confirm-first-001');
});
test('lost-save reconciliation accepts only the same input, including declarations and decimal meaning', () => {
  const body = buildSubmission(raw(), config);
  const saved = {state:{case_id:body.claim.case_id}, claim:{...structuredClone(body.claim), schema_version:'2.3.0'}, declarations:null};
  saved.claim.invoice.line_items[0].unit_price = '250';
  assert.equal(submissionMatches(body, saved), true);
  saved.claim.invoice.stated_total = '1000.01'; assert.equal(submissionMatches(body, saved), false);
  saved.claim.invoice.stated_total = '1000.00'; saved.claim.narrative += ' Changed';
  assert.equal(submissionMatches(body, saved), false);
});
test('PDF reconciliation cannot accept a different artifact or claim scope', () => {
  const input = raw(); input.input_mode = 'PDF_UPLOAD';
  const body = buildSubmission(input, config, {case_id:input.case_id, artifact_id:'art_'+'b'.repeat(32)});
  const saved = {state:{case_id:input.case_id}, claim:structuredClone(body.claim)};
  assert.equal(submissionMatches(body, saved), true);
  saved.claim.artifact_id = 'art_'+'c'.repeat(32); assert.equal(submissionMatches(body, saved), false);
});
test('error locations map to financial fields without reflecting rejected values', () => {
  const output = issuesFromApi({issues:[{location:['body','claim','location','latitude'], code:'INVALID_VALUE', input:'PRIVATE'},
    {location:['body','confirmed_invoice','line_items',0,'quantity'], code:'REQUIRED'}]});
  assert.equal(output[0].path, 'property_address'); assert.equal(output[1].path, 'invoice.line_items.0.quantity');
  assert.ok(!JSON.stringify(output).includes('PRIVATE'));
});
test('client PDF size/name guards cover empty, oversized, wrong-extension and exact-limit files', () => {
  for (const file of [null, {name:'x.pdf',size:0}, {name:'x.pdf',size:10485761}, {name:'x.txt',size:20}]) {
    hasIssue(() => validatePdf(file, config.upload_max_bytes), 'file');
  }
  assert.doesNotThrow(() => validatePdf({name:'SYNTHETIC.PDF',size:10485760}, config.upload_max_bytes));
});


test('partial policy dates preserve declared money without inventing missing dates', () => {
  const input=raw();input.declarations_enabled=true;
  input.declarations={policy_period_start:'',policy_period_end:'',coverage_a_limit:'350000.00',deductible_all_perils:'2500.00'};
  const result=claimFields(input,config);
  assert.equal(result.declarations.policy_period_start,null);assert.equal(result.declarations.policy_period_end,null);
  assert.equal(result.declarations.deductible_all_perils,'2500.00');
  input.declarations.policy_period_start='2024-01-01';
  assert.equal(claimFields(input,config).declarations.policy_period_end,null);
  input.declarations.policy_period_end='bad-date';hasIssue(()=>claimFields(input,config),'declarations.policy_period_end');
});

test('copy to new claim keeps every saved value under a fresh ID and only copies confirmed invoices', () => {
  const location = {latitude:30.294173, longitude:-97.7455169};
  const declarations = {case_id:'DEV-005-6ff3baf1', policy_period_start:'2020-04-01', policy_period_end:'2021-04-01',
    coverage_a_limit:'300000.00', deductible_all_perils:'3000.00'};
  const saved = {claim:{case_id:'DEV-005-6ff3baf1', policy_id:config.policy_id, policy_version:config.policy_version,
    incident_time:'2020-08-27T02:00:00-05:00', incident_timezone:'America/Chicago', location,
    narrative:'SYNTHETIC: Wind ripped panels.', input_mode:'PDF_UPLOAD'}, declarations, confirmed_invoice:buildInvoice(invoice())};
  const copy = copiedClaim(saved, 'abcd1234');
  assert.equal(copy.claim.case_id, 'DEV-005-abcd1234');
  assert.equal(copy.claim.input_mode, 'STRUCTURED_ENTRY');
  assert.deepEqual(copy.claim.location, location);
  assert.equal(copy.claim.narrative, saved.claim.narrative);
  assert.equal(copy.declarations, declarations);
  assert.equal(copy.invoice, saved.confirmed_invoice);
  assert.equal(saved.claim.case_id, 'DEV-005-6ff3baf1');
  assert.deepEqual(copiedClaim({claim:{...saved.claim, case_id:'x'.repeat(64)}, draft:{invoice:{stated_total:'1'}}}, 'abcd1234').invoice, {});
  assert.match(copiedClaim({claim:{...saved.claim, case_id:'x'.repeat(64)}}, 'abcd1234').claim.case_id, /^x{55}-abcd1234$/);
  // A copied non-catalog location is submitted as a pre-selected live match with its exact coordinates.
  const address = `Copied location ${location.latitude}, ${location.longitude}`;
  const built = claimFields({...raw(), live_address_lookup:true, property_address:address, address_match:{address, location}}, config);
  assert.deepEqual(built.claim.location, location);
});
