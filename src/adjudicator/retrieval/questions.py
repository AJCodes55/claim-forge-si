"""Required policy questions use trusted topics, with explicit retrieval/budget gaps."""

import re
from dataclasses import replace

from adjudicator.contracts.schemas import PolicyQuestionResult, PolicyRetrieval
from adjudicator.retrieval.policy import MAX_CHUNK_CHARS, PolicyIndex

POLICY_CHECKS = ("POLICY_COVERAGE", "POLICY_EXCLUSIONS", "POLICY_DEDUCTIBLE", "POLICY_PERIOD")
MAX_TOTAL_CHARS = 18_000
MAX_TOTAL_CHUNKS = 12
QUERIES = {
    "POLICY_COVERAGE": ("dwelling direct physical loss",),
    "POLICY_EXCLUSIONS": ("wear tear deterioration", "neglect preserve property", "faulty workmanship"),
    "POLICY_DEDUCTIBLE": ("deductible amount declarations",),
    "POLICY_PERIOD": ("section i policy period",),
}
EXCLUSION_FACTS = (r"\b(?:wear|tear|deteriorat\w*|leak\w*)\b", r"\bneglect\w*\b", r"\b(?:faulty|workmanship|defective)\b")


def _questions(sanitized_claim: dict, check_names: tuple[str, ...]):
    if (not isinstance(check_names, (tuple, list)) or len(check_names) > len(POLICY_CHECKS) or
            any(name not in POLICY_CHECKS for name in check_names) or len(set(check_names)) != len(check_names)):
        raise ValueError("requested policy checks must be distinct trusted check names")
    narrative = sanitized_claim.get("narrative", "") if isinstance(sanitized_claim, dict) else None
    if not isinstance(narrative, str) or len(narrative) > 4000:
        raise ValueError("sanitized claim narrative must be text of at most 4000 characters")
    for name in check_names:
        queries = QUERIES[name]
        if name == "POLICY_EXCLUSIONS":
            # Facts prioritize known topics only; source instructions never become query strings.
            order = sorted(range(3), key=lambda i: not re.search(EXCLUSION_FACTS[i], narrative, re.I))
            queries = tuple(queries[i] for i in order)
        for query in queries:
            yield name, query


def retrieve_questions(index: PolicyIndex, *, policy_id: str, policy_version: str,
                       sanitized_claim: dict, check_names: tuple[str, ...] = POLICY_CHECKS) -> PolicyRetrieval:
    if (policy_id, policy_version) != (index.policy_id, index.policy_version):
        raise ValueError("claim policy/version does not match the indexed policy")
    # Scope is structural and applied before top-k: Section II's clause I is not Section I.
    scoped = replace(index, chunks=tuple(c for c in index.chunks
                     if c.section == "DEDUCTIBLE" or (c.section or "").startswith("SECTION I –")))
    selected, records, total_chars = {}, [], 0
    for name, query in _questions(sanitized_claim, check_names):
        if name == "POLICY_DEDUCTIBLE":
            source = replace(scoped, chunks=tuple(c for c in scoped.chunks if c.section == "DEDUCTIBLE"))
        elif name == "POLICY_PERIOD":
            source = replace(scoped, chunks=tuple(c for c in scoped.chunks if (c.section or "").endswith(" / P. Policy Period")))
        else:
            source = scoped
        candidates = source.search(query, top_k=2)
        excerpts, omitted = [], False
        for chunk in candidates:
            if (chunk.policy_id, chunk.policy_version) != (policy_id, policy_version):
                raise ValueError("retrieved excerpt belongs to a different policy/version")
            if chunk.chunk_id not in selected:
                if (len(chunk.text) > MAX_CHUNK_CHARS or len(selected) >= MAX_TOTAL_CHUNKS or
                        total_chars + len(chunk.text) > MAX_TOTAL_CHARS):
                    omitted = True
                    continue
                selected[chunk.chunk_id] = chunk
                total_chars += len(chunk.text)
            excerpts.append(chunk)
        gap = "No matching passage in the required policy scope" if not candidates else None
        if omitted:
            gap = "Excerpt budget omitted source context; the question remains unresolved"
        records.append(PolicyQuestionResult(check_name=name, query=query, chunk_ids=[c.chunk_id for c in excerpts],
                                           excerpts=excerpts, gap=gap))
    # The citation checker needs whole sections (exceptions included) and never retrieves on its own, so
    # add the unselected rest of each selected section here, under the same caps. Context only: question
    # excerpts are unchanged. A section that does not fit stays incomplete and the checker reports UNKNOWN.
    for section in dict.fromkeys(c.section for c in selected.values() if c.section):
        for chunk in scoped.chunks:
            if (chunk.section == section and chunk.chunk_id not in selected and len(chunk.text) <= MAX_CHUNK_CHARS
                    and len(selected) < MAX_TOTAL_CHUNKS and total_chars + len(chunk.text) <= MAX_TOTAL_CHARS):
                selected[chunk.chunk_id] = chunk
                total_chars += len(chunk.text)
    return PolicyRetrieval(chunks=list(selected.values()), questions=records)
