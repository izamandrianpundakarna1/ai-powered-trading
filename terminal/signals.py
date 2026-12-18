"""Deterministic signal engine.

Rules are additive and capped per factor, so every point in the final score can
be traced back to a named reason. No randomness, no LLM: the same features
always produce the same output.
"""

from .config import DISCLAIMER

BIAS_THRESHOLD = 20


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _r(x, digits=2):
    return None if x is None else round(x, digits)


def sgn(v, digits=2):
    """Format a signed decimal without printing '-0.00' for tiny negatives."""
    if abs(v) < 0.5 * 10 ** (-digits):
        v = 0.0
    return ("%." + str(digits) + "f") % v


def score_trend(f):
    impact, parts = 0.0, []
    price, e20, e50, e200 = f["price"], f.get("ema20"), f.get("ema50"), f.get("ema200")
    if e20 and e50:
        if price > e20 > e50:
            impact += 12
            parts.append("harga > EMA20 > EMA50 (struktur naik)")
        elif price < e20 < e50:
            impact -= 12
            parts.append("harga < EMA20 < EMA50 (struktur turun)")
        else:
            parts.append("harga dan EMA20/EMA50 belum searah")
    if f.get("ema50_slope_pct") is not None:
        s = _clamp(f["ema50_slope_pct"] * 6.0, -8, 8)
        impact += s
        if abs(s) >= 1:
            parts.append("kemiringan EMA50 %s dalam 10 bar" % ("positif" if s > 0 else "negatif"))
    if e200:
        s = _clamp((price - e200) / e200 * 100.0 * 1.5, -8, 8)
        impact += s
        parts.append("harga %s EMA200 (%+.2f%%)" % ("di atas" if price >= e200 else "di bawah",
                                                    (price - e200) / e200 * 100.0))
    return _clamp(impact, -25, 25), "; ".join(parts)


def score_momentum(f):
    impact, parts = 0.0, []
    rsi = f.get("rsi")
    if rsi is not None:
        if rsi >= 70:
            impact += 4
            parts.append("RSI %.1f (overbought, momentum kuat tapi rawan koreksi)" % rsi)
        elif rsi >= 55:
            impact += 10
            parts.append("RSI %.1f (momentum naik sehat)" % rsi)
        elif rsi <= 30:
            impact -= 4
            parts.append("RSI %.1f (oversold, momentum lemah tapi rawan rebound)" % rsi)
        elif rsi <= 45:
            impact -= 10
            parts.append("RSI %.1f (momentum turun)" % rsi)
        else:
            parts.append("RSI %.1f (netral)" % rsi)
    hist, prev = f.get("macd_hist"), f.get("macd_hist_prev")
    if hist is not None:
        if hist > 0 and (prev is None or hist > prev):
            impact += 8
            parts.append("histogram MACD positif dan menguat")
        elif hist > 0:
            impact += 4
            parts.append("histogram MACD masih positif tapi menyempit")
        elif prev is not None and hist < prev:
            impact -= 8
            parts.append("histogram MACD negatif dan melebar")
        else:
            impact -= 4
            parts.append("histogram MACD negatif")
    return _clamp(impact, -20, 20), "; ".join(parts)


def score_mean_reversion(f):
    impact, parts = 0.0, []
    pctb = f.get("bb_pctb")
    if pctb is not None:
        s = -_clamp((pctb - 0.5) * 2.0 * 6.0, -6, 6)
        impact += s
        if pctb > 1:
            parts.append("harga menembus Bollinger atas (jenuh beli)")
        elif pctb < 0:
            parts.append("harga menembus Bollinger bawah (jenuh jual)")
        else:
            parts.append("posisi di Bollinger %.0f%%" % (pctb * 100))
    dist, atr_pct = f.get("vwap_dist_pct"), f.get("atr_pct")
    if dist is not None and atr_pct:
        s = -_clamp((dist / atr_pct) * 4.0, -8, 8)
        impact += s
        parts.append("harga %+.2f%% dari VWAP rolling" % dist)
    return _clamp(impact, -14, 14), "; ".join(parts)


