"""Follow-up F-033: point the recommender at each exclusion's own clause inside large excerpts.

The frozen run showed the model quoting real text from the wrong clause of a correct
chunk (for example earth movement for "no neglect"). This module cuts exact quote
candidates out of the already-retrieved, already-screened policy excerpt text. It
adds no retrieval, no model call and no permission: it only changes what the
recommendation prompt displays (run_recommendation). Verifier and readiness rules
are unchanged.
"""
import re

QUOTE_MIN, QUOTE_MAX = 20, 300  # same span limits the recommendation prompt enforces
# Topic -> pattern for the line that names the clause. Neglect must be the numbered
# heading, so other prose mentioning neglect is never offered as the clause.
TOPICS = (
    ('wear and tear', re.compile(r'\bwear and tear\b', re.I)),
    ('neglect', re.compile(r'^\s*\d{1,2}\.\s*neglect\b', re.I)),
    ('faulty workmanship', re.compile(r'\bworkmanship\b', re.I)),
)
# A list item starts with "(6)", "(a)", "5." or "b." at the start of a line.
ITEM = re.compile(r'^\s*(?:\(\w{1,4}\)|\d{1,2}\.|[a-z]\.)\s')


def _candidates(text: str, pattern: re.Pattern) -> list[str]:
    lines = text.split('\n')
    hit = next((i for i, line in enumerate(lines) if pattern.search(line)), None)
    if hit is None:
        return []
    start = next((i for i in range(hit, -1, -1) if ITEM.match(lines[i])), hit)
    end = next((i for i in range(hit + 1, len(lines)) if ITEM.match(lines[i])), len(lines))
    found = []
    # The list lead-in ("3. Faulty, inadequate or defective:") gives the item its meaning.
    lead = next((i for i in range(start - 1, max(start - 7, -1), -1)
                 if ITEM.match(lines[i]) and lines[i].rstrip().endswith(':')), None)
    if lead is not None:
        found.append(lines[lead])
    item = '\n'.join(lines[start:end])
    if len(item) > QUOTE_MAX:
        # Keep the item only up to its first sentence or list terminator.
        stop = next((i for i in range(hit, end) if lines[i].rstrip().endswith((';', '.'))), None)
        item = '\n'.join(lines[start:stop + 1]) if stop is not None else ''
    found.append(item)
    # Only spans the citation rules accept: bounded and unique within this excerpt.
    return [c for c in dict.fromkeys(found) if QUOTE_MIN <= len(c) <= QUOTE_MAX and text.count(c) == 1]


def exclusion_guide(entries) -> list[dict]:
    """One entry per exclusion topic: the first policy excerpt holding its clause, plus exact quotes.

    Entries are the scoped EvidenceEntry list already shown to the model. A topic with no
    matching clause is listed with no evidence, so the gap stays visible rather than guessed.
    """
    excerpts = [e for e in entries if e.kind == 'POLICY_EXCERPT' and isinstance(e.payload.get('text'), str)]
    guide = []
    for topic, pattern in TOPICS:
        match = next(((e, quotes) for e in excerpts if (quotes := _candidates(e.payload['text'], pattern))), None)
        guide.append({'exclusion': topic, 'evidence_id': match[0].evidence_id if match else None,
                      'page_number': match[0].payload.get('page_number') if match else None,
                      'quote_candidates': match[1] if match else []})
    return guide
