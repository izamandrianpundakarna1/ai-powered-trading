"""Vercel entrypoint: Flask app over the same JSON API as local_server.py.

Vercel detects the Python runtime from `flask` in requirements.txt and loads the
`app` object from wsgi.py (one of the entrypoint filenames it checks).
Local development keeps using local_server.py, which needs only the stdlib.
"""

import json

from flask import Flask, Response, request

from terminal import api, dotenv

dotenv.load()  # no-op on Vercel (no .env in the bundle); env vars come from the dashboard

app = Flask(__name__)


def _client_ip():
    """Caller IP for /api/ask rate limiting; Vercel sets x-forwarded-for."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.headers.get("x-real-ip") or request.remote_addr or "anon"


@app.get("/api/<path:rest>")
def api_get(rest):
    status, payload = api.dispatch(request.path, request.args.to_dict(flat=False), client=_client_ip())
    return Response(
        json.dumps(payload, ensure_ascii=False),
        status=status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )
