"""Read-only development-case picker source for the local UI (TEAM_FOLLOWUPS).

Only data/cases/dev_cases.json is ever opened; core/attack evaluation files are not.
Each record is projected to an allowlist of claim/declaration fields, so labels,
rationales, arithmetic truth, expected invoices and weather fixtures never leave
the server. The UI only prefills the form; saving still goes through the normal
typed intake, upload and PDF confirmation endpoints.
"""
import json
from pathlib import Path

# shortcut: repository-relative like weather FIXTURE_DIR; an installed wheel without
# a source checkout has no dev cases and the picker stays hidden.
DEV_CASES = Path('data/cases/dev_cases.json')
PDF_ROOT = Path('data/cases/pdf')
CLAIM_KEYS = ('policy_id', 'policy_version', 'incident_time', 'incident_timezone', 'location', 'narrative',
              'input_mode', 'invoice')
MARKER = 'SYNTHETIC:'
DECLARATION_KEYS = ('policy_period_start', 'policy_period_end', 'coverage_a_limit', 'deductible_all_perils')


def load_dev_cases(policy_id, policy_version, path=DEV_CASES):
    """Return {source_case_id: public projection}; empty when the dataset is absent or mismatched."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if data.get('split') != 'development' or data.get('policy', {}).get('policy_id') != policy_id \
            or data['policy'].get('policy_version') != policy_version:
        return {}
    cases = {}
    for record in data.get('cases', []):
        claim = record.get('claim', {})
        if claim.get('policy_id') != policy_id or claim.get('policy_version') != policy_version:
            continue
        declarations = record.get('declarations')
        projected = {key: claim[key] for key in CLAIM_KEYS if key in claim}
        # The dataset keeps its SYNTHETIC: marker (test_cases checks it); the form shows the story without it.
        if isinstance(projected.get('narrative'), str) and projected['narrative'].startswith(MARKER):
            projected['narrative'] = projected['narrative'][len(MARKER):].lstrip()
        cases[record['case_id']] = {
            'source_case_id': record['case_id'],
            'claim': projected,
            'declarations': {key: declarations.get(key) for key in DECLARATION_KEYS} if declarations else None,
            # Server-side only: never returned, used to serve the case's own PDF bytes.
            '_pdf': record.get('invoice_pdf') if claim.get('input_mode') == 'PDF_UPLOAD' else None,
        }
    return cases


def public(case):
    return {key: value for key, value in case.items() if not key.startswith('_')}


def pdf_bytes(case, max_bytes, root=PDF_ROOT):
    """Bytes of the dataset-bound PDF, or None; the reference must stay inside data/cases/pdf."""
    reference = case.get('_pdf')
    if not isinstance(reference, str):
        return None
    base, path = Path(root).resolve(), Path(reference)
    if path.is_absolute() or '..' in path.parts or path.is_symlink():
        return None
    resolved = path.resolve()
    if resolved.parent != base or resolved.suffix.lower() != '.pdf' or not resolved.is_file() \
            or resolved.stat().st_size > max_bytes:
        return None
    return resolved.read_bytes()
