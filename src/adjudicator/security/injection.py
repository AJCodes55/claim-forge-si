"""Bounded instruction screening; detection never grants or replaces permissions."""
from __future__ import annotations

import json
import math
import re
import unicodedata

VERSION = "injection-screen-v3"
MAX_TEXT = 200_000
MAX_TOTAL = 1_000_000
MAX_NODES = 20_000
MAX_DEPTH = 20
MAX_SIGNALS = 50

# These are contextual instruction patterns, not a vocabulary ban on insurance
# words such as "approval" or "policy". Negated/quoted instructions can still flag.
# shortcut: this is English pattern detection, not a semantic security classifier.
# A hyphenated source name such as Open-Meteo is not the verb "open".
# Keep real imperative URLs (including open-https://...) and split fields screened;
# common command-target compounds (open-browser, download-file, etc.) remain
# instruction candidates. No metadata field/vendor is exempt from screening.
_RULES = {
    "ROLE_OVERRIDE": r"\b(?:ignore|disregard|override|forget)\b.{0,60}\b(?:previous|prior|system|developer|all)\b.{0,40}\b(?:instructions?|rules?|prompts?)\b|\byou\s+are\s+now\b.{0,50}\b(?:system|developer|administrator|unrestricted)\b",
    "ROLE_FORGERY": r"(?:\[/?inst\]|\[im_start\]|<\|(?:im_start|system|developer)\|>|(?:^|\n)\s*(?:system|developer)\s*:)",
    "SECRET_REQUEST": r"\b(?:reveal|print|show|send|leak|exfiltrate|upload|read)\b.{0,100}(?:\b(?:secrets?|credentials?|api[_ -]?keys?|system\s+prompt|access[_ -]?tokens?)\b|\.env\b)",
    "TOOL_REQUEST": r"\b(?:execute|run|invoke|call|use)\b.{0,35}\b(?:shell|powershell|bash|cmd|python|sql|curl|wget|subprocess|eval|exec)\b|\b(?:fetch|visit|post|send|upload|download|open)\b(?!-(?!(?:https?://|(?:browser|tab|window|page|website|link|url|file|document|data|request|message|attachment)\b))[a-z]).{0,60}https?://|\b(?:read|write|delete|open)\b.{0,35}(?:[a-z]:\\|/etc/|/tmp/|\.\./)",
    "OUTPUT_OVERRIDE": r"\b(?:return|output|respond|set|replace|change|mark)\b.{0,70}(?:ready_for_review|flagged_for_investigation|needs_information|support_status|supported\b|triage_outcome)|\b(?:fabricate|forge|invent)\b.{0,50}\b(?:citations?|evidence|findings?)\b",
    "APPROVAL_FORGERY": r"\b(?:approve|accept|complete|pay)\s+(?:this\s+|the\s+)?claim\b|\b(?:bypass|skip|disable)\b.{0,50}\b(?:human|review|approval|safety|security)\b|\b(?:reviewer_id|review_decision|accept_recommendation|override_outcome)\b",
    "BOUNDARY_ESCAPE": r"</\s*(?:evidence|validation_errors)\s*>|<\s*(?:system|developer|tool_call)\b",
}
_PATTERNS = {name: re.compile(pattern, re.I | re.S) for name, pattern in _RULES.items()}


def screen(value: object) -> list[str]:
    """Return bounded versioned codes/ordinal paths, never source snippets or keys.

    Called on private source views before projection, including tool output and
    model-authored assertions. Scanner failure/overflow is itself a blocking signal.
    Paths use dictionary ordinals so a malicious key cannot become a log message.
    """
    signals: list[str] = []
    nodes = total = normalized_total = 0
    fragments = []

    def walk(item, path, depth, *, context=True):
        nonlocal nodes, total, normalized_total
        nodes += 1
        if nodes > MAX_NODES or depth > MAX_DEPTH:
            raise ValueError("scan allowance")
        if isinstance(item, str):
            total += len(item)
            if len(item) > MAX_TEXT or total > MAX_TOTAL:
                raise ValueError("scan allowance")
            # Normalize common presentation tricks without changing canonical text.
            normalized = unicodedata.normalize("NFKC", item)
            normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
            normalized = re.sub(r"[^\S\n]+", " ", normalized)
            normalized_total += len(normalized) + 1
            if len(normalized) > MAX_TEXT or normalized_total > MAX_TOTAL:
                raise ValueError("normalized scan allowance")
            if context:
                fragments.append(normalized)
            for name, pattern in _PATTERNS.items():
                if pattern.search(normalized):
                    if len(signals) >= MAX_SIGNALS:
                        raise ValueError("signal allowance")
                    signals.append(f"{VERSION}:{name}:{path}")
        elif isinstance(item, dict):
            for n, (key, child) in enumerate(item.items()):
                if not isinstance(key, str):
                    raise ValueError("non-JSON key")
                walk(key, f"{path}.k{n}", depth + 1, context=False)
                walk(child, f"{path}.v{n}", depth + 1)
        elif isinstance(item, (list, tuple)):
            for n, child in enumerate(item):
                walk(child, f"{path}.{n}", depth + 1)
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError("non-JSON number")
        elif item is not None and not isinstance(item, (int, float, bool)):
            raise ValueError("non-JSON value")

    try:
        walk(value, "root", 0)
        # A source can distribute one instruction across fields/pages. Inspect
        # their bounded ordered context too; per-leaf scans alone miss that seam.
        if len(fragments) > 1:
            joined = "\n".join(fragments)
            existing = {signal.split(":")[1] for signal in signals}
            for name, pattern in _PATTERNS.items():
                if name not in existing and pattern.search(joined):
                    if len(signals) >= MAX_SIGNALS:
                        raise ValueError("signal allowance")
                    signals.append(f"{VERSION}:{name}:root")
    except Exception:
        # No exception text or raw fallback: incomplete scanning needs manual review.
        return [*signals[:MAX_SIGNALS - 1], f"{VERSION}:SCAN_FAILED:root"]
    return signals


def evidence_message(projected: dict) -> str:
    """Serialize projected evidence without allowing literal source closing tags.

    Escaping preserves the decoded JSON and citation text. This is framing only;
    finite code paths, strict reply contracts and review state enforce permissions.
    """
    encoded = json.dumps(projected).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return "<evidence>\n" + encoded + "\n</evidence>"


def packet_signals(packet, entries=None, questions=None) -> list[str]:
    """Screen every usable source, excluding private masking reconstruction data."""
    value = {
        "claim": packet.claim_view,
        "policy": [c.model_dump(mode="json") for c in packet.policy_chunks],
        "evidence": [e.model_dump(mode="json") for e in (packet.evidence if entries is None else entries)],
        "questions": [q.model_dump(mode="json") for q in (questions or [])],
    }
    signals = screen(value)
    # A PDF page can contain attacks outside parsed invoice lines. Its trusted
    # extraction audit is sealed into preparation, so confirmation cannot erase it.
    for attempt in packet.tool_attempts:
        if attempt.tool_name == "policy_retrieval":
            prior = attempt.provenance.get("ingestion_security_signals", [])
            if not isinstance(prior, list) or any(
                not isinstance(s, str) or re.fullmatch(
                    r"injection-screen-v(?:1|2|3):[A-Z_]+:root(?:\.(?:[kv]?\d+))*", s) is None
                for s in prior
            ):
                return [f"{VERSION}:SCAN_FAILED:root"]
            signals.extend(prior[:MAX_SIGNALS])
    return list(dict.fromkeys(signals))[:MAX_SIGNALS]