def score_orderflow(f):
    of = f.get("orderflow")
    if not of:
        return 0.0, "data order flow tidak tersedia (forex tidak punya order book publik)"
    impact, parts = 0.0, []
    imbal = of.get("book_imbalance") or 0.0
    s = _clamp(imbal * 20.0, -8, 8)
    impact += s
    side = "bid" if imbal > 0 else "ask"
    parts.append("imbalance order book %s (liquidity %s lebih tebal)" % (sgn(imbal), side))
    delta = of.get("taker_delta") or 0.0
    s = _clamp(delta * 20.0, -12, 12)
    impact += s
    parts.append("taker delta %s (agresivitas %s)" % (sgn(delta), "beli" if delta > 0 else "jual"))
    big = of.get("large_buy", 0) - of.get("large_sell", 0)
    s = _clamp(big * 2.0, -5, 5)
    impact += s
    parts.append("trade besar: %d beli vs %d jual" % (of.get("large_buy", 0), of.get("large_sell", 0)))
    return _clamp(impact, -25, 25), "; ".join(parts)


def analyze(f):
    """f: feature dict built by service.build_features()."""
    decimals = f.get("decimals", 2)

    def fmt(v):
        return "n/a" if v is None else ("{:,." + str(decimals) + "f}").format(v)

    trend_i, trend_d = score_trend(f)
    mom_i, mom_d = score_momentum(f)
    mr_i, mr_d = score_mean_reversion(f)
    of_i, of_d = score_orderflow(f)

    score = _clamp(trend_i + mom_i + mr_i + of_i, -100, 100)
    if score >= BIAS_THRESHOLD:
        bias = "LONG"
    elif score <= -BIAS_THRESHOLD:
        bias = "SHORT"
    else:
        bias = "NEUTRAL"

    cautions = []
    atr_pct, base = f.get("atr_pct"), f.get("atr_pct_baseline")
    vol_note = None
    conf_penalty = 0
    if atr_pct is not None and base:
        ratio = atr_pct / base
        if ratio >= 1.5:
            vol_note = "volatilitas %.1fx rata-rata: pertimbangkan stop lebih lebar / size lebih kecil" % ratio
            conf_penalty = 10
            cautions.append(vol_note)
        elif ratio <= 0.6:
            conf_penalty = 5
            cautions.append("volatilitas rendah (%.1fx rata-rata): breakout bisa gagal" % ratio)
    rsi = f.get("rsi")
    if rsi is not None and rsi >= 70 and bias == "LONG":
        cautions.append("RSI overbought: hindari entry di puncak, tunggu pullback")
    if rsi is not None and rsi <= 30 and bias == "SHORT":
        cautions.append("RSI oversold: hindari entry di dasar, tunggu rebound")
    if f.get("kind") == "fx":
        cautions.append("forex: data order flow dan volume antarbank tidak tersedia di sumber gratis ini")
    if bias == "NEUTRAL":
        cautions.append("skor di bawah ambang +/-20: tidak ada bias arah yang jelas")

    if bias == "NEUTRAL":
        confidence = int(max(30, 100 - abs(score) * 2))
    else:
        confidence = int(min(92, 45 + abs(score) * 0.55) - conf_penalty)
        confidence = max(20, confidence)

    price = f["price"]
    atr = f.get("atr")
    stop = tp1 = tp2 = None
    if bias != "NEUTRAL" and atr:
        risk = 1.5 * atr
        if bias == "LONG":
            stop, tp1, tp2 = price - risk, price + 1.5 * risk, price + 2.5 * risk
        else:
            stop, tp1, tp2 = price + risk, price - 1.5 * risk, price - 2.5 * risk

    reasons = [
        {"factor": "Tren", "impact": _r(trend_i, 1), "detail": trend_d},
        {"factor": "Momentum", "impact": _r(mom_i, 1), "detail": mom_d},
        {"factor": "Mean reversion", "impact": _r(mr_i, 1), "detail": mr_d},
        {"factor": "Order flow", "impact": _r(of_i, 1), "detail": of_d},
    ]

    if bias == "LONG":
        regime = "tren naik" if trend_i > 0 else "rebound di dalam range"
    elif bias == "SHORT":
        regime = "tren turun" if trend_i < 0 else "pullback di dalam range"
    else:
        regime = "range / menunggu"

    return {
        "bias": bias,
        "score": int(round(score)),
        "confidence": confidence,
        "regime": regime,
        "price": price,
        "entry": price,
        "stop": stop,
        "tp1": tp1,
        "tp2": tp2,
        "risk_reward": {"tp1": 1.5, "tp2": 2.5},
        "levels": {"support": f.get("swing_low"), "resistance": f.get("swing_high")},
        "reasons": reasons,
        "cautions": cautions,
        "score_breakdown": {
            "trend": _r(trend_i, 1), "momentum": _r(mom_i, 1),
            "mean_reversion": _r(mr_i, 1), "orderflow": _r(of_i, 1),
        },
        "disclaimer": DISCLAIMER,
    }
