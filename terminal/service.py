"""Assembles snapshots: fetch -> indicators -> order flow -> signal -> payload."""

import datetime as dt
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from . import cache, indicators, orderflow, signals
from .config import CANDLE_WINDOW, SYMBOLS, TIMEFRAMES, DISCLAIMER
from .providers import ProviderError, binance, coinmarketcap, frankfurter, news, yahoo

CANDLE_TTL = 12
SNAPSHOT_TTL = 8
FLOW_TTL = 8
NEWS_TTL = 300
TICKER_TTL = 15
QUOTE_TTL = 60
CMC_TTL = 300


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(symbol_key, tf_key):
    sym = SYMBOLS.get(symbol_key)
    if not sym:
        raise ValueError("simbol tidak dikenal: %s (pilihan: %s)" % (symbol_key, ", ".join(SYMBOLS)))
    if tf_key not in TIMEFRAMES:
        raise ValueError("timeframe tidak dikenal: %s (pilihan: %s)" % (tf_key, ", ".join(TIMEFRAMES)))
    return sym, tf_key


# ---------------------------------------------------------------- data access

def _fetch_candles(sym, tf_key):
    tfc = TIMEFRAMES[tf_key]
    if sym.provider == "binance":
        try:
            rows = binance.klines(sym.binance_symbol, tfc["binance_interval"], tfc["binance_limit"])
            return rows, "binance spot"
        except ProviderError as exc:
            rows, meta = yahoo.candles(
                sym.yahoo_symbol, tfc["yahoo_interval"], tfc["yahoo_range"],
                tfc["resample_hours"], tfc["binance_limit"],
            )
            return rows, "yahoo finance (fallback: %s)" % exc
    rows, meta = yahoo.candles(
        sym.yahoo_symbol, tfc["yahoo_interval"], tfc["yahoo_range"],
        tfc["resample_hours"], tfc["binance_limit"],
    )
    return rows, "yahoo finance"


def get_candles(symbol_key, tf_key):
    sym, _ = resolve(symbol_key, tf_key)
    rows = cache.get_or_set(
        "candles:%s:%s" % (symbol_key, tf_key), CANDLE_TTL, lambda: _fetch_candles(sym, tf_key)
    )
    rows, source = rows
    return rows, source


def _fetch_flow(sym):
    depth = binance.depth(sym.binance_symbol, 100)
    trades = binance.agg_trades(sym.binance_symbol, 1000)
    return orderflow.summarize(depth, trades)


def get_orderflow(sym):
    if sym.kind != "crypto":
        return None
    try:
        return cache.get_or_set("flow:%s" % sym.key, FLOW_TTL, lambda: _fetch_flow(sym))
    except ProviderError:
        return None


def get_cmc(symbol_key):
    """CoinMarketCap enrichment (market cap, dominance, rank); None when unavailable."""
    if coinmarketcap.slug_for(symbol_key) is None:
        return None

    def load():
        try:
            return coinmarketcap.stats(symbol_key)
        except ProviderError as exc:
            return {"error": str(exc)}

    data = cache.get_or_set("cmc:%s" % symbol_key, CMC_TTL, load)
    return None if not data or data.get("error") else data


def get_news(symbol_key):
    sym = SYMBOLS[symbol_key]

    def _load():
        return news.headlines(sym.news_query, include_cointelegraph=(sym.kind == "crypto"))

    try:
        return cache.get_or_set("news:%s" % symbol_key, NEWS_TTL, _load) or []
    except ProviderError:
        return []


def search_news(query):
    try:
        return cache.get_or_set("search:%s" % query.lower(), 120, lambda: news.search(query)) or []
    except ProviderError:
        return []


# ------------------------------------------------------------------- features

