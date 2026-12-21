"""Question answering over one snapshot.

Two engines:
  * rules (always available) - keyword routing over the computed snapshot
  * llm   (optional)         - a chain of OpenAI-compatible endpoints; the model
                               only sees the snapshot JSON, never live tools.

The chain is configured with LLM_PROVIDERS="gemini,groq" plus per-provider
variables (GEMINI_BASE_URL, GEMINI_API_KEY, GEMINI_MODEL, ...). The legacy
single-provider trio LLM_BASE_URL/LLM_API_KEY/LLM_MODEL still works. Providers
are tried in order; the first one that answers wins, and when all of them fail
the caller gets the rules answer plus an llm_error summary.
"""

import json
import os
import re
import urllib.request

DEFAULT_MAX_TOKENS = 600
DEFAULT_TIMEOUT = 20


def _fmt(v, decimals):
    if v is None:
        return "n/a"
    return ("{:,." + str(decimals) + "f}").format(v)


def _pct(v):
    return "n/a" if v is None else "%+.2f%%" % v


def _signal_summary(snap):
    sig = snap.get("signal")
    if not sig:
        return "Belum ada cukup data untuk menghitung sinyal di timeframe ini."
    d = snap.get("decimals", 2)
    lines = [
        "Bias %s (skor %+d, keyakinan %d%%, rezim: %s)." % (sig["bias"], sig["score"], sig["confidence"], sig["regime"]),
        "Harga terakhir %s, 24 jam %s." % (_fmt(snap["price"], d), _pct(snap.get("change_24h_pct"))),
    ]
    if sig["stop"] is not None:
        lines.append("Level indikatif: entry ~%s, stop %s, TP1 %s, TP2 %s (R:R 1:1.5 / 1:2.5)." % (
            _fmt(sig["entry"], d), _fmt(sig["stop"], d), _fmt(sig["tp1"], d), _fmt(sig["tp2"], d)))
    else:
        lv = sig.get("levels") or {}
        lines.append("Tanpa bias arah. Range acuan: support %s, resistance %s." % (
            _fmt(lv.get("support"), d), _fmt(lv.get("resistance"), d)))
    return " ".join(lines)


def _reasons(snap):
    sig = snap.get("signal")
    if not sig:
        return "Sinyal belum tersedia."
    out = ["Rincian skor (%+d):" % sig["score"]]
    for r in sig["reasons"]:
        out.append("- %s (%+g): %s" % (r["factor"], r["impact"] if r["impact"] is not None else 0, r["detail"]))
    if sig.get("cautions"):
        out.append("Catatan: " + " ".join(sig["cautions"]))
    return "\n".join(out)


def _momentum(snap):
    ind = snap.get("indicators") or {}
    return "RSI14 %s, MACD line %.6g, histogram %.6g, posisi Bollinger %.0f%%." % (
        "n/a" if ind.get("rsi") is None else "%.1f" % ind["rsi"],
        ind.get("macd_line") or 0, ind.get("macd_hist") or 0,
        (ind.get("bb_pctb") or 0) * 100)


def _trend(snap):
    ind = snap.get("indicators") or {}
    d = snap.get("decimals", 2)
    emas = [x for x in [ind.get("ema20"), ind.get("ema50"), ind.get("ema200")] if x]
    where = "di atas semua EMA" if emas and snap["price"] > max(emas) else (
        "di bawah semua EMA" if emas and snap["price"] < min(emas) else "di antara EMA kunci")
    return "EMA20 %s, EMA50 %s, EMA200 %s; harga %s." % (
        _fmt(ind.get("ema20"), d), _fmt(ind.get("ema50"), d), _fmt(ind.get("ema200"), d), where)


def _volatility(snap):
    ind = snap.get("indicators") or {}
    if ind.get("atr") is None:
        return "ATR belum tersedia."
    return "ATR14 %s poin (%.2f%% harga; rata-rata 100 bar terakhir %.2f%%)." % (
        _fmt(ind["atr"], snap.get("decimals", 2)), ind["atr_pct"], ind.get("atr_pct_baseline") or 0)


def _levels(snap):
    st = snap.get("structure") or {}
    d = snap.get("decimals", 2)
    return "Swing high 20 bar: %s, swing low 20 bar: %s. Harga sekarang %s." % (
        _fmt(st.get("swing_high"), d), _fmt(st.get("swing_low"), d), _fmt(snap["price"], d))


