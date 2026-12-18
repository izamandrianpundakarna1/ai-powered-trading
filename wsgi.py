"""WSGI entrypoint for Vercel (single function for API + static files).

Vercel's Python runtime loads the `app` callable from this file (configured via
pyproject.toml [tool.vercel] entrypoint = "wsgi:app"). Local development still
uses local_server.py.
"""

import json
import os
import urllib.parse

from terminal import api

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, "public")

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
}
STATUS_TEXT = {
    200: "OK", 400: "Bad Request", 403: "Forbidden",
    404: "Not Found", 500: "Internal Server Error", 502: "Bad Gateway",
}


def _serve_static(path):
    rel = path.lstrip("/") or "index.html"
    full = os.path.normpath(os.path.join(PUBLIC, rel))
    if not full.startswith(PUBLIC + os.sep) or not os.path.isfile(full):
        return None
    ext = os.path.splitext(full)[1].lower()
    with open(full, "rb") as fh:
        body = fh.read()
    return body, CONTENT_TYPES.get(ext, "application/octet-stream")


def app(environ, start_response):
    path = environ.get("PATH_INFO", "/") or "/"
    if path.startswith("/api/"):
        query = urllib.parse.parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        status, payload = api.dispatch(path, query)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(body))),
            ("Cache-Control", "no-store"),
        ]
    else:
        served = _serve_static(path)
        if served is None:
            status = 404
            body = json.dumps({"error": "tidak ditemukan: %s" % path}).encode("utf-8")
            headers = [("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body)))]
        else:
            status = 200
            body, ctype = served
            headers = [("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", "no-cache")]
    start_response("%d %s" % (status, STATUS_TEXT.get(status, "OK")), headers)
    return [body]