def build_features(sym, tf_key, candles, flow):
    closes = [c["c"] for c in candles]
    highs = [c["h"] for c in candles]
    lows = [c["l"] for c in candles]

    ema20 = indicators.ema(closes, 20)
    ema50 = indicators.ema(closes, 50)
    ema200 = indicators.ema(closes, 200)
    rsi14 = indicators.rsi(closes, 14)
    macd_line, macd_sig, macd_hist = indicators.macd(closes)
    bb = indicators.bollinger(closes, 20, 2.0)
    atr14 = indicators.atr(candles, 14)
    vwap = indicators.rolling_vwap(candles, 24)
    swing_high, swing_low = indicators.swing_levels(candles, 20)

    last = len(closes) - 1
    atr_pcts = []
    for i in range(len(closes)):
        if atr14[i] is not None and closes[i]:
            atr_pcts.append(atr14[i] / closes[i] * 100.0)
    baseline = statistics.median(atr_pcts[-100:]) if len(atr_pcts) >= 20 else None

    def at(arr, idx=last):
        return arr[idx] if idx >= 0 and idx < len(arr) else None

    price = closes[last]
    e20, e50 = at(ema20), at(ema50)
    vwap_last = at(vwap)
    features = {
        "kind": sym.kind,
        "decimals": sym.decimals,
        "price": price,
        "ema20": e20,
        "ema50": e50,
        "ema200": at(ema200),
        "ema20_slope_pct": indicators.pct_change(e20, ema20[last - 10]) if last >= 10 and ema20[last - 10] else None,
        "ema50_slope_pct": indicators.pct_change(e50, ema50[last - 10]) if last >= 10 and ema50[last - 10] else None,
        "rsi": at(rsi14),
        "macd_line": at(macd_line),
        "macd_signal": at(macd_sig),
        "macd_hist": at(macd_hist),
        "macd_hist_prev": at(macd_hist, last - 1),
        "bb_pctb": at(bb["pctb"]),
        "bb_width": at(bb["width"]),
        "vwap": vwap_last,
        "vwap_mode": indicators.vwap_mode(candles),
        "vwap_dist_pct": indicators.pct_change(price, vwap_last) if vwap_last else None,
        "atr": at(atr14),
        "atr_pct": (at(atr14) / price * 100.0) if at(atr14) and price else None,
        "atr_pct_baseline": baseline,
        "swing_high": swing_high,
        "swing_low": swing_low,
        "orderflow": flow,
    }
    series = {
        "ema20": ema20, "ema50": ema50, "ema200": ema200,
        "bb_upper": bb["upper"], "bb_lower": bb["lower"], "bb_mid": bb["mid"],
        "vwap": vwap, "rsi": rsi14, "macd_hist": macd_hist,
        "atr": atr14,
    }
    return features, series


def _round_series(arr):
    return [None if v is None else round(v, 8) for v in arr]


# ------------------------------------------------------------------- snapshot

def _fallback_fx_quote(sym):
    """Degraded payload when intraday FX candles cannot be fetched."""
    try:
        quotes = frankfurter.usd_quotes()
    except ProviderError as exc:
        raise ProviderError("yahoo gagal dan frankfurter gagal: %s" % exc) from exc
    price = quotes.get(sym.key)
    if price is None:
        raise ProviderError("tidak ada fallback untuk %s" % sym.key)
    return {
        "symbol": sym.key, "slug": sym.slug, "kind": sym.kind, "timeframe": None,
        "source": "frankfurter (ECB, harian)",
        "notice": "Data intraday gagal diambil. Ini hanya kurs referensi harian ECB; sinyal tidak dihitung.",
        "updated_at": iso(time.time()),
        "last_candle_at": None,
        "price": round(price, sym.decimals),
        "change_24h_pct": None, "volume": None,
        "candles": [], "series": {},
        "indicators": {}, "structure": {}, "orderflow": None, "signal": None,
        "cmc": None,
        "disclaimer": DISCLAIMER,
    }


