"""Development regressions for exclusion quotes, semantic support and triage."""
from types import SimpleNamespace
from adjudicator.retrieval.exclusion_guide import QUOTE_MAX, QUOTE_MIN, exclusion_guide
from adjudicator.retrieval.questions import retrieve_questions
from test_policy_rules import CLAIM, eid, excerpts, index, judgment, reply, run  # noqa: F401 (index is a fixture)


def entries_for(chunks):
    return [SimpleNamespace(kind='POLICY_EXCERPT', evidence_id=eid(c), payload={'text': c.text, 'page_number': c.page_number})
            for c in chunks]


def pinned_guide(index):
    retrieval = retrieve_questions(index, policy_id=CLAIM.policy_id, policy_version=CLAIM.policy_version,
                                   sanitized_claim={'narrative': CLAIM.narrative})
    return {g['exclusion']: g for g in exclusion_guide(entries_for(retrieval.chunks))}, retrieval


def test_guide_points_each_exclusion_at_its_own_clause_in_the_pinned_policy(index):
    guide, retrieval = pinned_guide(index)
    texts = {eid(c): c.text for c in retrieval.chunks}
    expected = {'wear and tear': ('Wear and tear', 'Mold'), 'neglect': ('Neglect means', 'Landslide'),
                'faulty workmanship': ('workmanship', 'Weather conditions')}
    for topic, (must, must_not) in expected.items():
        entry = guide[topic]
        assert entry['evidence_id'] in texts and entry['quote_candidates'], topic
        quote, = entry['quote_candidates']
        assert must in quote and must_not not in quote, topic
        assert QUOTE_MIN <= len(quote) <= QUOTE_MAX and texts[entry['evidence_id']].count(quote) == 1
    workmanship, = guide['faulty workmanship']['quote_candidates']
    assert workmanship.startswith('3. Faulty, inadequate or defective:\na. Planning')
    assert '\nb. Design, specifications, workmanship' in workmanship


def test_missing_clause_is_listed_without_evidence_and_prose_neglect_is_not_a_heading():
    prose = SimpleNamespace(kind='POLICY_EXCERPT', evidence_id='ev_pol_x', payload={
        'text': 'We may refuse a claim where the insured shows neglect in reporting it.\n2. Other text here', 'page_number': 3})
    weather = SimpleNamespace(kind='WEATHER_CONTEXT', evidence_id='ev_wx', payload={'text': 'wear and tear (a) workmanship'})
    guide = exclusion_guide([prose, weather])
    assert [(g['exclusion'], g['evidence_id'], g['quote_candidates']) for g in guide] == [
        ('wear and tear', None, []), ('neglect', None, []), ('faulty workmanship', None, [])]


def test_guide_is_sent_in_the_recommendation_prompt(tmp_path, monkeypatch, index):
    _, client, _, _ = run(tmp_path, monkeypatch, index, [reply({'proposed_outcome': 'NEEDS_INFORMATION', 'findings': [],
                                                                 'unresolved_issues': []})])
    sent = client.calls[0]['user']
    assert '"exclusion_clause_guide"' in sent and 'Neglect means neglect' in sent
    assert 'exclusion_clause_guide' in client.calls[0]['system']


def guided(index, topic, category, summary):
    guide, _ = pinned_guide(index)
    entry = guide[topic]
    return {'category': category, 'summary': summary, 'evidence_ids': [entry['evidence_id']],
            'citations': [{'evidence_id': entry['evidence_id'], 'excerpt': q} for q in entry['quote_candidates']]}


def coverage(index):
    chunk = excerpts(index, 'POLICY_COVERAGE')[0]
    return {'category': 'COVERAGE', 'summary': 'Wind tore shingles off the dwelling roof: direct physical loss.',
            'evidence_ids': [eid(chunk)], 'citations': [{'evidence_id': eid(chunk),
            'excerpt': '1. We insure against risk of direct physical loss to\nproperty described in Coverages A and B.'}]}


