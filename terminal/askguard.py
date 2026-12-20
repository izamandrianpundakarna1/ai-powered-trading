"""Per-instance guards for /api/ask on a public deployment.

Three cheap protections, all in process memory (serverless instances do not
share state, so treat these as best effort):

  * rate limit per client IP        - ASK_RATE_LIMIT, default 20 per minute
  * daily cap on LLM calls          - ASK_LLM_DAILY_CAP, default 80 per UTC day;
                                      past the cap /api/ask answers with the rules
                                      engine instead of burning the free tier
  * answer cache key                - ASK_CACHE_TTL, default 300 seconds; only
                                      LLM answers are cached (rules answers are
                                      free to recompute and stay price-fresh)
"""

import hashlib
import os
import threading
import time

DEFAULT_RATE_LIMIT = 20
DEFAULT_LLM_DAILY_CAP = 80
DEFAULT_CACHE_TTL = 300

_lock = threading.Lock()
_hits = {}          # client -> [window_start, count]
_llm_calls = {"day": "", "count": 0}


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def limits():
    return {
        "rate_limit_per_min": _int_env("ASK_RATE_LIMIT", DEFAULT_RATE_LIMIT),
        "llm_daily_cap": _int_env("ASK_LLM_DAILY_CAP", DEFAULT_LLM_DAILY_CAP),
        "cache_ttl_s": _int_env("ASK_CACHE_TTL", DEFAULT_CACHE_TTL),
    }


def rate_limit(client, now=None, limit=None, window=60):
    """Fixed-window counter per client. Returns (allowed, retry_after_s, remaining)."""
    if limit is None:
        limit = _int_env("ASK_RATE_LIMIT", DEFAULT_RATE_LIMIT)
    if limit <= 0:
        return True, 0, -1
    now = time.time() if now is None else now
    key = (client or "anon").strip() or "anon"
    with _lock:
        if len(_hits) > 2000:
            cutoff = now - window
            for stale in [k for k, v in _hits.items() if v[0] < cutoff]:
                del _hits[stale]
        record = _hits.get(key)
        if record is None or now - record[0] >= window:
            _hits[key] = [now, 1]
            return True, 0, limit - 1
        if record[1] >= limit:
            return False, max(1, int(round(window - (now - record[0])))), 0
        record[1] += 1
        return True, 0, limit - record[1]


def llm_budget(now=None):
    """Daily LLM call cap. Returns (allowed, used, cap); cap <= 0 means unlimited."""
    cap = _int_env("ASK_LLM_DAILY_CAP", DEFAULT_LLM_DAILY_CAP)
    if cap <= 0:
        return True, 0, 0
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    with _lock:
        if _llm_calls["day"] != day:
            _llm_calls["day"] = day
            _llm_calls["count"] = 0
        return _llm_calls["count"] < cap, _llm_calls["count"], cap


def note_llm_call(now=None):
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    with _lock:
        if _llm_calls["day"] != day:
            _llm_calls["day"] = day
            _llm_calls["count"] = 0
        _llm_calls["count"] += 1
        return _llm_calls["count"]


def answer_key(symbol, tf, question):
    """Cache key: same pair, timeframe and question (normalised) => same answer.

    Deliberately free of the snapshot timestamp: a cache hit must not pay for an
    upstream candle fetch. Freshness is bounded by ASK_CACHE_TTL instead.
    """
    normal = " ".join((question or "").lower().split())
    raw = "|".join([str(symbol), str(tf), normal])
    return "ask:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()


def reset():
    """Drop all state (tests)."""
    with _lock:
        _hits.clear()
        _llm_calls["day"] = ""
        _llm_calls["count"] = 0