def _compute_snapshot(symbol_key, tf_key):
    sym, _ = resolve(symbol_key, tf_key)
    try:
        rows, source = get_candles(symbol_key, tf_key)
    except ProviderError as exc:
        if sym.kind == "fx":
            return _fallback_fx_quote(sym)
        raise
    candles = rows[-CANDLE_WINDOW:]
    flow = get_orderflow(sym)

    price = candles[-1]["c"]
    features, series = build_features(sym, tf_key, candles, flow)

    # 24h change: Binance ticker for crypto, else close vs the bar 24h earlier
    change_24h = None
    if sym.kind == "crypto":
        try:
            t24 = cache.get_or_set(
                "ticker:%s" % sym.key, TICKER_TTL, lambda: binance.ticker24(sym.binance_symbol)
            )
            change_24h = t24["change_pct"]
        except ProviderError:
            change_24h = None
    if change_24h is None:
        target_t = candles[-1]["t"] - 86400
        ref = None
        for c in reversed(candles[:-1]):
            if c["t"] <= target_t:
                ref = c["c"]
                break
        if ref is None and len(candles) > 1:
            ref = candles[0]["c"]
        if ref:
            change_24h = (price - ref) / ref * 100.0

    signal = None
    if len(candles) >= 60:
        signal = signals.analyze(features)
    else:
        signal = None

    last = len(candles) - 1
    indicators_out = {
        "ema20": features["ema20"], "ema50": features["ema50"], "ema200": features["ema200"],
        "rsi": features["rsi"], "macd_line": features["macd_line"],
        "macd_signal": features["macd_signal"], "macd_hist": features["macd_hist"],
        "bb_pctb": features["bb_pctb"], "bb_width": features["bb_width"],
        "vwap": features["vwap"], "vwap_dist_pct": features["vwap_dist_pct"],
        "vwap_mode": features["vwap_mode"],
        "atr": features["atr"], "atr_pct": features["atr_pct"],
        "atr_pct_baseline": features["atr_pct_baseline"],
    }
    for k, v in list(indicators_out.items()):
        if isinstance(v, float):
            indicators_out[k] = round(v, 6)

    payload_candles = [
        {"t": c["t"], "o": round(c["o"], 8), "h": round(c["h"], 8),
         "l": round(c["l"], 8), "c": round(c["c"], 8), "v": round(c["v"], 4)}
        for c in candles
    ]
    trimmed_series = {k: _round_series(v[-CANDLE_WINDOW:]) for k, v in series.items()}

    return {
        "symbol": sym.key,
        "slug": sym.slug,
        "kind": sym.kind,
        "timeframe": tf_key,
        "source": source,
        "notice": None,
        "updated_at": iso(time.time()),
        "last_candle_at": iso(candles[-1]["t"]),
        "price": round(price, 8),
        "decimals": sym.decimals,
        "pip_size": sym.pip_size,
        "change_24h_pct": round(change_24h, 3) if change_24h is not None else None,
        "volume": round(candles[-1]["v"], 4),
        "candles": payload_candles,
        "series": trimmed_series,
        "indicators": indicators_out,
        "structure": {
            "swing_high": round(features["swing_high"], 8) if features["swing_high"] else None,
            "swing_low": round(features["swing_low"], 8) if features["swing_low"] else None,
            "bars": len(candles),
        },
        "orderflow": flow,
        "cmc": get_cmc(sym.key),
        "signal": signal,
        "disclaimer": DISCLAIMER,
        "generated_at": iso(time.time()),
    }


def get_snapshot(symbol_key, tf_key):
    resolve(symbol_key, tf_key)
    key = "snapshot:%s:%s" % (symbol_key, tf_key)

    def produce():
        try:
            return _compute_snapshot(symbol_key, tf_key)
        except ProviderError as exc:
            # cache the failure briefly so the UI's retry does not hammer upstream
            return {"error": str(exc), "symbol": symbol_key, "timeframe": tf_key,
                    "generated_at": iso(time.time())}

    snap = cache.get_or_set(key, SNAPSHOT_TTL, produce)
    if snap.get("error"):
        raise ProviderError(snap["error"])
    return snap


# --------------------------------------------------------------------- quotes

def _quote_one(sym):
    """Last price and 24h change for the watchlist. Cheap on purpose."""
    if sym.kind == "crypto":
        try:
            t = binance.ticker24(sym.binance_symbol)
            return {"key": sym.key, "price": t["last"], "change_24h_pct": t["change_pct"],
                    "source": "binance spot"}
        except ProviderError:
            cmc = get_cmc(sym.key)
            if cmc and cmc.get("price") is not None:
                return {"key": sym.key, "price": cmc["price"], "change_24h_pct": cmc["change_24h_pct"],
                        "source": "coinmarketcap"}
            raise
    rows, _ = yahoo.candles(sym.yahoo_symbol, "1h", "5d", None, 200)
    last = rows[-1]
    price = last["c"]
    target = last["t"] - 86400
    ref = None
    for c in reversed(rows[:-1]):
        if c["t"] <= target:
            ref = c["c"]
            break
    change = (price - ref) / ref * 100.0 if ref else None
    return {"key": sym.key, "price": price, "change_24h_pct": change, "source": "yahoo finance"}


def _cached_quote(sym):
    def produce():
        try:
            return _quote_one(sym)
        except ProviderError as exc:
            return {"key": sym.key, "price": None, "change_24h_pct": None, "error": str(exc)}

    return cache.get_or_set("quote:%s" % sym.key, QUOTE_TTL, produce)


def get_quotes():
    """Quote every pair in the watchlist; one slow provider must not block the rest."""
    syms = list(SYMBOLS.values())
    with ThreadPoolExecutor(max_workers=10) as pool:
        quotes = list(pool.map(_cached_quote, syms))
    return {"quotes": quotes, "generated_at": iso(time.time())}
