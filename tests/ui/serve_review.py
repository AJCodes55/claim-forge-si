"""Offline browser fixture: saved review gates and lost review/resume acknowledgements.
No .env, live model, real claimant or frozen benchmark execution. Never imported by app.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import uvicorn
from starlette.responses import JSONResponse
from adjudicator.api.app import create_app
from adjudicator.contracts.schemas import ClaimInput
from adjudicator.ingestion.intake import submit_claim
from adjudicator.llm.client import FakeModelClient, ModelReply
from adjudicator.retrieval.policy import load_policy
from adjudicator.settings import Settings
from adjudicator.storage.db import connect
from adjudicator.workflows.investigation import investigate_case

class LostAcknowledgements:
    def __init__(self,app): self.app=app;self.pending={'reviews','resume','recover'}
    async def __call__(self,scope,receive,send):
        operation=scope.get('path','').rsplit('/',1)[-1]
        if scope['type']!='http' or scope['method']!='POST' or operation not in self.pending:
            return await self.app(scope,receive,send)
        messages=[]
        async def capture(message): messages.append(message)
        await self.app(scope,receive,capture)
        start=next(m for m in messages if m['type']=='http.response.start')
        if start['status'] in (200,202):
            self.pending.remove(operation)
            return await JSONResponse({'code':'DATABASE_UNAVAILABLE','message':'Synthetic lost acknowledgement.','issues':[]},status_code=503)(scope,receive,send)
        for message in messages: await send(message)

def client():
    return FakeModelClient([ModelReply(ok=True,model_id='fake-model',content='{"proposed_outcome":"NEEDS_INFORMATION","findings":[],"unresolved_issues":["Synthetic inspection context required."]}',usage={'total_tokens':25})])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8769)
    parser.add_argument('--directory',type=Path,default=Path('var/review-preview'))
    parser.add_argument('--lost-acks',action='store_true')
    args=parser.parse_args()
    settings=Settings(_env_file=None,app_profile='test',weather_mode='REPLAYED',sqlite_path=args.directory/'preview.sqlite3',upload_root=args.directory/'uploads')
    index=load_policy(settings.policy_manifest_path)
    source=Path(__file__).resolve().parents[1]/'fixtures/contracts/ClaimInput__structured_ready.json'
    with closing(connect(settings.sqlite_path)) as conn:
        for name in ['review-followup-001','review-override-001','review-accept-001']:
            if conn.execute('SELECT 1 FROM cases WHERE case_id=?',(name,)).fetchone():continue
            value=json.loads(source.read_text(encoding='utf-8'));value['case_id']=name
            case=submit_claim(conn,settings.upload_root,ClaimInput.model_validate(value))
            investigate_case(conn,case_id=name,run_id='run-'+name,expected_case_version=case.version,client_factory=client,index=index,workflow_mode='ONE_PASS_BASELINE')
        # Controlled failure through the real workflow leaves durable partial
        # evidence and a FAILED lease; no saved state/accounting is fabricated.
        name='review-recover-001'
        if not conn.execute('SELECT 1 FROM cases WHERE case_id=?',(name,)).fetchone():
            value=json.loads(source.read_text(encoding='utf-8'));value['case_id']=name
            case=submit_claim(conn,settings.upload_root,ClaimInput.model_validate(value))
            class FailedClient:
                model_id='fake-model'
                def complete(self,*args,**kwargs):raise RuntimeError('Synthetic interrupted execution')
            try:
                investigate_case(conn,case_id=name,run_id='run-'+name,expected_case_version=case.version,client_factory=FailedClient,index=index,workflow_mode='ONE_PASS_BASELINE')
            except RuntimeError as failure:
                if str(failure)!='Synthetic interrupted execution':raise
    app=create_app(settings,index=index,client_factory=client)
    if args.lost_acks:app.add_middleware(LostAcknowledgements)
    uvicorn.run(app,host='127.0.0.1',port=args.port,access_log=False,log_level='warning')

if __name__=='__main__':main()