def _orderflow(snap):
    of = snap.get("orderflow")
    if not of:
        return ("Order flow tidak tersedia untuk %s: forex tidak punya order book publik "
                "di sumber data gratis ini." % snap["symbol"])
    book, taker = of["book"], of["taker"]
    return ("Order book top 100 level: bid $%s vs ask $%s (imbalance %.2f, %s). "
            "Taker 1.000 trade terakhir: beli $%s vs jual $%s (delta %.2f). Trade besar >=$50k: %d beli, %d jual." % (
                "{:,.0f}".format(book["bid_usd"]), "{:,.0f}".format(book["ask_usd"]), of["book_imbalance"],
                "bid lebih tebal" if of["book_imbalance"] > 0 else "ask lebih tebal",
                "{:,.0f}".format(taker["buy_usd"]), "{:,.0f}".format(taker["sell_usd"]), of["taker_delta"],
                taker["large_buy"], taker["large_sell"]))


def _marketcap(snap):
    cmc = snap.get("cmc")
    if not cmc:
        return ("Market cap %s tidak tersedia: CoinMarketCap hanya dipakai untuk koin "
                "(BTC/USDT), bukan pasangan forex." % snap["symbol"])
    sup = ""
    if cmc.get("circulating_supply") is not None:
        sup = " Suplai beredar %s" % "{:,.0f}".format(cmc["circulating_supply"])
        if cmc.get("max_supply"):
            sup += " dari maksimum %s" % "{:,.0f}".format(cmc["max_supply"])
        sup += "."
    return ("CoinMarketCap: market cap $%s (peringkat #%s, dominasi %.2f%%), volume 24 jam $%s; "
            "perubahan 7 hari %s.%s" % (
                "{:,.0f}".format(cmc.get("market_cap") or 0), cmc.get("rank") or "n/a",
                cmc.get("dominance_pct") or 0.0, "{:,.0f}".format(cmc.get("volume_24h") or 0),
                _pct(cmc.get("change_7d_pct")), sup))


def _news(news_items):
    if not news_items:
        return "Belum ada headline yang berhasil diambil untuk topik ini."
    lines = ["Headline terbaru:"]
    for it in news_items[:2]:
        lines.append("- %s (%s)" % (it["title"], it["source"]))
    return "\n".join(lines)


def _overview(snap, news_items):
    out = [_signal_summary(snap)]
    out.append(_trend(snap) if snap.get("indicators") else "")
    out.append(_volatility(snap) if snap.get("indicators") else "")
    if snap.get("orderflow"):
        out.append(_orderflow(snap))
    if news_items:
        out.append("Headline teratas: " + " | ".join(i["title"] for i in news_items[:3]))
    return "\n".join(x for x in out if x)


INTENTS = [
    ("signal", ["sinyal", "bias", "beli", "jual", "entry", "short", "long", " tp", "take profit", "stop loss", "rekomendasi", "analisa", "analisis"]),
    ("reasons", ["kenapa", "alasan", "rincian", "breakdown", "skor"]),
    ("momentum", ["rsi", "momentum", "macd", "bollinger", "stochastic"]),
    ("trend", ["tren", "trend", "ema", "arah"]),
    ("volatility", ["volatil", "atr", "range harian", "risiko"]),
    ("levels", ["level", "support", "resistance", "swing"]),
    ("orderflow", ["orderflow", "order flow", "order book", "orderbook", "imbalance", "taker", "whale", "bandar"]),
    ("news", ["berita", "news", "headline", "kabar"]),
    ("marketcap", ["market cap", "marketcap", "kapitalisasi", "dominasi", "dominance",
                   "peringkat", "rank", "supply", "sirkulasi", "coinmarketcap", "cmc"]),
    ("price", ["harga", "price", "berapa"]),
]


def classify(question):
    q = " " + question.lower() + " "
    hits = []
    for name, keys in INTENTS:
        if any(k in q for k in keys):
            hits.append(name)
    return hits


def answer_rules(question, snap, news_items):
    hits = classify(question)
    handlers = {
        "signal": lambda: _signal_summary(snap),
        "reasons": lambda: _reasons(snap),
        "momentum": lambda: _momentum(snap),
        "trend": lambda: _trend(snap),
        "volatility": lambda: _volatility(snap),
        "levels": lambda: _levels(snap),
        "orderflow": lambda: _orderflow(snap),
        "news": lambda: _news(news_items),
        "marketcap": lambda: _marketcap(snap),
        "price": lambda: "Harga %s: %s, perubahan 24 jam %s, candle terakhir %s." % (
            snap["symbol"], _fmt(snap["price"], snap.get("decimals", 2)),
            _pct(snap.get("change_24h_pct")), snap.get("last_candle_at") or "n/a"),
    }
    if not hits:
        return _overview(snap, news_items), ["overview"]
    body = "\n\n".join(handlers[h]() for h in hits[:3])
    return body, hits[:3]


# ------------------------------------------------------------------ llm path

