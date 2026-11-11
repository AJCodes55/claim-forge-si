"""Page-local policy extraction and bounded lexical retrieval for the fixed corpus."""

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field
from pypdf import PdfReader

from adjudicator.contracts.schemas import PolicyChunk

EXTRACTION_VERSION = 'policy-lines-v1'
MAX_CHUNK_CHARS = 2200
INITIAL_QUERIES = (
    'dwelling direct physical loss', 'deductible amount declarations',
    'wear tear deterioration', 'neglect preserve property',
    'faulty workmanship', 'section i policy period',
)
STOP_WORDS = {'a', 'an', 'and', 'are', 'does', 'for', 'in', 'is', 'of', 'on', 'or',
              'the', 'to', 'what', 'which', 'with', 'under', 'this', 'my'}
HEADING = re.compile(r'^(?:SECTION [IVX]+\b|DEDUCTIBLE$|[A-Z]\. [A-Z])')


class PolicyManifest(BaseModel):
    policy_id: str = Field(pattern=r'^[A-Za-z0-9_\-]{3,64}$')
    policy_version: str = Field(min_length=1, max_length=32)
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    page_count: int = Field(ge=1, le=100)


def _tokens(text: str) -> set[str]:
    # Search joins printed line-break hyphenation; returned excerpts keep source spelling.
    text = re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text)
    return set(re.findall(r'[a-z0-9]+', text.lower())) - STOP_WORDS


@dataclass(frozen=True)
class PolicyPage:
    page_number: int
    text_chars: int
    low_text: bool


@dataclass(frozen=True)
class PolicyIndex:
    policy_id: str
    policy_version: str
    chunks: tuple[PolicyChunk, ...]
    pages: tuple[PolicyPage, ...]
    provenance: dict

    def search(self, question: str, top_k: int = 3) -> list[PolicyChunk]:
        if (not isinstance(question, str) or len(question) > 500 or
                type(top_k) is not int or not 1 <= top_k <= 12):
            raise ValueError('policy query must be at most 500 characters and top_k between 1 and 12')
        # shortcut: all informative terms must match; add ranking only after measured misses.
        terms = _tokens(question)
        if not terms:
            return []
        matches = [i for i, chunk in enumerate(self.chunks)
                   if terms <= _tokens(f'{chunk.section}\n{chunk.text}')]
        matches.sort(key=lambda i: (not terms <= _tokens(self.chunks[i].section or ''), i))
        selected: list[int] = []
        for position in matches:
            # Include continuation context without attributing another page's words to this page.
            nearby = [position, position + 1, position - 1]
            for i in nearby:
                if 0 <= i < len(self.chunks) and self.chunks[i].section == self.chunks[position].section and i not in selected:
                    selected.append(i)
                    if len(selected) == top_k:
                        return [self.chunks[n] for n in selected]
        return [self.chunks[n] for n in selected]

    def initial_chunks(self, policy_id: str, policy_version: str) -> list[PolicyChunk]:
        if (policy_id, policy_version) != (self.policy_id, self.policy_version):
            raise ValueError('claim policy/version does not match the indexed policy')
        selected = {}
        for query in INITIAL_QUERIES:
            for chunk in self.search(query, top_k=2):
                # The dwelling task uses property coverage, never Section II liability clauses.
                if chunk.section == 'DEDUCTIBLE' or (chunk.section or '').startswith('SECTION I –'):
                    selected.setdefault(chunk.chunk_id, chunk)
        return list(selected.values())


def _page_text(page) -> str:
    lines = (page.extract_text() or '').splitlines()
    # Trim only margins: removing an interior line would fabricate a noncontiguous quote.
    header = next((i for i, line in enumerate(lines)
                   if 'Copyright' in line and 'Insurance Services Office' in line), None)
    if header is not None:
        lines = lines[header + 1:]
    while lines and (not lines[-1].strip() or lines[-1].strip() == 'SAMPLE'):
        lines.pop()
    return '\n'.join(line.rstrip() for line in lines).strip()


def _parts(text: str):
    """Split long sections on whole source lines; no source text is invented or omitted."""
    lines, size = [], 0
    for line in text.splitlines():
        if len(line) > MAX_CHUNK_CHARS:
            raise ValueError('PDF has an unsupported overlong text line')
        if lines and (size + len(line) + 1 > MAX_CHUNK_CHARS or
                      (re.match(r'^\(\d+\) [A-Z]', line) and size > MAX_CHUNK_CHARS // 2)):
            yield '\n'.join(lines)
            lines, size = [], 0
        lines.append(line)
        size += len(line) + 1
    if lines:
        yield '\n'.join(lines)


def _chunks(text: str, page_number: int, section: str, manifest: PolicyManifest):
    sections, lines = [], []
    source_lines = text.splitlines()
    for position, line in enumerate(source_lines):
        if HEADING.match(line):
            if lines:
                sections.append((section, '\n'.join(lines)))
                lines = []
            if line.startswith('SECTION ') or line == 'DEDUCTIBLE':
                section = line
            else:
                heading = line
                if line.endswith(('–', '—')) and position + 1 < len(source_lines):
                    heading += ' ' + source_lines[position + 1]
                section = section.split(' / ')[0] + ' / ' + heading
        lines.append(line)
    if lines:
        sections.append((section, '\n'.join(lines)))
    result = []
    for label, body in sections:
        for part in _parts(body):
            digest = hashlib.sha256(f'{manifest.sha256}:{page_number}:{len(result)}:{label}:{part}'.encode()).hexdigest()[:16]
            result.append(PolicyChunk(chunk_id=f'pol_p{page_number}_{digest}', policy_id=manifest.policy_id,
                                      policy_version=manifest.policy_version, page_number=page_number,
                                      section=label, text=part))
    return result, section


def load_policy(manifest_path: Path) -> PolicyIndex:
    """Verify the pinned bytes before indexing. Relative PDF paths are repository-relative."""
    manifest_path = Path(manifest_path)
    try:
        manifest = PolicyManifest.model_validate_json(manifest_path.read_text())
        source_path = Path(manifest.path)
        if not source_path.is_absolute():
            source_path = manifest_path.resolve().parent.parent / source_path
        source = source_path.read_bytes()
    except (OSError, ValueError) as exc:
        raise ValueError('policy manifest or source could not be loaded') from exc
    if hashlib.sha256(source).hexdigest() != manifest.sha256:
        raise ValueError('policy source hash does not match its manifest')
    try:
        reader = PdfReader(io.BytesIO(source))
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('password-protected PDF is unsupported')
        if len(reader.pages) != manifest.page_count:
            raise ValueError('policy page count does not match its manifest')
        chunks, diagnostics, section = [], [], 'Policy opening'
        for number, page in enumerate(reader.pages, 1):
            text = _page_text(page)
            chars = len(''.join(text.split()))
            diagnostics.append(PolicyPage(page_number=number, text_chars=chars, low_text=chars < 40))
            if chars >= 40:
                parts, section = _chunks(text, number, section, manifest)
                chunks.extend(parts)
    except Exception as exc:
        raise ValueError(f'policy PDF extraction failed: {exc}') from exc
    return PolicyIndex(manifest.policy_id, manifest.policy_version, tuple(chunks), tuple(diagnostics),
                       {'method': 'bounded lexical search with page-local continuation context',
                        'extraction_version': EXTRACTION_VERSION, 'source_sha256': manifest.sha256,
                        'page_count': manifest.page_count,
                        'low_text_pages': [p.page_number for p in diagnostics if p.low_text]})
