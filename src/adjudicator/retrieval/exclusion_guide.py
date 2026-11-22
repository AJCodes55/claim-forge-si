"""Point the recommender at each exclusion's own clause inside large excerpts.

The frozen run showed the model quoting real text from the wrong clause of a correct
chunk (for example earth movement for "no neglect"). This module cuts one exact
quote per clause out of the already-retrieved, already-screened policy excerpt
text for the recommendation prompt (run_recommendation).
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


def _quote(text: str, pattern: re.Pattern) -> str | None:
    lines = text.split('\n')
    hit = next((i for i, line in enumerate(lines) if pattern.search(line)), None)
    if hit is None:
        return None
    start = next((i for i in range(hit, -1, -1) if ITEM.match(lines[i])), hit)
    end = next((i for i in range(hit + 1, len(lines)) if ITEM.match(lines[i])), len(lines))
    item = '\n'.join(lines[start:end])
    if len(item) > QUOTE_MAX:
        # Keep the item only up to its first sentence or list terminator.
        stop = next((i for i in range(hit, end) if lines[i].rstrip().endswith((';', '.'))), None)
        if stop is None:
            return None
        end = stop + 1
        item = '\n'.join(lines[start:end])
    # Include the heading and intervening lines verbatim when they fit, so a caller can copy one span.
    lead = next((i for i in range(start - 1, max(start - 7, -1), -1)
                 if ITEM.match(lines[i]) and lines[i].rstrip().endswith(':')), start)
    with_heading = '\n'.join(lines[lead:end])
    return next((quote for quote in (with_heading, item)
                 if QUOTE_MIN <= len(quote) <= QUOTE_MAX and text.count(quote) == 1), None)


def exclusion_guide(entries) -> list[dict]:
    """One entry per exclusion topic: the first policy excerpt holding a usable exact quote.

    Entries are the scoped EvidenceEntry list already shown to the model. A topic with no
    matching clause is listed with no evidence, so the gap stays visible rather than guessed.
    """
    excerpts = [e for e in entries if e.kind == 'POLICY_EXCERPT' and isinstance(e.payload.get('text'), str)]
    guide = []
    for topic, pattern in TOPICS:
        match = next(((e, quote) for e in excerpts if (quote := _quote(e.payload['text'], pattern))), None)
        guide.append({'exclusion': topic, 'evidence_id': match[0].evidence_id if match else None,
                      'page_number': match[0].payload.get('page_number') if match else None,
                      'quote_candidates': [match[1]] if match else []})
    return guide