def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _read_provider(prefix, name):
    """Build one provider config from PREFIX_BASE_URL / _API_KEY / _MODEL."""
    base = (os.environ.get(prefix + "_BASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get(prefix + "_API_KEY") or "").strip()
    model = (os.environ.get(prefix + "_MODEL") or "").strip()
    if not (base and key and model):
        return None
    return {
        "name": name,
        "base_url": base,
        "api_key": key,
        "model": model,
        "max_tokens": _int_env(prefix + "_MAX_TOKENS", _int_env("LLM_MAX_TOKENS", DEFAULT_MAX_TOKENS)),
        "timeout": _int_env(prefix + "_TIMEOUT", _int_env("LLM_TIMEOUT", DEFAULT_TIMEOUT)),
    }


def llm_providers():
    """Ordered provider chain; empty list means "run without an LLM"."""
    raw = os.environ.get("LLM_PROVIDERS") or ""
    names = [n.strip() for n in raw.replace(";", ",").split(",") if n.strip()]
    if not names:
        legacy = _read_provider("LLM", "llm")
        return [legacy] if legacy else []
    chain = []
    for raw_name in names:
        prefix = re.sub(r"[^A-Z0-9]+", "_", raw_name.upper()).strip("_")
        if not prefix:
            continue
        provider = _read_provider(prefix, raw_name.lower())
        if provider:
            chain.append(provider)
    return chain


def llm_config():
    """First provider of the chain (kept for callers that only need one)."""
    chain = llm_providers()
    return chain[0] if chain else None


def answer_llm(question, snap, news_items, cfg, timeout=None):
    sig = snap.get("signal") or {}
    context = {
        "symbol": snap.get("symbol"),
        "timeframe": snap.get("timeframe"),
        "source": snap.get("source"),
        "last_candle_at": snap.get("last_candle_at"),
        "price": snap.get("price"),
        "change_24h_pct": snap.get("change_24h_pct"),
        "indicators": snap.get("indicators"),
        "structure": snap.get("structure"),
        "orderflow": snap.get("orderflow"),
        "cmc": snap.get("cmc"),
        "signal": {
            "bias": sig.get("bias"), "score": sig.get("score"), "confidence": sig.get("confidence"),
            "entry": sig.get("entry"), "stop": sig.get("stop"), "tp1": sig.get("tp1"), "tp2": sig.get("tp2"),
            "reasons": sig.get("reasons"), "cautions": sig.get("cautions"),
        } if sig else None,
        "headlines": [{"title": n["title"], "source": n["source"]} for n in news_items[:6]],
    }
    system = (
        "Kamu analis pasar untuk sebuah trading terminal. Jawab dalam bahasa Indonesia, ringkas, "
        "maksimal 5 kalimat. Pakai HANYA angka dari data JSON berikut; kalau data tidak ada, katakan "
        "tidak tersedia. Bulatkan angka: 2 desimal untuk Bitcoin, 5 desimal untuk pasangan forex, "
        "1 desimal untuk persentase. Tanpa formatting markdown. Sebut sinyal sebagai olahan data, "
        "bukan jaminan, dan sebut risiko utamanya."
    )
    user = "DATA:\n" + json.dumps(context, ensure_ascii=False) + "\n\nPERTANYAAN: " + question
    budget = int(cfg.get("max_tokens") or DEFAULT_MAX_TOKENS)
    if timeout is None:
        timeout = int(cfg.get("timeout") or DEFAULT_TIMEOUT)
    for attempt in range(2):
        body = {
            "model": cfg["model"],
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.2,
            "max_tokens": budget,
        }
        req = urllib.request.Request(
            cfg["base_url"] + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["api_key"]},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        msg = data["choices"][0]["message"]
        content = (msg.get("content") or "").strip()
        if content:
            return content
        # reasoning models can spend the whole budget on hidden reasoning and
        # return an empty content string; retry once with double the budget
        budget *= 2
    raise ValueError("model mengembalikan jawaban kosong setelah 2 percobaan")


def _short_error(exc):
    text = str(exc) or exc.__class__.__name__
    return text if len(text) <= 160 else text[:157] + "..."


def answer(question, snap, news_items, prefer_llm=True, providers=None):
    question = (question or "").strip()
    if not question:
        return {"answer": "Tulis pertanyaan dulu, misalnya: kenapa sinyalnya neutral?", "engine": "rules", "intents": []}
    if providers is None:
        providers = llm_providers() if prefer_llm else []
    errors = []
    for cfg in providers:
        try:
            text = answer_llm(question, snap, news_items, cfg)
            result = {"answer": text, "engine": "llm", "provider": cfg["name"], "model": cfg["model"],
                      "intents": classify(question)}
            if errors:
                result["fallbacks"] = errors
            return result
        except Exception as exc:  # noqa: BLE001 - any provider failure moves to the next one
            errors.append("%s: %s" % (cfg.get("name", "llm"), _short_error(exc)))
    text, intents = answer_rules(question, snap, news_items)
    result = {"answer": text, "engine": "rules", "intents": intents}
    if errors:
        result["llm_error"] = "; ".join(errors)
    return result
