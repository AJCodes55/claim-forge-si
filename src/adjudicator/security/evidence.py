"""Versioned PII projections; canonical source text remains private and unchanged."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Any

from pydantic import ValidationError

from adjudicator.contracts.schemas import EvidenceMaskingMetadata
from adjudicator.security.pii import PIIRedactionError, detect_spans

MASKING_VERSION = "evidence-view-v3-evaluated-pii"
_STRUCTURAL_IDS = {"evidence_id", "evidence_ids", "chunk_id", "chunk_ids", "policy_id", "policy_version", "source_ref", "attempt_id", "check_id", "finding_id", "schema_version", "sanitizer_version"}
_NUMBERS = {"quantity", "unit_price", "stated_amount", "stated_subtotal", "stated_tax_amount", "discount_amount", "stated_total", "tax_rate", "expected", "stated", "difference", "tolerance_usd", "amount", "total", "subtotal"}


def _identifiers(value: Any) -> dict[str, list[str]]:
    try:
        parsed = EvidenceMaskingMetadata.model_validate(
            {"version": MASKING_VERSION, "key": "0" * 64, "identifiers": value}, strict=True
        )
    except (ValidationError, TypeError, ValueError):
        raise ValueError("Invalid evidence masking identifiers") from None
    return {label: list(values) for label, values in parsed.identifiers.items()}


def make_masking_metadata(identifiers: dict[str, list[str]] | None = None, *, texts: list[str] | None = None) -> dict:
    """Discover contextual identities once per packet for stable masking across every view."""
    configured = _identifiers(identifiers if identifiers is not None else {})
    try:
        for text in texts or []:
            for span in detect_spans(text):
                values = configured.setdefault(span.label, [])
                value = text[span.start:span.end]
                # A labeled integer coordinate is masked in place, but learning a
                # two-digit number globally would collide with unrelated quantities.
                if span.label == "LOCATION" and len(value) < 3:
                    continue
                if value not in values:
                    values.append(value)
        configured = _identifiers(configured)
    except Exception:
        raise PIIRedactionError("PII preparation failed; manual handling required") from None
    return {"version": MASKING_VERSION, "key": secrets.token_hex(32), "identifiers": configured}


class EvidenceMasker:
    """Deterministic projection without retaining a reversible token dictionary."""

    def __init__(self, metadata: dict, *, extra_identifiers: dict[str, list[str]] | None = None, public_policy_id: str | None = None):
        if not isinstance(metadata, dict) or set(metadata) != {"version", "key", "identifiers"} or metadata.get("version") != MASKING_VERSION:
            raise ValueError("Unsupported evidence masking metadata")
        key = metadata.get("key")
        if not isinstance(key, str) or re.fullmatch(r"[0-9a-f]{64}", key) is None:
            raise ValueError("Invalid evidence masking key")
        configured = _identifiers(metadata.get("identifiers"))
        extra = _identifiers(extra_identifiers if extra_identifiers is not None else {})
        pairs = {(label, value) for label, values in configured.items() for value in values}
        pairs |= {(label, value) for label, values in extra.items() for value in values}
        self._public_policy_id = public_policy_id
        self._key = bytes.fromhex(key)
        self._configured = tuple(sorted(pairs, key=lambda pair: (-len(pair[1]), pair)))

    def _token(self, label: str, raw: str) -> str:
        if label == "PHONE":
            raw = re.sub(r"\D", "", raw)
            if len(raw) == 11 and raw.startswith("1"):
                raw = raw[1:]
        elif label == "EMAIL":
            raw = raw.casefold()
        digest = hmac.new(self._key, (label + "\0" + raw).encode(), hashlib.sha256).hexdigest()[:12]
        return f"[{label}_{digest}]"

    def _spans(self, text: str) -> list[tuple[int, int, str]]:
        # Exact packet identities propagate discoveries to bare mentions in later model/export text.
        candidates = []
        for label, value in self._configured:
            boundary = r"[\w-]" if label in {"CLAIM_ID", "POLICY_ID"} else r"\w"
            pattern = r"(?<!" + boundary + ")" + re.escape(value) + r"(?!" + boundary + ")"
            candidates.extend((m.start(), m.end(), label) for m in re.finditer(pattern, text))
        try:
            candidates.extend((span.start, span.end, span.label) for span in detect_spans(text))
        except Exception:
            raise PIIRedactionError("PII scan failed; manual handling required") from None
        selected = []
        for start, end, label in sorted(candidates, key=lambda x: (-(x[1] - x[0]), x[0], x[2])):
            if not any(start < b and end > a for a, b, _ in selected):
                selected.append((start, end, label))
        return sorted(selected)

    def _projection(self, text: str) -> tuple[str, list[tuple[int, int]]]:
        pieces, mapping, cursor = [], [], 0
        for start, end, label in self._spans(text):
            pieces.append(text[cursor:start])
            mapping.extend((i, i + 1) for i in range(cursor, start))
            token = self._token(label, text[start:end])
            pieces.append(token)
            mapping.extend([(start, end)] * len(token))
            cursor = end
        pieces.append(text[cursor:])
        mapping.extend((i, i + 1) for i in range(cursor, len(text)))
        return "".join(pieces), mapping

    def mask_text(self, text: str) -> str:
        # Detector errors are sanitized before propagation; there is no raw-output fallback.
        if not isinstance(text, str):
            raise ValueError("Evidence text must be a string")
        return self._projection(text)[0]

    def project(self, data: Any) -> Any:
        """Project and inspect the entire outbound view before any model/export dispatch."""
        try:
            projected = self._project(data, None)
            self._check_projected(projected)
            return projected
        except Exception:
            raise PIIRedactionError("PII projection failed; manual handling required") from None

    def _check_projected(self, data: Any) -> None:
        # Inspect leaves with the same financial/reference exemptions as projection. Any
        # detected residue (or scanner exception) blocks dispatch, without echoing values.
        if isinstance(data, dict):
            for key, value in data.items():
                if self._spans(key):
                    raise PIIRedactionError("PII residue in outbound field")
                if isinstance(value, str):
                    if key == "policy_id" and value == self._public_policy_id:
                        continue
                    if key in _NUMBERS and re.fullmatch(r"-?\d+(?:\.\d+)?", value):
                        continue
                    if key in _STRUCTURAL_IDS and re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}", value) and not self._spans(value):
                        continue
                self._check_projected(value)
        elif isinstance(data, list):
            for value in data:
                self._check_projected(value)
        elif isinstance(data, str) and self._spans(data):
            raise PIIRedactionError("PII residue in outbound text")

    def _project(self, data: Any, field: str | None) -> Any:
        if isinstance(data, dict):
            if {"version", "key", "identifiers"} <= data.keys():
                raise ValueError("Private masking metadata cannot be exported")
            projected = {}
            for key, value in data.items():
                if not isinstance(key, str):
                    raise ValueError("Evidence projection requires string object keys")
                if key.lower() in {"masking", "latitude", "longitude", "lat", "lon", "lng", "coordinates",
                                   "grid_cell", "location", "requested_location", "requested_location_rounded", "resolved_location"}:
                    continue
                safe_key = self.mask_text(key)
                if safe_key in projected:
                    raise ValueError("Evidence masking produced duplicate object keys")
                projected[safe_key] = self._project(value, key)
            return projected
        if isinstance(data, list):
            return [self._project(value, field) for value in data]
        if isinstance(data, str):
            if field in _STRUCTURAL_IDS and re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}", data):
                if (field == "policy_id" and data == self._public_policy_id) or not self._spans(data):
                    return data
            if field in _NUMBERS and re.fullmatch(r"-?\d+(?:\.\d+)?", data):
                return data
            labels = {"person_name": "PERSON", "claimant_name": "PERSON", "contact_name": "PERSON",
                      "adjuster_name": "PERSON", "vendor_name": "PERSON", "street_address": "STREET_ADDRESS",
                      "property_address": "STREET_ADDRESS", "address": "STREET_ADDRESS",
                      "policy_number": "POLICY_ID", "claim_number": "CLAIM_ID", "account_number": "POLICY_ID"}
            if field and field.lower() in labels and data.strip():
                # Structured identity fields are authoritative classification cues, even
                # when a value is a bare name that the contextual prose scanner cannot infer.
                if re.fullmatch(r"\[[A-Z_]+_[a-f0-9]{12}\]", data):
                    return data
                return self._token(labels[field.lower()], data)
            return self.mask_text(data)
        if data is None or isinstance(data, (bool, int, float)):
            return data
        raise ValueError("Evidence projection requires JSON data")

    def resolve_quote(self, masked_quote: str, raw_source_text: str) -> str:
        """Resolve one exact projected source span, never arbitrary model output."""
        if not isinstance(masked_quote, str) or not isinstance(raw_source_text, str):
            raise ValueError("Evidence quote and source must be strings")
        # D-046: the prompt shows sources as JSON, and models copy its escapes ("loss to\\nproperty") into quotes.
        masked_quote = re.sub(r"\\[nrt]", " ", masked_quote.replace('\\"', '"'))
        projected, mapping = self._projection(raw_source_text)
        # D-045: PDF extraction splits words at line ends ("indi-\nrectly"); models rejoin them when quoting.
        normalized, normalized_map = _normalize(*_drop(projected, mapping, _SOURCE_BREAK))
        quote, _ = _normalize(*_drop(masked_quote, [(i, i + 1) for i in range(len(masked_quote))], _QUOTE_BREAK))
        if not quote:
            raise ValueError("Quote does not uniquely match masked source")
        matches = list(re.finditer(r"(?=" + re.escape(quote) + r")", normalized))
        if len(matches) != 1:
            raise ValueError("Quote does not uniquely match masked source")
        start, end = matches[0].start(), matches[0].start() + len(quote)
        # Placeholder characters share one raw span: only whole tokens may restore it.
        if (start and normalized_map[start] == normalized_map[start - 1]) or (end < len(normalized) and normalized_map[end - 1] == normalized_map[end]):
            raise ValueError("Quote boundary splits a masked identifier")
        return raw_source_text[normalized_map[start][0]:normalized_map[end - 1][1]]


# shortcut: a real compound split at a line end ("well-\nknown") is joined too ("wellknown"); quotes of it then
# need the joined form. Upgrade with a word list if such quotes fail.
_SOURCE_BREAK = re.compile(r"(?<=\w)-[ \t]*\n\s*(?=\w)")  # hyphen at a line end in extracted source text
_QUOTE_BREAK = re.compile(r"(?<=\w)-\s+(?=\w)")  # the same break as a model may copy it ("indi- rectly")


def _drop(text: str, mapping: list[tuple[int, int]], pattern) -> tuple[str, list[tuple[int, int]]]:
    """Remove pattern matches while keeping each remaining character's raw-source span."""
    keep = [True] * len(text)
    for match in pattern.finditer(text):
        keep[match.start():match.end()] = [False] * (match.end() - match.start())
    return "".join(c for c, k in zip(text, keep) if k), [s for s, k in zip(mapping, keep) if k]


