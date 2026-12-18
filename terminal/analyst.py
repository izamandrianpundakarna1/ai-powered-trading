"""Question answering over one snapshot.

Two engines:
  * rules (always available) - keyword routing over the computed snapshot
  * llm   (optional)         - OpenAI-compatible endpoint configured through
                               LLM_BASE_URL, LLM_API_KEY, LLM_MODEL; the model
                               only sees the snapshot JSON, never live tools.
"""

import json
import os
import urllib.request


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
        "price": lambda: "Harga %s: %s, perubahan 24 jam %s, candle terakhir %s." % (
            snap["symbol"], _fmt(snap["price"], snap.get("decimals", 2)),
            _pct(snap.get("change_24h_pct")), snap.get("last_candle_at") or "n/a"),
    }
    if not hits:
        return _overview(snap, news_items), ["overview"]
    body = "\n\n".join(handlers[h]() for h in hits[:3])
    return body, hits[:3]


# ------------------------------------------------------------------ llm path

def llm_config():
    base = os.environ.get("LLM_BASE_URL", "").rstrip("/")
    key = os.environ.get("LLM_API_KEY", "")
    model = os.environ.get("LLM_MODEL", "")
    if base and key and model:
        try:
            max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "1500"))
        except ValueError:
            max_tokens = 1500
        return {"base_url": base, "api_key": key, "model": model, "max_tokens": max_tokens}
    return None


def answer_llm(question, snap, news_items, cfg, timeout=60):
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
    budget = int(cfg.get("max_tokens") or 1500)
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


def answer(question, snap, news_items, prefer_llm=True):
    question = (question or "").strip()
    if not question:
        return {"answer": "Tulis pertanyaan dulu, misalnya: kenapa sinyalnya neutral?", "engine": "rules", "intents": []}
    cfg = llm_config() if prefer_llm else None
    if cfg:
        try:
            text = answer_llm(question, snap, news_items, cfg)
            return {"answer": text, "engine": "llm", "model": cfg["model"], "intents": classify(question)}
        except Exception as exc:
            text, intents = answer_rules(question, snap, news_items)
            return {"answer": text, "engine": "rules", "llm_error": str(exc), "intents": intents}
    text, intents = answer_rules(question, snap, news_items)
    return {"answer": text, "engine": "rules", "intents": intents}
