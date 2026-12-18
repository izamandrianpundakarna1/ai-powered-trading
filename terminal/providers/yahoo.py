"""Yahoo Finance chart data for FX pairs and BTC fallback (no API key needed)."""

from . import ProviderError, http_json

BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"


def _fetch(symbol, interval, rng):
    url = BASE + symbol
    data = http_json(url, {"interval": interval, "range": rng}, timeout=20)
    chart = (data or {}).get("chart") or {}
    results = chart.get("result") or []
    if not results:
        err = chart.get("error") or {}
        raise ProviderError("yahoo %s: %s" % (symbol, err.get("description") or "data kosong"))
    res = results[0]
    ts = res.get("timestamp") or []
    quote = (res.get("indicators") or {}).get("quote") or [{}]
    q = quote[0]
    opens, highs, lows, closes, vols = (
        q.get("open") or [], q.get("high") or [], q.get("low") or [],
        q.get("close") or [], q.get("volume") or [],
    )
    candles = []
    for i, t in enumerate(ts):
        try:
            o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        except IndexError:
            continue
        if None in (o, h, l, c):
            continue
        v = vols[i] if i < len(vols) and vols[i] is not None else 0.0
        candles.append({"t": int(t), "o": float(o), "h": float(h), "l": float(l), "c": float(c), "v": float(v)})
    if not candles:
        raise ProviderError("yahoo %s: tidak ada candle valid" % symbol)
    meta = res.get("meta") or {}
    return candles, {
        "regular_market_price": meta.get("regularMarketPrice"),
        "previous_close": meta.get("previousClose") or meta.get("chartPreviousClose"),
        "currency": meta.get("currency"),
        "exchange_timezone": meta.get("exchangeTimezoneName"),
    }


def resample(candles, hours):
    """Aggregate 1h candles into N-hour buckets."""
    buckets = {}
    step = hours * 3600
    for c in candles:
        key = (c["t"] // step) * step
        b = buckets.get(key)
        if not b:
            buckets[key] = dict(c, t=key)
        else:
            b["h"] = max(b["h"], c["h"])
            b["l"] = min(b["l"], c["l"])
            b["c"] = c["c"]
            b["v"] = b["v"] + c["v"]
    return [buckets[k] for k in sorted(buckets)]


def candles(symbol, interval, rng, resample_hours=None, limit=300):
    rows, meta = _fetch(symbol, interval, rng)
    if resample_hours:
        rows = resample(rows, resample_hours)
    return rows[-limit:], meta
