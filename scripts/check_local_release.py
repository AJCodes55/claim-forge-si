"""Repeatable offline real-server integration gate; no keys or benchmark runs.

Run from a source checkout with the locked project environment:
    uv run python scripts/check_local_release.py
Every run creates a new ignored var/release-checks directory and owns only its
child loopback server. It never resets user data or imports frozen case datasets.
"""
from __future__ import annotations
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ['styles.css', 'app.mjs', 'intake.mjs', 'progress-state.mjs', 'progress-view.mjs', 'review-state.mjs', 'review-view.mjs']

class GateFailure(RuntimeError):
    pass

def require(condition, name):
    if not condition:
        raise GateFailure(name)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        raise GateFailure('release gate refuses HTTP redirects')


class LocalServer:
    def __init__(self, directory):
        self.directory = directory
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self.port = sock.getsockname()[1]
        self.base = f'http://127.0.0.1:{self.port}'
        self.process = None
        self.log = None
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def start(self):
        # Explicit env overrides pin an isolated offline profile. Do not print or
        # persist the inherited environment, and never pass keys in arguments.
        env = dict(os.environ)
        env.update(SQLITE_PATH=str(self.directory/'gate.sqlite3'), UPLOAD_ROOT=str(self.directory/'uploads'),
            APP_PROFILE='test', WEATHER_MODE='REPLAYED', COURSE_LLM_API_KEY='',
            COURSE_LLM_BASE_URL='http://127.0.0.1:1', COURSE_LLM_MODEL='@30875-fall26-openai/gpt-5-nano',
            POLICY_MANIFEST_PATH=str(ROOT/'configs/policy_manifest.json'), MAX_TOKENS='36000', MAX_REPLANS='2', MAX_TOOL_ATTEMPTS='8', MAX_ACTIVE_SECONDS='120')
        env['PYTHONPATH'] = str(ROOT/'src')
        self.log = (self.directory/'server.log').open('ab')
        nonce = uuid.uuid4().hex
        ready = self.directory/('ready-'+nonce+'.json')
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--serve-child',
            str(self.port), str(ready), nonce],
            cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        deadline = time.monotonic()+20
        while time.monotonic()<deadline:
            require(self.process.poll() is None, 'local server exited during startup')
            # HTTP health alone cannot identify our process if another server
            # occupied the chosen port. Only our post-bind child hook writes this
            # per-start receipt; a stale receipt cannot survive a restart nonce.
            if not ready.exists():
                time.sleep(.05)
                continue
            try:
                bound = json.loads(ready.read_text(encoding='utf-8'))
            except json.JSONDecodeError:
                continue
            require(bound.get('nonce')==nonce and bound.get('port')==self.port, 'owned server readiness does not match')
            try:
                config = self.request('GET', '/api/config')
                require(config['offline'] and config['weather_mode']=='REPLAYED' and config['model_id']=='fake-model', 'server is not the offline fixture')
                return config
            except (URLError, TimeoutError):
                time.sleep(.1)
        raise GateFailure('local server startup timed out')

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill(); self.process.wait(timeout=5)
        if self.log is not None:
            self.log.close()

    def request(self, method, path, body=None, *, status=200, headers=None, raw=False):
        require(path.startswith('/') and not path.startswith('//'), 'invalid local request path')
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        request_headers = {'Origin':self.base, **(headers or {})}
        if data is not None and not isinstance(body, bytes): request_headers['Content-Type']='application/json'
        try:
            response = self.opener.open(Request(self.base+path, data=data, method=method, headers=request_headers), timeout=10)
        except HTTPError as failure:
            response = failure
        with response:
            value = response.read()
            require(response.status==status, f'{method} {path}: expected HTTP {status}, got {response.status}')
            return (value, {key.lower():value for key,value in response.headers.items()}) if raw else json.loads(value)

    def finish(self, job):
        deadline = time.monotonic()+35
        while time.monotonic()<deadline:
            saved = self.request('GET', job['status_url'])
            if saved['status'] not in ('QUEUED', 'RUNNING'):
                require(saved['status']=='SUCCEEDED', 'offline job failed or was interrupted')
                return self.request('GET', job['result_url'])
            time.sleep(.05)
        raise GateFailure('offline job timed out')