def no_exclusions(index):
    return [guided(index, t, 'NO_EXCLUSION', f'The facts state sudden wind damage; no {t} cause is stated.')
            for t in ('wear and tear', 'neglect', 'faulty workmanship')]


def recommend(findings):
    return reply({'proposed_outcome': 'READY_FOR_REVIEW', 'findings': findings, 'unresolved_issues': []})


def test_guided_quotes_bind_and_reach_ready_under_unchanged_rules(tmp_path, monkeypatch, index):
    findings = [coverage(index), *no_exclusions(index)]
    result, client, checks, _ = run(tmp_path, monkeypatch, index, [recommend(findings), *[judgment()] * 4])
    assert {n: c.status for n, c in checks.items()} == dict.fromkeys(checks, 'SATISFIED')
    assert result.triage_outcome == 'READY_FOR_REVIEW', result.unresolved_issues
    workmanship = next(f for f in result.findings if f.category == 'NO_EXCLUSION' and 'workmanship' in f.summary)
    citation, = workmanship.citations
    assert citation.location_verified and citation.support_status == 'SUPPORTED'


def test_checker_prompt_treats_wind_as_compatible_with_no_neglect(tmp_path, monkeypatch, index):
    no_neglect = guided(index, 'neglect', 'NO_EXCLUSION', 'The facts state sudden wind damage; no neglect is stated.')
    result, client, _, _ = run(tmp_path, monkeypatch, index, [recommend([no_neglect]), judgment()])
    system = ' '.join(client.calls[1]['system'].split())
    assert 'For NO_EXCLUSION, identify the cause excluded by the one cited clause' in system
    assert 'Wind damage without stated neglect supports NO_EXCLUSION for the neglect clause.' in system
    assert 'If the facts state the cited excluded cause, return UNSUPPORTED.' in system
    citation, = next(f.citations for f in result.findings if f.category == 'NO_EXCLUSION')
    assert citation.location_verified and citation.support_status == 'SUPPORTED'


def test_neglect_stated_in_facts_still_flags_m3(tmp_path, monkeypatch, index):
    neglected = CLAIM.model_copy(update={'narrative': CLAIM.narrative + ' We neglected to cover the roof opening for five weeks.'})
    m3 = guided(index, 'neglect', 'EXCLUSION', 'The narrative states "we neglected to cover the roof opening for five weeks".')
    findings = [coverage(index), m3, *no_exclusions(index)[0:1], *no_exclusions(index)[2:3]]
    result, _, _, _ = run(tmp_path, monkeypatch, index, [recommend(findings), *[judgment()] * 4], claim=neglected)
    assert result.triage_outcome == 'FLAGGED_FOR_INVESTIGATION'
    # M3 has no finding of its own: rule out M1/M2 so the flag can only come from the supported neglect exclusion.
    ids = [f.finding_id for f in result.findings]
    assert 'rule-m1' not in ids and 'rule-m2' not in ids
    assert any(f.category == 'EXCLUSION' for f in result.findings)
    assert not any('M3 not applied' in e for e in result.validation_errors)


def test_unsupported_no_neglect_claim_cannot_become_ready(tmp_path, monkeypatch, index):
    # The recommender contradicts the synthetic claim facts and the checker rejects its assertion.
    neglected = CLAIM.model_copy(update={'narrative': CLAIM.narrative + ' We neglected to cover the roof opening for five weeks.'})
    findings = [coverage(index), *no_exclusions(index)]
    result, _, checks, _ = run(tmp_path, monkeypatch, index,
                               [recommend(findings), judgment(), judgment(), judgment('UNSUPPORTED'), judgment()],
                               claim=neglected)
    assert checks['POLICY_EXCLUSIONS'].status == 'UNRESOLVED'
    assert result.triage_outcome == 'NEEDS_INFORMATION'