def _normalize(text: str, mapping: list[tuple[int, int]]) -> tuple[str, list[tuple[int, int]]]:
    pieces, spans = [], []
    for match in re.finditer(r"\S+|\s+", text):
        start, end = match.span()
        if match.group().isspace():
            pieces.append(" ")
            spans.append((mapping[start][0], mapping[end - 1][1]))
        else:
            pieces.append(match.group())
            spans.extend(mapping[start:end])
    normalized = "".join(pieces)
    left = len(normalized) - len(normalized.lstrip())
    right = len(normalized.rstrip())
    return normalized[left:right], spans[left:right]


def masker_for_packet(packet: Any, *, extra_identifiers: dict[str, list[str]] | None = None) -> EvidenceMasker:
    """Validate private packet state before any model/shared boundary dispatch."""
    if packet.sanitizer_version != MASKING_VERSION:
        raise ValueError("Unsupported evidence masking version; prepare a new packet")
    metadata = [attempt.provenance.get("masking") for attempt in packet.tool_attempts if attempt.tool_name == "policy_retrieval"]
    if len(metadata) != 1:
        raise ValueError("Packet requires one private evidence masking configuration")
    extra = _identifiers(extra_identifiers if extra_identifiers is not None else {})
    extra = {**extra, "CLAIM_ID": [*extra.get("CLAIM_ID", []), packet.source_case_id]}
    return EvidenceMasker(metadata[0], extra_identifiers=extra, public_policy_id=packet.policy_id)


