"""Phase 2A policy retrieval uses the approved source, never benchmark labels."""
import hashlib
import json
from pathlib import Path

import pytest

from adjudicator.retrieval.policy import MAX_CHUNK_CHARS, load_policy
from pdf_factory import make_pdf

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / 'configs/policy_manifest.json'


@pytest.fixture(scope='module')
def index():
    return load_policy(MANIFEST)


@pytest.mark.parametrize('query,page,excerpt', [
    ('dwelling direct physical loss', 8, 'We insure against risk'),
    ('wear tear deterioration', 9, 'Wear and tear'),
    ('windstorm hail', 10, 'Windstorm Or Hail'),
    ('neglect preserve property', 12, 'Neglect'),
    ('faulty workmanship', 12, 'workmanship'),
    ('policy period', 15, 'Policy Period'),
    ('deductible amount declarations', 3, 'DEDUCTIBLE'),
])
def test_questions_retrieve_expected_passages(index, query, page, excerpt):
    results = index.search(query)
    assert results and any(c.page_number == page and excerpt in c.text for c in results)


@pytest.mark.parametrize('query', ['quantum bananas', 'Texas windstorm endorsement', 'deductible amount 987654321'])
def test_irrelevant_or_absent_passage_is_a_gap(index, query):
    assert index.search(query) == []


def test_stable_page_local_chunks_and_extraction(index):
    other = load_policy(MANIFEST)
    assert index.chunks == other.chunks
    assert len({c.chunk_id for c in index.chunks}) == len(index.chunks)
    assert len(index.pages) == 22 and not any(p.low_text for p in index.pages)
    assert index.provenance['source_sha256'] == json.loads(MANIFEST.read_text())['sha256']
    assert index.provenance['extraction_version']
    for chunk in index.chunks:
        assert 1 <= chunk.page_number <= 22 and chunk.section
        assert len(chunk.text) <= MAX_CHUNK_CHARS
        assert chunk.policy_id == 'HO3_TX_WIND_V1'


def test_exclusions_keep_adjacent_exceptions_and_coverage_scope(index):
    wear = index.search('wear tear deterioration')
    assert any(c.page_number == 10 and 'any ensuing loss' in c.text for c in wear)
    faulty = index.search('faulty workmanship')
    assert any('any ensuing loss' in c.text for c in faulty)
    coverage = index.search('dwelling direct physical loss')
    assert coverage[0].page_number == 8
    assert 'Coverage A' in coverage[0].section
    assert 'Other Structures' in coverage[0].section


def test_initial_packet_is_bounded_and_rejects_wrong_policy(index):
    chunks = index.initial_chunks('HO3_TX_WIND_V1', '2026.1')
    assert {3, 8, 9, 10, 12, 15} <= {c.page_number for c in chunks}
    assert not {21, 22} & {c.page_number for c in chunks}
    assert all(c.section == 'DEDUCTIBLE' or c.section.startswith('SECTION I –') for c in chunks)
    assert len(chunks) <= 12 and len({c.chunk_id for c in chunks}) == len(chunks)
    with pytest.raises(ValueError, match='policy'):
        index.initial_chunks('another-policy', '2026.1')
    with pytest.raises(ValueError, match='policy'):
        index.initial_chunks('HO3_TX_WIND_V1', 'wrong')


def fixture_manifest(tmp_path, content, pages=1):
    path = tmp_path / 'policy.pdf'
    path.write_bytes(content)
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps(dict(policy_id='policy-1', policy_version='v1', path=str(path),
                                        sha256=hashlib.sha256(content).hexdigest(), page_count=pages)))
    return manifest


def test_low_text_pages_reported_and_not_indexed(tmp_path):
    manifest = fixture_manifest(tmp_path, make_pdf([(['Short'], False), (['DEDUCTIBLE', 'The deductible amount is shown in your policy declarations.'], False)]), 2)
    result = load_policy(manifest)
    assert result.pages[0].low_text and not result.pages[1].low_text
    assert {c.page_number for c in result.chunks} == {2}


def test_hash_and_page_count_mismatch_rejected(tmp_path):
    manifest = fixture_manifest(tmp_path, make_pdf([(['DEDUCTIBLE', 'The deductible amount is shown in your policy declarations.'], False)]), 2)
    with pytest.raises(ValueError, match='page count'):
        load_policy(manifest)
    data = json.loads(manifest.read_text())
    data['sha256'] = '0' * 64
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='hash'):
        load_policy(manifest)


def test_bad_pdf_and_invalid_query_limits(tmp_path, index):
    with pytest.raises(ValueError, match='PDF'):
        load_policy(fixture_manifest(tmp_path, b'not a pdf'))
    for limit in (0, 13, True, 1.5):
        with pytest.raises(ValueError):
            index.search('deductible', top_k=limit)
    with pytest.raises(ValueError):
        index.search('x' * 501)


def test_encrypted_policy_rejected(tmp_path):
    import io
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(io.BytesIO(make_pdf([(['Policy source text for password protected policy.'], False)])))
    writer = PdfWriter()
    writer.append_pages_from_reader(reader)
    writer.encrypt('private-password')
    out = io.BytesIO()
    writer.write(out)
    with pytest.raises(ValueError, match='password-protected'):
        load_policy(fixture_manifest(tmp_path, out.getvalue()))


def test_excerpts_exist_on_their_attributed_source_page(index):
    from pypdf import PdfReader
    reader = PdfReader(ROOT / 'data/policies/ho3_sample_policy_v1.pdf')
    if reader.is_encrypted:
        reader.decrypt('')
    for chunk in index.chunks:
        source = ' '.join(reader.pages[chunk.page_number - 1].extract_text().split())
        assert ' '.join(chunk.text.split()) in source
