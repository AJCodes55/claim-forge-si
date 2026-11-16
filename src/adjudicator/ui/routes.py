"""Serve only named packaged assets, never a runtime/repository directory."""
from importlib.resources import files

from fastapi.responses import Response


def install_ui(app):
    assets = {
        '/': ('index.html', 'text/html'),
        '/ui/styles.css': ('styles.css', 'text/css'),
        '/ui/intake.mjs': ('intake.mjs', 'text/javascript'),
        '/ui/app.mjs': ('app.mjs', 'text/javascript'),
        '/ui/progress-state.mjs': ('progress-state.mjs', 'text/javascript'),
        '/ui/review-state.mjs': ('review-state.mjs', 'text/javascript'),
        '/ui/review-view.mjs': ('review-view.mjs', 'text/javascript'),
        '/ui/progress-view.mjs': ('progress-view.mjs', 'text/javascript'),
    }
    headers = {
        'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
        'Referrer-Policy': 'no-referrer',
        'X-Frame-Options': 'DENY',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    }
    # A factory closes over the literal resource name. No route parameter can
    # become a filesystem path; only these literal files enter the response.
    def endpoint(name, media_type):
        def resource():
            return Response(files('adjudicator.ui').joinpath(name).read_bytes(),
                            media_type=media_type, headers=headers)
        return resource
    for route, (name, media_type) in assets.items():
        app.add_api_route(route, endpoint(name, media_type), methods=['GET'],
                          include_in_schema=False, name='ui-' + name)