def run(directory):
    server = LocalServer(directory)
    passed = []
    mark = passed.append
    fixture = json.loads((ROOT/'tests/fixtures/contracts/ClaimInput__structured_ready.json').read_text(encoding='utf-8'))
    try:
        config = server.start()
        root, headers = server.request('GET', '/', raw=True)
        require(b'review-heading' in root and "default-src 'none'" in headers.get('content-security-policy',''), 'packaged UI/CSP missing')
        for asset in ASSETS:
            body, _ = server.request('GET', '/ui/'+asset, raw=True)
            require(body, 'packaged UI asset is empty')
        server.request('GET', '/.env', status=404)
        server.request('GET', '/data/policies/ho3_sample_policy_v1.pdf', status=404)
        server.request('GET', '/api/cases', headers={'Origin':'https://invalid.example'}, status=403)
        mark('real loopback startup, eight packaged assets and private/origin boundaries')

        def claim(case_id):
            value = json.loads(json.dumps(fixture));value['case_id']=case_id
            value['policy_id']=config['policy_id'];value['policy_version']=config['policy_version']
            return value
        invalid = claim('release-invalid-001');invalid['invoice']['line_items'][0]['quantity']='-1'
        server.request('POST', '/api/cases', {'claim':invalid}, status=422)
        server.request('GET', '/api/cases/release-invalid-001', status=404)
        mark('invalid input rejected without creating a saved claim')
        value=claim('release-normal-001')
        state=server.request('POST','/api/cases',{'claim':value},status=201)
        start={'case_id':state['case_id'],'action_id':'release-start-001','expected_case_version':state['version'],'workflow_mode':'ONE_PASS_BASELINE'}
        scope='/api/cases/'+state['case_id']
        job=server.request('POST',scope+'/investigations',start,status=202)
        require(server.request('POST',scope+'/investigations',start,status=202)['job_id']==job['job_id'],'duplicate start created a new job')
        parent=server.finish(job)
        require(parent['arithmetic']['status']=='CONSISTENT' and parent['model_id']=='fake-model','offline arithmetic/model mismatch')
        before=server.request('GET',scope)['state']
        require(before['execution_state']=='AWAITING_REVIEW' and parent['triage_outcome']=='NEEDS_INFORMATION','missing policy conditions did not stay unresolved')
        mark('structured intake, explicit start, duplicate receipt and conservative saved recommendation')
        for kind, expected in [('evidence','adjudicator-shared-evidence-v1'),('trace','adjudicator-shared-trace-v1')]:
            export=server.request('GET',scope+'/runs/'+job['run_id']+'/exports/'+kind)
            require(export['format']==expected,'incorrect sanitized export format')
            # Inspect field names only: no raw exported text is retained in report.
            require(not any(key in json.dumps(export) for key in ['"masking_key"','"request_json"','"api_key"']), 'private field in export')
            if kind=='trace':
                (directory/'sample_trace.json').write_text(json.dumps(export,indent=2)+'\n',encoding='utf-8')
        mark('masked evidence and code-only trace export contracts')
        action={'case_id':state['case_id'],'run_id':job['run_id'],'action_id':'release-review-001','expected_case_version':before['version'],
            'reviewer_id':'synthetic-release-check','decision':'REQUEST_MORE_EVIDENCE','followup_question':'Inspect new synthetic roof observations.',
            'followup_checks':[],'submitted_at':datetime.now(UTC).isoformat()}
        server.request('POST',scope+'/reviews',{**action,'expected_case_version':1},status=409)
        approved=server.request('POST',scope+'/reviews',action)
        queued=server.request('GET',scope+'/continuations/'+action['action_id'])
        require(queued['status']=='QUEUED' and queued['parent_run_id']==job['run_id'],'approval did not save queued lineage')
        server.stop();server.start()
        restored=server.request('GET',scope+'/continuations/'+action['action_id'])
        require(restored==queued and server.request('GET',scope)['state']['version']==approved['version'],'restart changed saved approval')
        require(server.request('GET',scope+'/jobs')['active'] is None,'reload dispatched approved work')
        mark('stale review rejected; queued human approval survives actual server restart without dispatch')
        resume={'case_id':state['case_id'],'parent_run_id':job['run_id'],'review_action_id':action['action_id'],
            'action_id':'release-resume-001','expected_case_version':approved['version'],'additional_context':'Synthetic inspection observed newly lifted shingles.'}
        child_job=server.request('POST',scope+'/resume',resume,status=202)
        child=server.finish(child_job)
        require(server.request('POST',scope+'/resume',resume,status=202)['job_id']==child_job['job_id'],'resume retry created a second job')
        require(child['run_id']==queued['child_run_id'] and child['counters']['model_calls']==parent['counters']['model_calls']+1
            and child['counters']['replans']==parent['counters']['replans']+1,'child lineage or cumulative counters changed')
        require(server.request('GET',job['result_url'])==parent,'parent recommendation mutated')
        current=server.request('GET',scope)['state']
        accept={'case_id':state['case_id'],'run_id':child['run_id'],'action_id':'release-accept-001','expected_case_version':current['version'],
            'reviewer_id':'synthetic-release-check','decision':'ACCEPT_RECOMMENDATION','submitted_at':datetime.now(UTC).isoformat()}
        completed=server.request('POST',scope+'/reviews',accept)
        require(completed['execution_state']=='COMPLETED','human acceptance did not complete triage')
        require(server.request('POST',scope+'/reviews',accept)==completed,'identical human action did not replay')
        mark('explicit bounded child, cumulative accounting, immutable parent and idempotent human completion')
        # PDF fixture generation stays in the source-checkout QA layer. No real
        # document is uploaded and original statement amounts are never autofixed.
        sys.path.insert(0,str(ROOT/'tests'))
        from pdf_factory import make_pdf, INVOICE_LINES
        pdf=make_pdf([(INVOICE_LINES,False)])
        boundary='adjudicator-release-boundary'
        upload=(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode()+pdf+f'\r\n--{boundary}--\r\n'.encode())
        artifact=server.request('POST','/api/cases/release-pdf-001/uploads',upload,status=201,headers={'Content-Type':'multipart/form-data; boundary='+boundary})
        pdf_claim=claim('release-pdf-001');invoice=pdf_claim.pop('invoice');pdf_claim.update(input_mode='PDF_UPLOAD',artifact_id=artifact['artifact_id'])
        draft=server.request('POST','/api/cases',{'claim':pdf_claim},status=201)
        pdf_scope='/api/cases/release-pdf-001'
        early={**start,'case_id':draft['case_id'],'action_id':'release-pdf-start','expected_case_version':draft['version']}
        blocked=server.request('POST',pdf_scope+'/investigations',early,status=409)
        require(blocked['code']=='CONFIRMATION_REQUIRED','PDF draft bypassed confirmation')
        confirmation={'case_id':draft['case_id'],'action_id':'release-pdf-confirm','artifact_id':artifact['artifact_id'],
            'draft_version':draft['draft_version'],'expected_case_version':draft['version'],'confirmed_invoice':invoice,
            'discrepancy_note':'Synthetic release fixture manually reviewed against stated values; original totals retained.'}
        confirmed=server.request('POST',pdf_scope+'/confirm',confirmation)
        require(confirmed['execution_state']=='VALIDATED' and server.request('POST',pdf_scope+'/confirm',confirmation)==confirmed,'PDF confirmation idempotency failed')
        pdf_job=server.request('POST',pdf_scope+'/investigations',{**early,'expected_case_version':confirmed['version']},status=202)
        server.finish(pdf_job)
        mark('real multipart PDF upload, blocked pre-confirmation start, explicit review and investigation')
        flagged_claim=claim('release-flagged-001');flagged_claim['invoice']['stated_total']='999999.00'
        flagged_state=server.request('POST','/api/cases',{'claim':flagged_claim},status=201)
        flagged_scope='/api/cases/'+flagged_state['case_id']
        flagged_job=server.request('POST',flagged_scope+'/investigations',{**start,'case_id':flagged_state['case_id'],
            'action_id':'release-flagged-start','expected_case_version':flagged_state['version']},status=202)
        flagged=server.finish(flagged_job)
        require(flagged['triage_outcome']=='FLAGGED_FOR_INVESTIGATION' and flagged['arithmetic']['status']=='MISMATCH','material invoice inconsistency was not flagged')
        saved=server.request('GET',flagged_scope)
        require(saved['confirmed_invoice']['stated_total']=='999999.00','stated invoice was silently corrected')
        more={**action,'case_id':flagged_state['case_id'],'run_id':flagged_job['run_id'],
            'action_id':'release-flagged-review','expected_case_version':saved['state']['version']}
        queued_state=server.request('POST',flagged_scope+'/reviews',more)
        cancelled=server.request('POST',flagged_scope+'/cancel',{'case_id':flagged_state['case_id'],'expected_case_version':queued_state['version']})
        require(cancelled['execution_state']=='CANCELLED'
            and server.request('GET',flagged_scope+'/continuations/'+more['action_id'])['status']=='CANCELLED','cancellation did not close saved approval')
        require(server.request('GET',flagged_job['result_url'])==flagged,'cancellation rewrote saved findings')
        mark('material arithmetic flag with original statements retained; queued approval cancellation keeps result')
        missing_claim=claim('release-weather-001');missing_claim['location']={'latitude':0,'longitude':0}
        missing_state=server.request('POST','/api/cases',{'claim':missing_claim},status=201)
        missing_job=server.request('POST','/api/cases/release-weather-001/investigations',{**start,'case_id':missing_state['case_id'],
            'action_id':'release-weather-start','workflow_mode':'FIXED_SEQUENCE_CONTROL','expected_case_version':missing_state['version']},status=202)
        missing=server.finish(missing_job)
        require(missing['weather'] and missing['weather']['status']=='ERROR' and missing['weather']['provenance_mode']=='REPLAYED' and missing['triage_outcome']=='NEEDS_INFORMATION','missing replay weather became confident triage')
        mark('fixed control missing-weather path remains unresolved without live-source fallback')
        return {'status':'PASS','checks':passed,'offline':True,'model':'fake-model','weather':'REPLAYED',
            'limitations':['Offline wiring only; no live model quality/latency/cost claim.','Browser interaction, crash injection and platform checks are separate evidence.','Native macOS and independent teammate run remain pending.']}
    except Exception as failure:
        failure.completed_checks=passed
        raise
    finally:
        server.stop()

