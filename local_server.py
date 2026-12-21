"""HTTP server for the AI trading terminal (stdlib only).

Run:  python local_server.py      (http://127.0.0.1:8787)
Env:  PORT, HOST, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL

The JSON API itself lives in terminal/api.py, shared with the Vercel functions
in api/*.py, so the two deployments cannot drift apart.
"""

import json
import os
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from terminal import analyst, api, dotenv  # noqa: E402

dotenv.load()  # .env is optional; real environment variables win

WEB_DIR = os.path.join(ROOT, "public")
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


class Handler(BaseHTTPRequestHandler):
    server_version = "AITradingTerminal/0.1"

    def log_message(self, fmt, *args):
        sys.stdout.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
        sys.stdout.flush()

    def _json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _error_json(self, status, message):
        self._json({"error": message}, status)

    def _static(self, rel_path):
        rel_path = rel_path.lstrip("/")
        if not rel_path:
            rel_path = "index.html"
        full = os.path.normpath(os.path.join(WEB_DIR, rel_path))
        if not full.startswith(WEB_DIR + os.sep) and full != os.path.join(WEB_DIR, "index.html"):
            return self._error_json(403, "path tidak diizinkan")
        if not os.path.isfile(full):
            return self._error_json(404, "file tidak ditemukan: %s" % rel_path)
        ext = os.path.splitext(full)[1].lower()
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            query = urllib.parse.parse_qs(parsed.query)
            status, payload = api.dispatch(parsed.path, query, client=self.client_address[0])
            return self._json(payload, status)
        return self._static(parsed.path)


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8787"))
    httpd = ThreadingHTTPServer((host, port), Handler)
    chain = analyst.llm_providers()
    print("AI Trading Terminal -> http://%s:%d" % (host, port), flush=True)
    print("LLM narration: %s" % (
        "rantai " + " -> ".join("%s (%s)" % (p["name"], p["model"]) for p in chain) if chain
        else "nonaktif (pakai mesin aturan)"), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nberhenti")


if __name__ == "__main__":
    main()
