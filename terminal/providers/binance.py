"""Binance spot market data via the public data mirror (no API key needed)."""

from . import ProviderError, http_json

BASE = "https://data-api.binance.vision"


def _get(path, params):
    return http_json(BASE + path, params)


def klines(symbol, interval, limit=300):
    rows = _get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    if not isinstance(rows, list) or not rows:
        raise ProviderError("klines kosong untuk %s" % symbol)
    out = []
    for r in rows:
        out.append({
            "t": int(r[0]) // 1000,
            "o": float(r[1]),
            "h": float(r[2]),
            "l": float(r[3]),
            "c": float(r[4]),
            "v": float(r[5]),
            "n": int(r[8]),
        })
    return out


def depth(symbol, limit=100):
    data = _get("/api/v3/depth", {"symbol": symbol, "limit": limit})
    if "bids" not in data or "asks" not in data:
        raise ProviderError("depth tidak lengkap untuk %s" % symbol)
    return {
        "bids": [[float(p), float(q)] for p, q in data["bids"]],
        "asks": [[float(p), float(q)] for p, q in data["asks"]],
    }


def agg_trades(symbol, limit=1000):
    rows = _get("/api/v3/aggTrades", {"symbol": symbol, "limit": limit})
    if not isinstance(rows, list):
        raise ProviderError("aggTrades tidak valid untuk %s" % symbol)
    return [
        {"p": float(r["p"]), "q": float(r["q"]), "t": int(r["T"]) // 1000, "buyer_maker": bool(r["m"])}
        for r in rows
    ]


def ticker24(symbol):
    d = _get("/api/v3/ticker/24hr", {"symbol": symbol})
    return {
        "last": float(d["lastPrice"]),
        "change_pct": float(d["priceChangePercent"]),
        "high": float(d["highPrice"]),
        "low": float(d["lowPrice"]),
        "quote_volume": float(d["quoteVolume"]),
    }