def serve_child(port, ready, nonce):
    """Run the unchanged CLI with a test-only post-bind readiness hook.

    A marker is written only after Uvicorn owns its listener. No probe route or
    production app change is needed; parent HTTP reads then target this process.
    """
    import uvicorn
    from adjudicator.cli import main as cli_main

    class OwnedServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                ready.write_text(json.dumps({'nonce':nonce,'port':port}),encoding='utf-8')

    def owned_run(app, **options):
        OwnedServer(uvicorn.Config(app, **options)).run()

    uvicorn.run = owned_run
    sys.argv = ['adjudicator', 'serve', '--offline', '--port', str(port)]
    return cli_main()


def main():
    parent=ROOT/'var/release-checks';parent.mkdir(parents=True,exist_ok=True)
    directory=Path(tempfile.mkdtemp(prefix='check-',dir=parent))
    try:
        report=run(directory)
        code=0
    except Exception as failure:
        # Keep failure output finite; never dump HTTP bodies, prompts or env.
        report={'status':'FAIL','checks':getattr(failure,'completed_checks',[]),'failure_type':type(failure).__name__,
            'check':str(failure) if isinstance(failure,GateFailure) else 'unexpected local gate error; inspect private server log'}
        code=1
    report['checked_at']=datetime.now(UTC).isoformat()
    report['report_version']='local-release-check-v1'
    report['python_version']=sys.version.split()[0]
    try:
        report['build_revision']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,stderr=subprocess.DEVNULL,text=True).strip()
    except (OSError,subprocess.CalledProcessError):
        report['build_revision']='unavailable'
    output=directory/'report.json';output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'status':report['status'],'checks':len(report.get('checks',[])),'report':str(output)}))
    return code

if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--serve-child':
        raise SystemExit(serve_child(int(sys.argv[2]),Path(sys.argv[3]),sys.argv[4]))
    raise SystemExit(main())
