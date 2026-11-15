"""Bounded, offline PII span detection for the model/export boundary.

This is a basic contextual detector, not general named-entity recognition. Bare names,
nonstandard addresses and unsupported languages can be missed; retain synthetic-only use.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

SCANNER_VERSION = "pii-context-v2"
MAX_TEXT_CHARS = 200_000


class PIIRedactionError(ValueError):
    """Safe failure message: never include the rejected source text or scanner exception."""


@dataclass(frozen=True)
class PIISpan:
    start: int
    end: int
    label: str


# Explicit roles and honorifics avoid interpreting capitalized policy headings as people.
_WORD = r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*"
_NAME_PART = rf"(?:[^\W\d_]\.|{_WORD})"
_NAME = rf"{_NAME_PART}(?:[ \t]+{_NAME_PART}){{1,3}}"
_NAME_CUES = re.compile(
    rf"\b(?:claimant|insured|adjuster|contact|homeowner|customer|name|my name is)"
    rf"(?:[ \t]+name)?[ \t]*(?::|=|\bis\b)[ \t]*(?P<value>{_NAME})", re.I)
_TITLED_NAME = re.compile(rf"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof)\.?[ \t]+(?P<value>{_NAME})", re.I)
_STREET = re.compile(
    r"(?<![\w$])(?P<value>\d{1,6}[ \t]+(?:[A-Za-z][A-Za-z.'-]*[ \t]+){1,5}"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Court|Ct|Boulevard|Blvd|Way|Place|Pl|Terrace|Ter)\.?"
    r"(?:[ \t,]+(?:Apt|Apartment|Suite|Unit|#)\.?[ \t]*[A-Za-z0-9-]+)?"
    r"(?:,[ \t]*[A-Za-z][A-Za-z .'-]*,[ \t]*[A-Z]{2}[ \t]+\d{5}(?:-\d{4})?)?)(?!\w)", re.I)
_EMAIL = re.compile(r"(?<![\w.+-])[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+(?![\w-])")
_PHONE = re.compile(r"(?<![\w$])(?:\+?1[ .-]?)?(?:\([2-9]\d{2}\)|[2-9]\d{2})[ .-]?[2-9]\d{2}[ .-]?\d{4}(?:[ \t]*(?:ext\.?|extension|x)[ \t]*\d{1,6})?(?![\w\d])")
_INTL_PHONE = re.compile(r"(?<![\w$])\+(?!1[ .(-])\d{1,3}(?:[ .-]?\d){7,13}(?!\w)")
_ID = re.compile(r"\b(?P<value>(?:CLM|CLAIM|POL|POLICY|ACCT)[-_](?=[A-Za-z0-9]*\d)[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)(?!\w)", re.I)
_LABELED_ID = re.compile(
    r"\b(?P<kind>claim|policy|account)(?:[ \t]+(?:number|no\.?|id)\b[ \t]*(?::|=|#)?[ \t]*|[ \t]*(?::|=|#)[ \t]*)"
    r"(?P<value>(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9][A-Za-z0-9_-]{2,63})(?!\w)", re.I)
_GPS = re.compile(r"\b(?:lat(?:itude)?|lon(?:gitude)?|lng)[ \t]*[:=][ \t]*(?P<value>-?\d{1,3}(?:\.\d+)?)(?!\d)", re.I)
_GPS_PAIR = re.compile(r"(?<![\d.])(?P<value>-?\d{1,2}\.\d{3,}[ \t]*,[ \t]*-?\d{1,3}\.\d{3,})(?!\d)")
_TOKEN = re.compile(r"\[(?:PERSON|STREET_ADDRESS|CLAIM_ID|POLICY_ID|EMAIL|PHONE|LOCATION)_[a-f0-9]{12}\]")
_FINANCIAL_OR_DATE = re.compile(r"\$\s*\d[\d,]*(?:\.\d+)?|\b\d{4}-\d{2}-\d{2}\b")
_STOP_NAME_WORDS = {'at', 'and', 'has', 'is', 'lives', 'reported', 'reports', 'said', 'says', 'with', 'was', 'from', 'of', 'paid', 'phone', 'email'}


def detect_spans(text: str) -> list[PIISpan]:
    """Return offsets only; callers own replacement and never log raw detected values."""
    if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS:
        raise PIIRedactionError("PII scan rejected unsupported text; manual handling required")
    protected = [m.span() for rx in (_TOKEN, _FINANCIAL_OR_DATE) for m in rx.finditer(text)]
    spans = []
    for label, pattern in [('STREET_ADDRESS', _STREET), ('EMAIL', _EMAIL), ('PHONE', _PHONE),
                           ('PHONE', _INTL_PHONE), ('LOCATION', _GPS), ('LOCATION', _GPS_PAIR)]:
        for m in pattern.finditer(text):
            a,b = m.span('value') if 'value' in pattern.groupindex else m.span()
            # Sentence punctuation is not part of a street-address identity.
            if label == 'STREET_ADDRESS' and text[a:b].endswith('.'):
                b -= 1
            if not any(a < y and b > x for x,y in protected):
                spans.append(PIISpan(a,b,label))
    for pattern in (_ID, _LABELED_ID):
        for m in pattern.finditer(text):
            a,b = m.span('value')
            if any(a < y and b > x for x,y in protected):
                continue
            label = 'CLAIM_ID' if m.group().lower().startswith(('clm','claim')) else 'POLICY_ID'
            spans.append(PIISpan(a,b,label))
    for pattern in (_NAME_CUES, _TITLED_NAME):
        for m in pattern.finditer(text):
            a,b = m.span('value')
            cue = text[m.start():a].casefold()
            # Explicit Name fields support lowercase spelling. General insured/contact
            # prose still requires capitals to avoid masking ordinary policy language.
            allow_lower = cue.startswith(('name', 'my name')) or ' name' in cue
            words = list(re.finditer(_WORD,text[a:b]))
            end = 0
            for word in words:
                token = word.group()
                if token.casefold() in _STOP_NAME_WORDS or (not allow_lower and not token[0].isupper()):
                    break
                end = word.end()
            if end and len(re.findall(_WORD,text[a:a+end])) >= 2:
                spans.append(PIISpan(a,a+end,'PERSON'))
    return spans
