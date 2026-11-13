"""Transport timeouts must never enlarge the remaining run allowance."""
import httpx
import pytest
from adjudicator.llm.client import OpenAICompatibleClient


def test_small_remaining_deadline_is_passed_without_floor():
    seen=[]
    def respond(request):
        seen.append(request.extensions['timeout'])
        return httpx.Response(200,json={'choices':[{'message':{'content':'{}'}}]})
    client=OpenAICompatibleClient('https://example.invalid/v1','synthetic-key','fake',
        http=httpx.Client(transport=httpx.MockTransport(respond)))
    assert client.complete('s','u',max_output_tokens=10,deadline_s=0.001).ok
    assert all(value==0.001 for value in seen[0].values())


@pytest.mark.parametrize('deadline',[0,-1,float('nan'),float('inf'),True])
def test_invalid_deadline_prevents_transport_dispatch(deadline):
    def forbidden(request):
        pytest.fail('invalid deadline must not dispatch')
    client=OpenAICompatibleClient('https://example.invalid/v1','synthetic-key','fake',
        http=httpx.Client(transport=httpx.MockTransport(forbidden)))
    reply=client.complete('s','u',max_output_tokens=10,deadline_s=deadline)
    assert not reply.ok and reply.error_kind=='TIMEOUT'
@pytest.mark.parametrize('effort',[None,'low'])
def test_reasoning_effort_is_sent_only_when_configured(effort):
    import json
    bodies=[]
    def respond(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200,json={'choices':[{'message':{'content':'{}'}}]})
    client=OpenAICompatibleClient('https://example.invalid/v1','synthetic-key','fake',
        http=httpx.Client(transport=httpx.MockTransport(respond)),reasoning_effort=effort)
    assert client.complete('s','u',max_output_tokens=10,deadline_s=5).ok
    assert bodies[0].get('reasoning_effort')==effort and ('reasoning_effort' in bodies[0])==bool(effort)
