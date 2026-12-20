"""Transport-independent JSON API.

Both the local stdlib server (local_server.py) and the Vercel entrypoint
(wsgi.py, Flask) call dispatch(), so every route has exactly one implementation.
"""

import time
import traceback

from . import analyst, askguard, cache, service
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
        "llm": bool(analyst.llm_providers()),
        "llm_providers": [p["name"] for p in analyst.llm_providers()],
        "ask_limits": askguard.limits(),
    }


def ask_payload(question, symbol, tf, client):
    """/api/ask: rate limit -> cache -> provider chain -> rules.

    The cache lookup happens before the snapshot fetch, so a cached answer costs
    one dict lookup instead of an upstream candle request.
    """
    allowed, retry_after, _remaining = askguard.rate_limit(client)
    if not allowed:
        return 429, {
            "error": "Terlalu banyak pertanyaan dari alamat ini. Coba lagi dalam %d detik." % retry_after,
            "retry_after_s": retry_after,
        }
    question = (question or "").strip()
    if not question:
        return 200, {"answer": "Tulis pertanyaan dulu, misalnya: kenapa sinyalnya neutral?",
                     "engine": "rules", "intents": []}

    key = askguard.answer_key(symbol, tf, question)
    hit = cache.get(key)
    if hit is not None:
        payload = dict(hit)
        payload["cached"] = True
        return 200, payload

    snap = service.get_snapshot(symbol, tf)
    news = service.get_news(symbol)
    budget_ok, used, cap = askguard.llm_budget()
    chain = analyst.llm_providers()
    result = analyst.answer(question, snap, news, prefer_llm=budget_ok)
    if chain and budget_ok:
        askguard.note_llm_call()
    elif chain and not budget_ok:
        result["llm_skipped"] = "batas harian LLM tercapai (%d/%d); jawaban dari mesin aturan" % (used, cap)
    if result.get("engine") == "llm":
        cache.set(key, result, askguard.limits()["cache_ttl_s"])
    return 200, result


def dispatch(path, query, client=None):
    """Handle one /api/* GET. Returns (http_status, payload_dict); never raises.

    client is the caller IP (used only by /api/ask for rate limiting); when it
    is None every caller shares one bucket, which is fine for tests and local use.
    """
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
            return ask_payload(question, symbol, tf, client)
        return 404, {"error": "endpoint tidak ada: %s" % path}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except ProviderError as exc:
        return 502, {"error": "Gagal mengambil data: %s" % exc}
    except Exception as exc:  # noqa: BLE001 - last line of defence for the API
        traceback.print_exc()
        return 500, {"error": "Kesalahan internal: %s" % exc}
