"""Optional browser QA fixture: inject one 503 *after* each successful save.

Run from the repo root with the project's Python: python tests/ui/serve_faults.py.
Only an isolated synthetic offline DB is used. Never imported by the real app.
The two lost acknowledgements exercise the browser's saved-state reconciliation
and same-action confirmation retry, rather than merely testing pure builders.
"""
from contextlib import closing
import io
from pathlib import Path
import sys

import uvicorn
from starlette.responses import JSONResponse

from adjudicator.api.app import create_app
from adjudicator.contracts.schemas import ClaimInput
from adjudicator.ingestion.intake import submit_claim
from adjudicator.ingestion.pdf import store_upload
from adjudicator.settings import Settings
from adjudicator.storage.db import connect


class LostAcknowledgement:
    def __init__(self, app):
        self.app = app
        self.pending = {'create', 'confirm'}

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] != 'POST':
            return await self.app(scope, receive, send)
        operation = ('create' if scope['path'] == '/api/cases' else
                     'confirm' if scope['path'].endswith('/confirm') else None)
        if operation not in self.pending:
            return await self.app(scope, receive, send)
        messages = []
        async def capture(message):
            messages.append(message)
        # The actual core service commits before a synthetic 503 hides its
        # response. This fixture never rolls back or replays the committed work.
        await self.app(scope, receive, capture)
        start = next(message for message in messages if message['type'] == 'http.response.start')
        if start['status'] in (200, 201):
            self.pending.remove(operation)
            await JSONResponse({'code':'DATABASE_UNAVAILABLE',
                'message':'Synthetic lost acknowledgement after commit.', 'issues':[]}, status_code=503)(scope, receive, send)
        else:
            for message in messages:
                await send(message)


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from pdf_factory import INVOICE_LINES, make_pdf
    settings = Settings(_env_file=None, app_profile='test', weather_mode='REPLAYED',
        sqlite_path=Path('var/ui-fault-preview/preview.sqlite3'), upload_root=Path('var/ui-fault-preview/uploads'))
    with closing(connect(settings.sqlite_path)) as conn:
        if not conn.execute("SELECT 1 FROM cases WHERE case_id='ui-fault-pdf-001'").fetchone():
            artifact = store_upload(conn, settings.upload_root, 'ui-fault-pdf-001',
                io.BytesIO(make_pdf([(INVOICE_LINES, False)])), settings.upload_max_bytes)
            value = ClaimInput.model_validate_json((root/'fixtures/contracts/ClaimInput__structured_ready.json').read_text()).model_dump()
            value.update(case_id='ui-fault-pdf-001', input_mode='PDF_UPLOAD', invoice=None, artifact_id=artifact.artifact_id)
            submit_claim(conn, settings.upload_root, ClaimInput.model_validate(value))
    app = create_app(settings)
    app.add_middleware(LostAcknowledgement)
    uvicorn.run(app, host='127.0.0.1', port=8766, access_log=False, log_level='warning')


if __name__ == '__main__':
    main()
