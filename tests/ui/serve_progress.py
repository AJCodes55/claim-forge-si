"""Optional offline browser QA: delayed fake replies and lost start/cancel acks.

Never imported by the application. No key, model endpoint or dataset labels are
used. A quoted real prepared source exercises location binding, while semantic
support deliberately stays UNKNOWN; this is not model-quality evidence.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import time

from starlette.responses import JSONResponse
import uvicorn

from adjudicator.api.app import create_app
from adjudicator.contracts.schemas import ClaimInput
from adjudicator.ingestion.intake import submit_claim
from adjudicator.llm.client import ModelReply
from adjudicator.settings import Settings
from adjudicator.storage.db import connect


class LostMutationAcknowledgement:
    def __init__(self, app):
        self.app = app
        self.pending = {'investigations', 'cancel'}

    async def __call__(self, scope, receive, send):
        operation = scope.get('path', '').rsplit('/', 1)[-1]
        if scope['type'] != 'http' or scope['method'] != 'POST' or operation not in self.pending:
            return await self.app(scope, receive, send)
        messages = []
        async def capture(message): messages.append(message)
        await self.app(scope, receive, capture)
        start = next(message for message in messages if message['type'] == 'http.response.start')
        if start['status'] in (200, 202):
            self.pending.remove(operation)
            return await JSONResponse({'code':'DATABASE_UNAVAILABLE', 'message':'Synthetic acknowledgement loss.',
                                       'issues':[]}, status_code=503)(scope, receive, send)
        for message in messages: await send(message)


class SourceFixtureClient:
    model_id = 'fake-model'

    def __init__(self, delay): self.delay = delay

    def complete(self, system, user, *, max_output_tokens, deadline_s):
        if self.delay: time.sleep(min(self.delay, max(0, deadline_s - .1)))
        try:
            view = json.loads(user.split('<evidence>\n', 1)[1].rsplit('\n</evidence>', 1)[0])
        except (ValueError, IndexError): view = {}
        if 'evidence_id_catalog' in view:
            entry = next((e for e in view['evidence'] if e['kind'] == 'POLICY_EXCERPT'), None)
            findings = []
            if entry:
                findings = [{'category':'COVERAGE',
                    'summary':'SYNTHETIC UI probe: inspect this source passage; remaining claim conditions need human review.',
                    'evidence_ids':[entry['evidence_id']], 'citations':[{'evidence_id':entry['evidence_id'],
                        'excerpt':' '.join(entry['payload']['text'].split())[:220]}]}]
            reply = {'proposed_outcome':'NEEDS_INFORMATION', 'findings':findings, 'unresolved_issues':[
                'Synthetic fixture verifies wiring only; no claim coverage is established.']}
        else:
            reply = {'support_status':'UNKNOWN', 'rationale':'Synthetic fixture does not establish semantic support.',
                     'missing_conditions':['Claim conditions require actual human review.']}
        return ModelReply(ok=True, model_id=self.model_id, content=json.dumps(reply), usage={'total_tokens':25})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--delay', type=float, default=12)
    parser.add_argument('--lost-acks', action='store_true')
    parser.add_argument('--directory', type=Path, default=Path('var/progress-stress-preview'))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 0 <= args.delay <= 20: parser.error('invalid test port or delay')
    settings = Settings(_env_file=None, app_profile='test', weather_mode='REPLAYED',
        sqlite_path=args.directory/'preview.sqlite3', upload_root=args.directory/'uploads')
    source = Path(__file__).resolve().parents[1]/'fixtures/contracts/ClaimInput__structured_ready.json'
    with closing(connect(settings.sqlite_path)) as conn:
        for name in ['progress-slow-001', 'progress-queued-001', 'progress-source-001']:
            if conn.execute('SELECT 1 FROM cases WHERE case_id=?', (name,)).fetchone(): continue
            value = json.loads(source.read_text(encoding='utf-8')); value['case_id'] = name
            submit_claim(conn, settings.upload_root, ClaimInput.model_validate(value))
    app = create_app(settings, client_factory=lambda:SourceFixtureClient(args.delay))
    if args.lost_acks: app.add_middleware(LostMutationAcknowledgement)
    uvicorn.run(app, host='127.0.0.1', port=args.port, access_log=False, log_level='warning')


if __name__ == '__main__': main()
