"""Local-only ASGI boundary: bound bytes before multipart parsing and redact errors."""
import asyncio
from urllib.parse import urlsplit

from adjudicator.contracts.api import ApiError


def error(code, message, status, issues=None):
    from starlette.responses import JSONResponse
    return JSONResponse(ApiError(code=code, message=message, issues=issues or []).model_dump(mode='json'),
                        status_code=status)


class LocalBoundary:
    def __init__(self, app, *, upload_max_bytes):
        self.app = app
        self.upload_max_bytes = upload_max_bytes
        self.slots = asyncio.Semaphore(8)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = {}
        for key, value in scope['headers']:
            # Duplicate authority headers are ambiguous; never pick one silently.
            if key in (b'host', b'origin') and key in headers:
                return await error('HOST_REJECTED', 'Ambiguous local request authority.', 403)(scope, receive, send)
            headers[key] = value.decode('latin-1')
        try:
            authority = urlsplit('http://' + headers.get(b'host', ''))
            valid = (authority.hostname in ('127.0.0.1', 'localhost', '::1')
                     and authority.username is None and authority.password is None
                     and not authority.path and not authority.query and not authority.fragment)
            authority.port  # reject malformed ports
        except ValueError:
            valid = False
        if not valid:
            return await error('HOST_REJECTED', 'Use the configured loopback address.', 403)(scope, receive, send)
        origin = headers.get(b'origin')
        if origin is not None and origin != scope.get('scheme', 'http') + '://' + headers[b'host']:
            return await error('ORIGIN_REJECTED', 'A same-origin local request is required.', 403)(scope, receive, send)
        if self.slots.locked():
            return await error('WORKER_UNAVAILABLE', 'Local request capacity is full; retry later.', 503)(scope, receive, send)
        async with self.slots:
            started = False

            async def safe_send(message):
                nonlocal started
                if message['type'] == 'http.response.start':
                    started = True
                    message['headers'] = [*message.get('headers', []),
                        (b'cache-control', b'no-store'), (b'x-content-type-options', b'nosniff')]
                await send(message)

            # Buffer at most one bounded request. This happens outside the
            # framework so oversized/chunked uploads cannot spool unbounded files.
            upload = scope['path'].endswith('/uploads')
            limit = self.upload_max_bytes + 65536 if upload else 1024 * 1024
            body = bytearray()
            try:
                if scope['method'] in ('POST', 'PUT', 'PATCH'):
                    media = headers.get(b'content-type', '').split(';', 1)[0].strip().lower()
                    if media != ('multipart/form-data' if upload else 'application/json'):
                        return await error('UNSUPPORTED_MEDIA_TYPE', 'Unsupported request media type.', 415)(scope, receive, safe_send)
                    while True:
                        message = await receive()
                        if message['type'] == 'http.disconnect':
                            return
                        chunk = message.get('body', b'')
                        if len(body) + len(chunk) > limit:
                            return await error('UPLOAD_TOO_LARGE', 'Request exceeds the local size limit.', 413)(scope, receive, safe_send)
                        body.extend(chunk)
                        if not message.get('more_body', False):
                            break
                    delivered = False

                    async def bounded_receive():
                        nonlocal delivered
                        if not delivered:
                            delivered = True
                            return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
                        return await receive()
                else:
                    bounded_receive = receive
                await self.app(scope, bounded_receive, safe_send)
            except Exception:
                # Framework server-error middleware may re-raise after replying.
                # Do not let transport logging expose private exception/input text.
                if not started:
                    await error('INTERNAL_ERROR', 'The local request could not be completed.', 500)(scope, receive, safe_send)
