"""Partial declarations keep independent facts but cannot satisfy the period gate."""
from fastapi.testclient import TestClient
from adjudicator.api.app import create_app
from test_api import BASE,index,claim,start,wait
from test_api_runtime import settings

def test_partial_date_http_roundtrip_and_period_gate(tmp_path,index):
    with TestClient(create_app(settings(tmp_path),index=index),base_url=BASE) as client:
        body=claim(index,'partial-http-001')
        response=client.post('/api/cases',json={'claim':body,'declarations':{'case_id':body['case_id'],
            'policy_period_start':None,'policy_period_end':None,'coverage_a_limit':'350000.00','deductible_all_perils':'2500.00'}})
        assert response.status_code==201,response.text
        saved=client.get('/api/cases/partial-http-001').json()
        assert saved['declarations']['policy_period_start'] is None
        assert saved['declarations']['deductible_all_perils']=='2500.00'
        job=start(client,response.json()).json();assert wait(client,job)['status']=='SUCCEEDED'
        checks=client.get('/api/cases/partial-http-001/runs/'+job['run_id']+'/checks').json()
        by_name={row['check']['name']:row['check'] for row in checks}
        assert by_name['POLICY_PERIOD']['status']=='UNRESOLVED'
        assert by_name['POLICY_DEDUCTIBLE']['status']=='SATISFIED'
        assert client.get(job['result_url']).json()['triage_outcome']=='NEEDS_INFORMATION'
