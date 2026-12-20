"""Vercel entrypoint: Flask app over the same JSON API as local_server.py.

Vercel detects the Python runtime from `flask` in requirements.txt and loads the
`app` object from wsgi.py (one of the entrypoint filenames it checks).
Local development keeps using local_server.py, which needs only the stdlib.
"""

import json

from flask import Flask, Response, request

from terminal import api

app = Flask(__name__)


@app.get("/api/<path:rest>")
def api_get(rest):
    status, payload = api.dispatch(request.path, request.args.to_dict(flat=False))
    return Response(
        json.dumps(payload, ensure_ascii=False),
        status=status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )
