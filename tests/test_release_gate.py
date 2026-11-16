"""Real-server release smoke isolation and failure cleanup, without paid/source I/O."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'scripts/check_local_release.py'


def test_release_gate_owns_fresh_state_and_ignores_inherited_live_configuration(tmp_path):
    import os
    database=tmp_path/'operator.sqlite3';database.write_bytes(b'synthetic operator sentinel: never open or rewrite')
    uploads=tmp_path/'operator-uploads';uploads.mkdir();(uploads/'sentinel').write_text('keep')
    env=dict(os.environ,SQLITE_PATH=str(database),UPLOAD_ROOT=str(uploads),APP_PROFILE='live',
             COURSE_LLM_API_KEY='synthetic-not-a-real-key',COURSE_LLM_BASE_URL='https://must-not-contact.invalid',
             HTTP_PROXY='http://127.0.0.1:1',HTTPS_PROXY='http://127.0.0.1:1',ALL_PROXY='http://127.0.0.1:1',NO_PROXY='',
             http_proxy='http://127.0.0.1:1',https_proxy='http://127.0.0.1:1',all_proxy='http://127.0.0.1:1',no_proxy='')
    completed=subprocess.run([sys.executable,str(SCRIPT)],cwd=tmp_path,env=env,capture_output=True,text=True,timeout=90)
    assert completed.returncode==0,completed.stdout
    summary=json.loads(completed.stdout)
    report_path=Path(summary['report']);assert report_path.is_relative_to(ROOT/'var/release-checks')
    report=json.loads(report_path.read_text(encoding='utf-8'))
    assert report['status']=='PASS' and len(report['checks'])==9
    sample=json.loads((report_path.parent/'sample_trace.json').read_text(encoding='utf-8'))
    assert sample['format']=='adjudicator-shared-trace-v1'
    assert report['offline'] is True and report['model']=='fake-model' and report['weather']=='REPLAYED'
    assert database.read_bytes()==b'synthetic operator sentinel: never open or rewrite'
    assert (uploads/'sentinel').read_text()=='keep' and len(list(uploads.iterdir()))==1
    assert 'synthetic-not-a-real-key' not in completed.stdout
    assert 'synthetic-not-a-real-key' not in report_path.read_text(encoding='utf-8')


def test_release_gate_stops_its_server_after_failed_assertion(tmp_path,monkeypatch):
    spec=importlib.util.spec_from_file_location('release_gate_fixture',SCRIPT)
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    servers=[]
    class Server(gate.LocalServer):
        def __init__(self,directory):super().__init__(directory);servers.append(self)
        def request(self,method,path,*args,**kwargs):
            if path=='/':raise gate.GateFailure('synthetic forced UI check failure')
            return super().request(method,path,*args,**kwargs)
    monkeypatch.setattr(gate,'LocalServer',Server)
    with pytest.raises(gate.GateFailure,match='synthetic forced UI check failure'):
        gate.run(tmp_path)
    assert len(servers)==1 and servers[0].process.poll() is not None
    assert servers[0].log.closed


def gate_module():
    spec=importlib.util.spec_from_file_location('release_gate_stress',SCRIPT)
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    return gate


def test_port_collision_cannot_borrow_another_offline_server(tmp_path):
    gate=gate_module()
    original_dir=tmp_path/'original';original_dir.mkdir()
    collision_dir=tmp_path/'collision';collision_dir.mkdir()
    original=gate.LocalServer(original_dir);colliding=gate.LocalServer(collision_dir)
    try:
        original.start()
        colliding.port=original.port;colliding.base=original.base
        with pytest.raises(gate.GateFailure,match='exited during startup'):
            colliding.start()
        assert original.process.poll() is None
        assert original.request('GET','/api/cases')==[]
    finally:
        colliding.stop();original.stop()


def test_release_gate_rejects_redirect_before_another_destination_is_contacted(tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    gate=gate_module();seen=[]
    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302);self.send_header('Location','http://must-not-contact.invalid/private');self.end_headers()
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Redirect)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    local=gate.LocalServer(tmp_path);local.base=f'http://127.0.0.1:{server.server_port}'
    try:
        with pytest.raises(gate.GateFailure,match='refuses HTTP redirects'):
            local.request('GET','/redirect')
        assert seen==['/redirect']
    finally:
        server.shutdown();server.server_close();worker.join(timeout=5)
