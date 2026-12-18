"""Technical indicators, pure functions over plain lists of numbers.

Every series function returns a list the same length as its input, with None
for the warm-up period, so index i always lines up with candle i.
"""


def sma(values, period):
    out = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= period:
            total -= values[i - period]
        if i >= period - 1:
            out[i] = total / period
    return out


def ema(values, period):
    out = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes, period=14):
    out = [None] * len(closes)
    if len(closes) <= period:
        return out
    gain = loss = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gain += max(d, 0.0)
        loss += max(-d, 0.0)
    avg_gain, avg_loss = gain / period, loss / period

    def _rsi(g, l):
        if l == 0:
            return 100.0
        return 100.0 - 100.0 / (1.0 + g / l)

    out[period] = _rsi(avg_gain, avg_loss)
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(d, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-d, 0.0)) / period
        out[i] = _rsi(avg_gain, avg_loss)
    return out


def macd(closes, fast=12, slow=26, signal=9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [None] * len(closes)
    for i in range(len(closes)):
        if ef[i] is not None and es[i] is not None:
            line[i] = ef[i] - es[i]
    # EMA of the MACD line, computed once the line has a value
    sig = [None] * len(closes)
    start = next((i for i, v in enumerate(line) if v is not None), None)
    if start is not None and len(closes) - start >= signal:
        dense = line[start:]
        s = ema(dense, signal)
        for j, v in enumerate(s):
            if v is not None:
                sig[start + j] = v
    hist = [None] * len(closes)
    for i in range(len(closes)):
        if line[i] is not None and sig[i] is not None:
            hist[i] = line[i] - sig[i]
    return line, sig, hist


def bollinger(closes, period=20, mult=2.0):
    mid = sma(closes, period)
    upper, lower, pctb, width = ([None] * len(closes) for _ in range(4))
    for i in range(period - 1, len(closes)):
        window = closes[i - period + 1:i + 1]
        m = mid[i]
        var = sum((x - m) ** 2 for x in window) / period
        sd = var ** 0.5
        upper[i] = m + mult * sd
        lower[i] = m - mult * sd
        if upper[i] != lower[i]:
            pctb[i] = (closes[i] - lower[i]) / (upper[i] - lower[i])
        if m:
            width[i] = (upper[i] - lower[i]) / m * 100.0
    return {"mid": mid, "upper": upper, "lower": lower, "pctb": pctb, "width": width}


def true_ranges(candles):
    out = []
    for i, c in enumerate(candles):
        if i == 0:
            out.append(c["h"] - c["l"])
            continue
        prev_close = candles[i - 1]["c"]
        out.append(max(c["h"] - c["l"], abs(c["h"] - prev_close), abs(c["l"] - prev_close)))
    return out


def atr(candles, period=14):
    tr = true_ranges(candles)
    out = [None] * len(candles)
    if len(candles) < period:
        return out
    prev = sum(tr[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(candles)):
        prev = (prev * (period - 1) + tr[i]) / period
        out[i] = prev
    return out


def rolling_vwap(candles, window=24):
    """VWAP over a sliding window of bars (24 bars ~ one day on 1h).

    FX feeds carry no usable volume, so when volume is zero the same window
    degrades to an equal-weight average of typical price.
    """
    out = [None] * len(candles)
    for i in range(len(candles)):
        if i + 1 < window:
            continue
        chunk = candles[i - window + 1:i + 1]
        vol = sum(c["v"] for c in chunk)
        if vol <= 0:
            out[i] = sum((c["h"] + c["l"] + c["c"]) / 3.0 for c in chunk) / window
            continue
        tp = sum(((c["h"] + c["l"] + c["c"]) / 3.0) * c["v"] for c in chunk)
        out[i] = tp / vol
    return out


def vwap_mode(candles, window=24):
    chunk = candles[-window:]
    return "volume-weighted" if sum(c["v"] for c in chunk) > 0 else "time-weighted (volume tidak tersedia)"


def swing_levels(candles, lookback=20):
    """Highest high / lowest low of the previous `lookback` bars, excluding the last bar."""
    if len(candles) < lookback + 1:
        return None, None
    window = candles[-lookback - 1:-1]
    return max(c["h"] for c in window), min(c["l"] for c in window)


def pct_change(a, b):
    return (a - b) / b * 100.0 if b else None