def masker_for_view(packet: Any, view: Any, *, extra_identifiers=None) -> EvidenceMasker:
    """Discover supported identities in late evidence using the original case key.

    Human follow-ups and later retrieval can introduce new contextual identities.
    Learn them privately for bare repetitions in the same outbound/export view;
    never rewrite the sealed packet or persist a reversible token dictionary.
    """
    masker_for_packet(packet)  # legacy/invalid metadata fails before discovery
    found = _identifiers(extra_identifiers or {})
    nodes = chars = 0
    def walk(value, depth=0):
        nonlocal nodes, chars
        nodes += 1
        if nodes > 20_000 or depth > 20:
            raise ValueError('PII discovery allowance')
        if isinstance(value, str):
            chars += len(value)
            if chars > 1_000_000:
                raise ValueError('PII discovery allowance')
            for span in detect_spans(value):
                raw = value[span.start:span.end]
                if span.label == 'LOCATION' and len(raw) < 3:
                    continue
                group = found.setdefault(span.label, [])
                if raw not in group:
                    group.append(raw)
        elif isinstance(value, dict):
            for key, child in value.items():
                walk(key, depth + 1); walk(child, depth + 1)
        elif isinstance(value, list):
            for child in value:
                walk(child, depth + 1)
        elif value is not None and not isinstance(value, (int, float, bool)):
            raise ValueError('PII discovery requires JSON')
    try:
        walk(view)
        return masker_for_packet(packet, extra_identifiers=_identifiers(found))
    except Exception:
        raise PIIRedactionError('PII discovery failed; manual handling required') from None
