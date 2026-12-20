"""Transport-independent JSON API.

Both the local stdlib server (local_server.py) and the Vercel entrypoint
(wsgi.py, Flask) call dispatch(), so every route has exactly one implementation.
"""

import time
import traceback

from . import analyst, service
from .config import GROUP_ORDER, SYMBOLS, TIMEFRAMES
from .providers import ProviderError

DEFAULT_SYMBOL = "BTC/USDT"
DEFAULT_TF = "1h"


def config_payload():
    return {
        "symbols": [{"key": s.key, "slug": s.slug, "kind": s.kind, "decimals": s.decimals,
                     "group": s.group} for s in SYMBOLS.values()],
        "groups": list(GROUP_ORDER),
        "timeframes": [{"key": k, "label": TIMEFRAMES[k]["label"]} for k in TIMEFRAMES],
        "defaults": {"symbol": DEFAULT_SYMBOL, "timeframe": DEFAULT_TF},
        "llm": bool(analyst.llm_config()),
    }


def dispatch(path, query):
    """Handle one /api/* GET. Returns (http_status, payload_dict); never raises."""
    try:
        if path == "/api/health":
            return 200, {"ok": True, "time": service.iso(time.time())}
        if path == "/api/quotes":
            return 200, service.get_quotes()
        if path == "/api/config":
            return 200, config_payload()
        if path == "/api/snapshot":
            symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
            tf = query.get("tf", [DEFAULT_TF])[0]
            snap = service.get_snapshot(symbol, tf)
            snap["news"] = service.get_news(symbol)
            return 200, snap
        if path == "/api/news":
            symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
            if symbol not in SYMBOLS:
                return 400, {"error": "simbol tidak dikenal: %s" % symbol}
            return 200, {"symbol": symbol, "news": service.get_news(symbol)}
        if path == "/api/ask":
            question = query.get("q", [""])[0]
            symbol = query.get("symbol", [DEFAULT_SYMBOL])[0]
            tf = query.get("tf", [DEFAULT_TF])[0]
            snap = service.get_snapshot(symbol, tf)
            result = analyst.answer(question, snap, service.get_news(symbol))
            return 200, result
        return 404, {"error": "endpoint tidak ada: %s" % path}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except ProviderError as exc:
        return 502, {"error": "Gagal mengambil data: %s" % exc}
    except Exception as exc:  # noqa: BLE001 - last line of defence for the API
        traceback.print_exc()
        return 500, {"error": "Kesalahan internal: %s" % exc}
