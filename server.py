"""HTTP server for the AI trading terminal (stdlib only).

Run:  python server.py            (http://127.0.0.1:8787)
Env:  PORT, HOST, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
"""

import json
import os
import sys
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from terminal import analyst, service  # noqa: E402
from terminal.config import SYMBOLS, TIMEFRAMES, GROUP_ORDER  # noqa: E402
from terminal.providers import ProviderError  # noqa: E402

WEB_DIR = os.path.join(ROOT, "web")
DEFAULT_SYMBOL = "BTC/USDT"
DEFAULT_TF = "1h"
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

    # ---------------------------------------------------------- responders
    def _json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _error_json(self, status, message, **extra):
        payload = {"error": message}
        payload.update(extra)
        self._json(payload, status)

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

    # -------------------------------------------------------------- routing
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/api/health":
                return self._json({"ok": True, "time": service.iso(time.time())})
            if path == "/api/quotes":
                return self._json(service.get_quotes())
            if path == "/api/config":
                return self._json({
                    "symbols": [{"key": s.key, "slug": s.slug, "kind": s.kind, "decimals": s.decimals,
                                 "group": s.group}
                                for s in SYMBOLS.values()],
                    "groups": list(GROUP_ORDER),
                    "timeframes": [{"key": k, "label": TIMEFRAMES[k]["label"]} for k in TIMEFRAMES],
                    "defaults": {"symbol": DEFAULT_SYMBOL, "timeframe": DEFAULT_TF},
                    "llm": bool(analyst.llm_config()),
                })
            if path == "/api/snapshot":
                symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
                tf = query.get("tf", [DEFAULT_TF])[0]
                snap = service.get_snapshot(symbol, tf)
                snap["news"] = service.get_news(symbol)
                return self._json(snap)
            if path == "/api/news":
                symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
                if symbol not in SYMBOLS:
                    return self._error_json(400, "simbol tidak dikenal: %s" % symbol)
                return self._json({"symbol": symbol, "news": service.get_news(symbol)})
            if path == "/api/ask":
                question = query.get("q", [""])[0]
                symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
                tf = query.get("tf", [DEFAULT_TF])[0]
                snap = service.get_snapshot(symbol, tf)
                result = analyst.answer(question, snap, service.get_news(symbol))
                return self._json(result)
            if path.startswith("/api/"):
                return self._error_json(404, "endpoint tidak ada: %s" % path)
            return self._static(path)
        except ValueError as exc:
            return self._error_json(400, str(exc))
        except ProviderError as exc:
            return self._error_json(502, "Gagal mengambil data: %s" % exc)
        except Exception as exc:  # noqa: BLE001 - last line of defence for the API
            traceback.print_exc()
            return self._error_json(500, "Kesalahan internal: %s" % exc)


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8787"))
    httpd = ThreadingHTTPServer((host, port), Handler)
    print("AI Trading Terminal -> http://%s:%d" % (host, port))
    print("LLM narration: %s" % ("aktif (%s)" % analyst.llm_config()["model"] if analyst.llm_config() else "nonaktif (pakai mesin aturan)"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nberhenti")


if __name__ == "__main__":
    main()
