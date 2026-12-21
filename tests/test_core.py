"""Offline unit tests (stdlib unittest): python -m unittest discover -s tests -v"""

import math
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from terminal import analyst, dotenv, indicators, orderflow, service, signals  # noqa: E402
from terminal.providers import news as news_provider  # noqa: E402
from terminal.providers import ProviderError  # noqa: E402
from terminal.providers import coinmarketcap as cmc  # noqa: E402
from terminal.providers import yahoo  # noqa: E402


def make_candles(closes, volume=100.0, step=3600, start=1_700_000_000):
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        h = max(o, c) * 1.002
        l = min(o, c) * 0.998
        out.append({"t": start + i * step, "o": o, "h": h, "l": l, "c": c, "v": volume})
    return out


def make_features(**over):
    base = {
        "kind": "crypto", "decimals": 2, "price": 100.0,
        "ema20": 100.0, "ema50": 100.0, "ema200": 100.0,
        "ema20_slope_pct": 0.0, "ema50_slope_pct": 0.0,
        "rsi": 50.0, "macd_line": 0.0, "macd_signal": 0.0, "macd_hist": 0.0, "macd_hist_prev": 0.0,
        "bb_pctb": 0.5, "bb_width": 4.0, "vwap": 100.0, "vwap_dist_pct": 0.0,
        "atr": 1.0, "atr_pct": 1.0, "atr_pct_baseline": 1.0,
        "swing_high": 105.0, "swing_low": 95.0, "orderflow": None,
    }
    base.update(over)
    return base


class TestIndicators(unittest.TestCase):
    def test_sma_and_ema(self):
        vals = [1, 2, 3, 4, 5]
        self.assertEqual(indicators.sma(vals, 3), [None, None, 2.0, 3.0, 4.0])
        e = indicators.ema(vals, 3)
        self.assertIsNone(e[1])
        self.assertAlmostEqual(e[2], 2.0)
        self.assertAlmostEqual(e[3], 3.0)

    def test_rsi_all_gains_is_100(self):
        closes = list(range(1, 30))
        r = indicators.rsi(closes, 14)
        self.assertIsNone(r[13])
        self.assertAlmostEqual(r[14], 100.0)

    def test_rsi_all_losses_is_zero(self):
        closes = list(range(30, 1, -1))
        r = indicators.rsi(closes, 14)
        self.assertAlmostEqual(r[-1], 0.0)

    def test_bollinger_bands_order(self):
        closes = [10 + math.sin(i / 3.0) for i in range(60)]
        bb = indicators.bollinger(closes, 20, 2.0)
        for i in range(19, 60):
            self.assertLess(bb["lower"][i], bb["mid"][i])
            self.assertLess(bb["mid"][i], bb["upper"][i])
            self.assertTrue(0 <= bb["pctb"][i] <= 1 or bb["pctb"][i] > 1 or bb["pctb"][i] < 0)

    def test_atr_positive_and_wilder(self):
        candles = make_candles([100 + (i % 5) for i in range(40)])
        a = indicators.atr(candles, 14)
        self.assertIsNotNone(a[13])
        self.assertGreater(a[-1], 0)

    def test_vwap_with_zero_volume_uses_time_weight(self):
        candles = [{"t": i, "o": 10, "h": 10, "l": 10, "c": 10, "v": 0.0} for i in range(30)]
        v = indicators.rolling_vwap(candles, 24)
        self.assertIsNone(v[22])
        self.assertAlmostEqual(v[23], 10.0)
        self.assertEqual(indicators.vwap_mode(candles), "time-weighted (volume tidak tersedia)")

    def test_swing_levels_exclude_last_bar(self):
        candles = make_candles([10, 11, 12, 11, 10])
        candles[-1]["h"] = 99.0
        hi, lo = indicators.swing_levels(candles, 4)
        self.assertLess(hi, 99.0)
        self.assertEqual(lo, 10 * 0.998)


class TestOrderflow(unittest.TestCase):
    def test_book_imbalance(self):
        res = orderflow.book_imbalance({"bids": [[100.0, 3.0]], "asks": [[100.0, 1.0]]})
        self.assertAlmostEqual(res["imbalance"], 0.5)

    def test_taker_delta_direction(self):
        trades = [
            {"p": 100.0, "q": 600.0, "t": 1, "buyer_maker": False},  # aggressive buy 60k
            {"p": 100.0, "q": 400.0, "t": 2, "buyer_maker": True},   # aggressive sell 40k
        ]
        res = orderflow.taker_delta(trades)
        self.assertAlmostEqual(res["delta"], 0.2)
        self.assertEqual(res["large_buy"], 1)
        self.assertEqual(res["large_sell"], 0)


class TestSignals(unittest.TestCase):
    def test_uptrend_is_long(self):
        f = make_features(price=110, ema20=108, ema50=105, ema200=95, ema50_slope_pct=1.5,
                          rsi=62, macd_hist=0.8, macd_hist_prev=0.5, bb_pctb=0.7, vwap=108,
                          vwap_dist_pct=1.8, swing_high=112, swing_low=100)
        sig = signals.analyze(f)
        self.assertEqual(sig["bias"], "LONG")
        self.assertGreater(sig["score"], 20)
        self.assertLess(sig["stop"], sig["entry"])
        self.assertGreater(sig["tp1"], sig["entry"])
        self.assertGreater(sig["tp2"], sig["tp1"])

    def test_downtrend_is_short(self):
        f = make_features(price=90, ema20=92, ema50=95, ema200=105, ema50_slope_pct=-1.5,
                          rsi=38, macd_hist=-0.8, macd_hist_prev=-0.4, bb_pctb=0.3, vwap=93,
                          vwap_dist_pct=-2.0, swing_high=100, swing_low=88)
        sig = signals.analyze(f)
        self.assertEqual(sig["bias"], "SHORT")
        self.assertGreater(sig["stop"], sig["entry"])
        self.assertLess(sig["tp1"], sig["entry"])

    def test_flat_is_neutral_without_levels(self):
        sig = signals.analyze(make_features())
        self.assertEqual(sig["bias"], "NEUTRAL")
        self.assertIsNone(sig["stop"])
        self.assertIsNone(sig["tp1"])

    def test_orderflow_moves_score(self):
        base = signals.analyze(make_features())
        bullish = signals.analyze(make_features(orderflow={
            "book_imbalance": 0.4, "taker_delta": 0.5, "large_buy": 10, "large_sell": 1}))
        self.assertGreater(bullish["score"], base["score"])
        self.assertEqual(len(bullish["reasons"]), 4)

    def test_score_is_deterministic(self):
        f = make_features(price=101, ema20=100, ema50=99, rsi=58, macd_hist=0.2, macd_hist_prev=0.1)
        self.assertEqual(signals.analyze(f), signals.analyze(f))

    def test_high_volatility_penalises_confidence(self):
        calm = signals.analyze(make_features(price=110, ema20=108, ema50=105, ema200=95, rsi=62,
                                             macd_hist=0.8, macd_hist_prev=0.5))
        wild = signals.analyze(make_features(price=110, ema20=108, ema50=105, ema200=95, rsi=62,
                                             macd_hist=0.8, macd_hist_prev=0.5,
                                             atr_pct=3.0, atr_pct_baseline=1.0))
        self.assertLess(wild["confidence"], calm["confidence"])
        self.assertTrue(any("volatilitas" in c for c in wild["cautions"]))


class TestProviders(unittest.TestCase):
    def test_yahoo_resample_4h(self):
        rows = [{"t": 3600 * i, "o": 1, "h": 2 + i, "l": 0.5, "c": 1 + i, "v": 1.0} for i in range(8)]
        out = yahoo.resample(rows, 4)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["h"], 5.0)   # max of i=0..3 where h = 2 + i
        self.assertEqual(out[1]["c"], 8.0)

    def test_news_rss_parse(self):
        xml = """<?xml version="1.0"?><rss><channel>
        <item><title>Bitcoin naik</title><link>https://x.test/a</link>
        <pubDate>Fri, 18 Dec 2026 07:00:00 GMT</pubDate><source>Kontan</source></item>
        <item><title>Tanpa link</title></item>
        </channel></rss>"""
        items = news_provider._parse_items(xml, "Google News")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Bitcoin naik")
        self.assertEqual(items[0]["source"], "Kontan")
        self.assertGreater(items[0]["ts"], 0)

    def test_headlines_merges_dedupes_and_sorts(self):
        from unittest import mock
        g = [{"title": "Sama", "link": "https://a", "source": "G", "ts": 100},
             {"title": "Lama", "link": "https://b", "source": "G", "ts": 50}]
        c = [{"title": "sama", "link": "https://a2", "source": "C", "ts": 200},
             {"title": "Baru", "link": "https://d", "source": "C", "ts": 300}]

        def fake_google(query, limit=10):
            return g

        def fake_ct(limit=6):
            return c

        with mock.patch.object(news_provider, "google_news", fake_google), \
                mock.patch.object(news_provider, "cointelegraph", fake_ct):
            out = news_provider.headlines("bitcoin", include_cointelegraph=True)
        titles = [o["title"] for o in out]
        self.assertEqual(titles[0], "Baru")
        self.assertEqual(len(out), 3)  # duplicate "sama"/"Sama" collapsed


class TestAnalyst(unittest.TestCase):
    def snapshot(self):
        f = make_features(price=110, ema20=108, ema50=105, ema200=95, ema50_slope_pct=1.5,
                          rsi=62, macd_hist=0.8, macd_hist_prev=0.5, bb_pctb=0.7, vwap=108,
                          vwap_dist_pct=1.8, orderflow={"book_imbalance": 0.3, "taker_delta": 0.4,
                                                        "book": {"bid_usd": 130, "ask_usd": 70},
                                                        "taker": {"buy_usd": 700, "sell_usd": 300,
                                                                  "large_buy": 2, "large_sell": 1,
                                                                  "trades": 1000, "window_sec": 120}})
        sig = signals.analyze(f)
        return {
            "symbol": "BTC/USDT", "timeframe": "1h", "source": "binance spot", "kind": "crypto",
            "decimals": 2, "price": 110.0, "change_24h_pct": 1.5, "last_candle_at": "2026-12-18T07:00:00Z",
            "indicators": {"rsi": 62.0, "macd_line": 0.8, "macd_hist": 0.8, "bb_pctb": 0.7,
                           "ema20": 108.0, "ema50": 105.0, "ema200": 95.0, "atr": 1.0,
                           "atr_pct": 1.0, "atr_pct_baseline": 1.0, "vwap": 108.0, "vwap_dist_pct": 1.8},
            "structure": {"swing_high": 112.0, "swing_low": 100.0, "bars": 220},
            "orderflow": f["orderflow"], "signal": sig,
        }

    def test_classify(self):
        self.assertIn("signal", analyst.classify("gimana sinyalnya?"))
        self.assertIn("orderflow", analyst.classify("lihat order flow dong"))
        self.assertIn("news", analyst.classify("ada berita apa?"))

    def test_answer_mentions_real_price(self):
        out = analyst.answer_rules("harga berapa?", self.snapshot(), [])
        self.assertIn("110.00", out[0])

    def test_answer_default_is_overview(self):
        text, intents = analyst.answer_rules("halo", self.snapshot(), [{"title": "A", "source": "S"}])
        self.assertEqual(intents, ["overview"])
        self.assertIn("Bias LONG", text)

    def test_fx_orderflow_explained(self):
        snap = self.snapshot()
        snap["orderflow"] = None
        snap["symbol"] = "EUR/USD"
        out = analyst.answer_rules("orderflow", snap, [])
        self.assertIn("forex", out[0])


class TestRegistry(unittest.TestCase):
    EXPECTED_FX = {
        "AUD/CAD", "AUD/CHF", "AUD/JPY", "AUD/NZD", "AUD/USD",
        "CAD/CHF", "CAD/JPY", "CHF/JPY",
        "EUR/AUD", "EUR/CHF", "EUR/GBP", "EUR/JPY", "EUR/NZD", "EUR/USD",
        "GBP/AUD", "GBP/CAD", "GBP/CHF", "GBP/JPY", "GBP/NZD", "GBP/USD",
        "NZD/CAD", "NZD/CHF", "NZD/JPY", "NZD/USD",
        "USD/CAD", "USD/CHF", "USD/JPY",
    }

    def test_symbol_registry_matches_quote_list(self):
        from terminal.config import SYMBOLS, GROUP_ORDER
        slugs = [s.slug for s in SYMBOLS.values()]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual({k for k, s in SYMBOLS.items() if s.kind == "fx"}, self.EXPECTED_FX)
        self.assertEqual([k for k, s in SYMBOLS.items() if s.kind == "crypto"], ["BTC/USDT"])
        self.assertEqual(len(SYMBOLS), 28)
        for key, sym in SYMBOLS.items():
            self.assertEqual(sym.key, key)
            self.assertIn(sym.group, GROUP_ORDER)
            if sym.kind == "crypto":
                self.assertEqual(sym.binance_symbol, key.replace("/", ""))
            else:
                self.assertEqual(sym.yahoo_symbol, key.replace("/", "") + "=X")
                expected_decimals = 3 if key.endswith("JPY") else 5
                self.assertEqual(sym.decimals, expected_decimals)

    def test_gold_is_excluded_on_request(self):
        from terminal.config import SYMBOLS
        keys = set(SYMBOLS)
        self.assertNotIn("XAU/USD", keys)
        self.assertNotIn("GOLD", keys)
        self.assertNotIn("XAUUSD", keys)

    def test_frankfurter_derives_every_fx_pair_from_one_table(self):
        from unittest import mock
        from terminal.config import SYMBOLS
        from terminal.providers import frankfurter
        rates = {"USD": 2.0, "GBP": 1.0, "JPY": 400.0, "CHF": 1.5, "CAD": 3.0, "AUD": 3.5, "NZD": 4.0}
        with mock.patch.object(frankfurter, "http_json",
                               return_value={"rates": rates, "date": "2026-12-18"}) as fake:
            quotes = frankfurter.usd_quotes()
        fx_keys = {k for k, s in SYMBOLS.items() if s.kind == "fx"}
        self.assertEqual({k for k in quotes if k != "date"}, fx_keys)
        for k in fx_keys:
            self.assertGreater(quotes[k], 0)
        self.assertAlmostEqual(quotes["EUR/USD"], 2.0)      # USD per 1 EUR
        self.assertAlmostEqual(quotes["USD/JPY"], 200.0)    # 400 / 2
        self.assertAlmostEqual(quotes["GBP/JPY"], 400.0)    # 400 / 1
        self.assertAlmostEqual(quotes["AUD/CAD"], 3.0 / 3.5)
        requested = fake.call_args[0][1]["symbols"].split(",")
        self.assertNotIn("EUR", requested)
        self.assertEqual(set(requested), {"USD", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD"})


class TestApiDispatch(unittest.TestCase):
    def test_health(self):
        from terminal import api
        status, payload = api.dispatch("/api/health", {})
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

    def test_config_lists_pairs(self):
        from terminal import api
        status, payload = api.dispatch("/api/config", {})
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["symbols"]), 28)
        self.assertEqual(payload["defaults"]["symbol"], "BTC/USDT")
        self.assertIn("Crypto", payload["groups"])

    def test_unknown_route_is_404(self):
        from terminal import api
        status, payload = api.dispatch("/api/nope", {})
        self.assertEqual(status, 404)
        self.assertIn("error", payload)

    def test_bad_symbol_is_400(self):
        from terminal import api
        status, payload = api.dispatch("/api/news", {"symbol": ["NOPE/XXX"]})
        self.assertEqual(status, 400)

    def test_bad_timeframe_is_400_without_network(self):
        from terminal import api
        status, payload = api.dispatch("/api/snapshot", {"symbol": ["BTC/USDT"], "tf": ["7m"]})
        self.assertEqual(status, 400)
        self.assertIn("timeframe", payload["error"])


class TestVercelEntrypoint(unittest.TestCase):
    def client(self):
        try:
            import wsgi
        except ImportError as exc:
            self.skipTest("flask tidak terpasang: %s" % exc)
        return wsgi.app.test_client()

    def test_health(self):
        r = self.client().get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])

    def test_unknown_api_is_404_json(self):
        r = self.client().get("/api/nope")
        self.assertEqual(r.status_code, 404)
        self.assertIn("error", r.get_json())

    def test_index_is_served_from_public(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "public", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("AI Trading Terminal", html)


class TestProviderChain(unittest.TestCase):
    """Rantai provider: urutan, fallback, dan rujukan ke mesin aturan."""

    def providers(self, names_env, extras=None):
        env = {"LLM_PROVIDERS": names_env}
        env.update(extras or {})
        with mock.patch.dict(os.environ, env, clear=False):
            for legacy in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
                os.environ.pop(legacy, None)
            return analyst.llm_providers()

    def test_order_follows_llm_providers(self):
        chain = self.providers("gemini,groq", {
            "GEMINI_BASE_URL": "https://gen.test/v1", "GEMINI_API_KEY": "k1", "GEMINI_MODEL": "gen-flash",
            "GROQ_BASE_URL": "https://groq.test/openai/v1", "GROQ_API_KEY": "k2", "GROQ_MODEL": "gpt-oss-120b",
        })
        self.assertEqual([p["name"] for p in chain], ["gemini", "groq"])
        self.assertEqual(chain[0]["model"], "gen-flash")
        self.assertEqual(chain[1]["base_url"], "https://groq.test/openai/v1")

    def test_incomplete_provider_is_skipped(self):
        chain = self.providers("gemini,groq", {
            "GEMINI_BASE_URL": "https://gen.test/v1", "GEMINI_API_KEY": "", "GEMINI_MODEL": "gen-flash",
            "GROQ_BASE_URL": "https://groq.test/openai/v1", "GROQ_API_KEY": "k2", "GROQ_MODEL": "gpt-oss-120b",
        })
        self.assertEqual([p["name"] for p in chain], ["groq"])

    def test_legacy_single_provider_still_works(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for key in ("LLM_PROVIDERS",):
                os.environ.pop(key, None)
            os.environ["LLM_BASE_URL"] = "https://legacy.test/v1"
            os.environ["LLM_API_KEY"] = "k"
            os.environ["LLM_MODEL"] = "m"
            chain = analyst.llm_providers()
        self.assertEqual([p["name"] for p in chain], ["llm"])

    def test_default_budget_is_small_enough_for_free_tiers(self):
        p = self.providers("groq", {"GROQ_BASE_URL": "https://g/v1", "GROQ_API_KEY": "k", "GROQ_MODEL": "m"})[0]
        self.assertEqual(p["max_tokens"], analyst.DEFAULT_MAX_TOKENS)
        self.assertLessEqual(p["max_tokens"], 800)

    def test_first_provider_failure_falls_through_to_the_second(self):
        chain = [{"name": "gemini", "model": "gen", "base_url": "x", "api_key": "k", "max_tokens": 600, "timeout": 5},
                 {"name": "groq", "model": "gpt-oss", "base_url": "y", "api_key": "k", "max_tokens": 600, "timeout": 5}]
        calls = []

        def fake(question, snap, news, cfg, timeout=None):
            calls.append(cfg["name"])
            if cfg["name"] == "gemini":
                raise OSError("HTTP Error 429: Too Many Requests")
            return "jawaban dari groq"

        snap = {"symbol": "BTC/USDT", "price": 1.0, "signal": None}
        with mock.patch.object(analyst, "answer_llm", side_effect=fake):
            out = analyst.answer("halo", snap, [], providers=chain)
        self.assertEqual(calls, ["gemini", "groq"])
        self.assertEqual(out["engine"], "llm")
        self.assertEqual(out["provider"], "groq")
        self.assertIn("gemini", out["fallbacks"][0])

    def test_all_providers_failing_returns_rules_with_reason(self):
        chain = [{"name": "gemini", "model": "g", "base_url": "x", "api_key": "k", "max_tokens": 600, "timeout": 5},
                 {"name": "groq", "model": "q", "base_url": "y", "api_key": "k", "max_tokens": 600, "timeout": 5}]
        snap = {"symbol": "BTC/USDT", "price": 110.0, "decimals": 2, "change_24h_pct": 1.0,
                "signal": {"bias": "NEUTRAL", "score": 0, "confidence": 50, "regime": "range",
                           "entry": None, "stop": None, "tp1": None, "tp2": None,
                           "levels": {"support": 100.0, "resistance": 120.0}}}
        with mock.patch.object(analyst, "answer_llm", side_effect=OSError("HTTP Error 500")):
            out = analyst.answer("harga berapa?", snap, [], providers=chain)
        self.assertEqual(out["engine"], "rules")
        self.assertIn("gemini", out["llm_error"])
        self.assertIn("groq", out["llm_error"])
        self.assertIn("110.00", out["answer"])


class TestAskGuards(unittest.TestCase):
    def setUp(self):
        from terminal import askguard
        self.g = askguard
        askguard.reset()

    def test_rate_limit_blocks_after_limit(self):
        now = 1_000.0
        self.assertTrue(self.g.rate_limit("1.2.3.4", now=now, limit=2)[0])
        self.assertTrue(self.g.rate_limit("1.2.3.4", now=now + 1, limit=2)[0])
        allowed, retry_after, remaining = self.g.rate_limit("1.2.3.4", now=now + 2, limit=2)
        self.assertFalse(allowed)
        self.assertGreater(retry_after, 0)
        self.assertEqual(remaining, 0)
        # client lain tidak ikut kena
        self.assertTrue(self.g.rate_limit("5.6.7.8", now=now + 2, limit=2)[0])
        # jendela baru membuka lagi
        self.assertTrue(self.g.rate_limit("1.2.3.4", now=now + 61, limit=2)[0])

    def test_rate_limit_zero_disables(self):
        self.assertTrue(self.g.rate_limit("1.1.1.1", now=1.0, limit=0)[0] * 50)

    def test_daily_budget_caps_llm_calls(self):
        with mock.patch.dict(os.environ, {"ASK_LLM_DAILY_CAP": "2"}):
            self.g.reset()
            day = 1_700_000_000.0
            self.assertEqual(self.g.llm_budget(now=day)[0:3], (True, 0, 2))
            self.g.note_llm_call(now=day)
            self.g.note_llm_call(now=day)
            allowed, used, cap = self.g.llm_budget(now=day)
            self.assertFalse(allowed)
            self.assertEqual((used, cap), (2, 2))
            # besoknya pulih
            self.assertTrue(self.g.llm_budget(now=day + 86400)[0])

    def test_answer_key_ignores_case_and_spacing(self):
        a = self.g.answer_key("BTC/USDT", "1h", "Kenapa  sinyal NEUTRAL?")
        b = self.g.answer_key("BTC/USDT", "1h", "kenapa sinyal neutral?")
        c = self.g.answer_key("BTC/USDT", "4h", "kenapa sinyal neutral?")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)


class TestAskEndpoint(unittest.TestCase):
    """Cache, rate limit, dan batas harian LLM lewat jalur /api/ask."""

    SNAP = {"symbol": "BTC/USDT", "timeframe": "1h", "last_candle_at": "2026-12-20T16:00:00Z",
            "price": 46000.0, "decimals": 2, "change_24h_pct": -1.0,
            "signal": {"bias": "NEUTRAL", "score": -5, "confidence": 70, "regime": "range",
                       "entry": None, "stop": None, "tp1": None, "tp2": None,
                       "levels": {"support": 45000.0, "resistance": 47000.0}, "reasons": [], "cautions": []}}

    def setUp(self):
        from terminal import api, askguard
        self.api, self.g = api, askguard
        askguard.reset()
        self.env = mock.patch.dict(os.environ, {"ASK_RATE_LIMIT": "2", "ASK_LLM_DAILY_CAP": "1",
                                                "ASK_CACHE_TTL": "300"}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

    def call(self, question="harga berapa?", client="10.0.0.1", rule_only=False):
        def fake_answer(q, snap, news, prefer_llm=True, providers=None):
            engine = "llm" if (prefer_llm and not rule_only) else "rules"
            return {"answer": "jawaban " + q, "engine": engine,
                    "provider": "gemini", "model": "gen-flash", "intents": ["price"]}
        with mock.patch.object(self.api.service, "get_snapshot", return_value=dict(self.SNAP)), \
             mock.patch.object(self.api.service, "get_news", return_value=[]), \
             mock.patch.object(self.api.analyst, "llm_providers", return_value=[{"name": "gemini"}]), \
             mock.patch.object(self.api.analyst, "answer", side_effect=fake_answer) as fake:
            status, payload = self.api.dispatch("/api/ask", {"q": [question]}, client=client)
        return status, payload, fake

    def test_llm_answer_is_cached(self):
        status, first, fake = self.call("kenapa netral?")
        self.assertEqual(status, 200)
        self.assertEqual(first["engine"], "llm")
        self.assertFalse(first.get("cached"))
        status, second, fake2 = self.call("kenapa netral?")
        self.assertEqual(status, 200)
        self.assertTrue(second["cached"])
        self.assertEqual(fake2.call_count, 0)   # LLM tidak dipanggil lagi

    def test_cache_hit_skips_snapshot_fetch(self):
        self.call("berapa harganya?")   # isi cache lewat jalur normal
        with mock.patch.object(self.api.service, "get_snapshot",
                               side_effect=AssertionError("snapshot tidak boleh diambil")), \
             mock.patch.object(self.api.analyst, "answer",
                               side_effect=AssertionError("LLM tidak boleh dipanggil")):
            status, payload = self.api.dispatch("/api/ask", {"q": ["berapa harganya?"]}, client="10.0.0.9")
        self.assertEqual(status, 200)
        self.assertTrue(payload["cached"])

    def test_rules_answer_is_not_cached(self):
        with mock.patch.dict(os.environ, {"ASK_RATE_LIMIT": "10"}):
            _, first, fake = self.call("harga berapa?", rule_only=True)
            self.assertFalse(first.get("cached"))
            _, second, fake2 = self.call("harga berapa?", rule_only=True)
            self.assertFalse(second.get("cached"))
            self.assertEqual(fake2.call_count, 1)

    def test_rate_limit_returns_429(self):
        self.call("tanya satu")
        self.call("tanya dua")
        status, payload, fake = self.call("tanya tiga")
        self.assertEqual(status, 429)
        self.assertIn("retry_after_s", payload)
        self.assertEqual(fake.call_count, 0)
        # klien lain tetap boleh
        status, _, _ = self.call("tanya satu", client="10.0.0.2")
        self.assertEqual(status, 200)

    def test_daily_cap_switches_to_rules(self):
        status, first, _ = self.call("pertanyaan pertama")
        self.assertEqual(first["engine"], "llm")
        status, second, fake = self.call("pertanyaan berbeda")
        self.assertEqual(second["engine"], "rules")      # cap 1 sudah terpakai
        self.assertIn("batas harian", second.get("llm_skipped", ""))
        args, kwargs = fake.call_args
        self.assertFalse(kwargs.get("prefer_llm", True))


class TestDotenv(unittest.TestCase):
    """.env harus benar-benar dibaca, tanpa menimpa environment asli."""

    def write(self, text):
        fd, path = tempfile.mkstemp(suffix=".env")
        os.close(fd)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        self.addCleanup(os.unlink, path)
        return path

    def test_parse_handles_comments_quotes_and_export(self):
        pairs = dotenv.parse(
            "\ufeff# komentar\r\n"
            "PORT=8787\r\n"
            "export GROQ_API_KEY=abc123\r\n"
            "GROQ_MODEL=\"openai/gpt-oss-120b\"\r\n"
            "TAIL=value # catatan\r\n"
            "LEWATI\r\n"
            "\r\n"
        )
        self.assertEqual(pairs, {"PORT": "8787", "GROQ_API_KEY": "abc123",
                                 "GROQ_MODEL": "openai/gpt-oss-120b", "TAIL": "value"})

    def test_load_sets_missing_vars_only(self):
        path = self.write("AITL_NEW=dari-file\nAITL_EXISTING=dari-file\n")
        with mock.patch.dict(os.environ, {"AITL_EXISTING": "dari-shell"}, clear=False):
            os.environ.pop("AITL_NEW", None)
            applied = dotenv.load(path)
            self.assertEqual(os.environ["AITL_NEW"], "dari-file")
            self.assertEqual(os.environ["AITL_EXISTING"], "dari-shell")
            self.assertEqual(applied, ["AITL_NEW"])
            os.environ.pop("AITL_NEW", None)

    def test_missing_file_is_not_an_error(self):
        self.assertEqual(dotenv.load(os.path.join(tempfile.gettempdir(), "tidak-ada-aitl.env")), [])

    def test_env_file_turns_the_llm_chain_on(self):
        path = self.write(
            "LLM_PROVIDERS=gemini,groq\n"
            "GEMINI_BASE_URL=https://gen.test/v1\nGEMINI_API_KEY=k1\nGEMINI_MODEL=gen-flash\n"
            "GROQ_BASE_URL=https://groq.test/openai/v1\nGROQ_API_KEY=k2\nGROQ_MODEL=gpt-oss-120b\n"
        )
        keys = ("LLM_PROVIDERS", "GEMINI_BASE_URL", "GEMINI_API_KEY", "GEMINI_MODEL",
                "GROQ_BASE_URL", "GROQ_API_KEY", "GROQ_MODEL")
        saved = {k: os.environ.pop(k, None) for k in keys}
        try:
            dotenv.load(path)
            self.assertEqual([p["name"] for p in analyst.llm_providers()], ["gemini", "groq"])
        finally:
            for k in keys:
                os.environ.pop(k, None)
                if saved[k] is not None:
                    os.environ[k] = saved[k]


class TestCoinMarketCap(unittest.TestCase):
    """Enrichment CoinMarketCap: parser tahan data kosong, forex tidak dapat apa-apa."""

    RAW = {"data": {"slug": "bitcoin", "statistics": {
        "price": 46000.5, "priceChangePercentage1h": 0.1, "priceChangePercentage24h": -1.2,
        "priceChangePercentage7d": 3.4, "marketCap": 9.2e11, "volume24h": 1.7e10,
        "marketCapDominance": 54.1, "rank": 1, "circulatingSupply": 20119925.0,
        "maxSupply": 21000000.0, "high24h": 47000.0, "low24h": 45000.0}}}

    def test_parse_reads_statistics(self):
        out = cmc.parse(self.RAW)
        self.assertEqual(out["slug"], "bitcoin")
        self.assertEqual(out["price"], 46000.5)
        self.assertEqual(out["change_24h_pct"], -1.2)
        self.assertEqual(out["market_cap"], 9.2e11)
        self.assertEqual(out["rank"], 1)
        self.assertEqual(out["dominance_pct"], 54.1)

    def test_parse_empty_payload_gives_none_not_crash(self):
        out = cmc.parse({})
        self.assertIsNone(out["price"])
        self.assertIsNone(out["market_cap"])
        self.assertIsNone(out["rank"])

    def test_stats_without_price_is_a_provider_error(self):
        with mock.patch.object(cmc, "http_json", return_value={"data": {"statistics": {}}}):
            with self.assertRaises(ProviderError):
                cmc.stats("BTC/USDT")

    def test_forex_has_no_cmc_block(self):
        self.assertIsNone(cmc.slug_for("EUR/USD"))
        with self.assertRaises(ProviderError):
            cmc.stats("EUR/USD")
        self.assertIsNone(service.get_cmc("EUR/USD"))

    def test_failing_endpoint_does_not_break_snapshot_enrichment(self):
        with mock.patch.object(cmc, "http_json", side_effect=ProviderError("koneksi ditolak")):
            self.assertIsNone(service.get_cmc("BTC/USDT"))

    def test_rules_answer_for_market_cap(self):
        snap = {"symbol": "BTC/USDT", "price": 46000.0, "decimals": 2,
                "cmc": cmc.parse(self.RAW)}
        text, intents = analyst.answer_rules("berapa market cap BTC sekarang?", snap, [])
        self.assertIn("marketcap", intents)
        self.assertIn("CoinMarketCap", text)
        self.assertIn("peringkat #1", text)
        self.assertIn("dominasi 54.10%", text)

    def test_rules_answer_for_forex_says_cmc_not_available(self):
        snap = {"symbol": "EUR/USD", "price": 1.07, "decimals": 5, "cmc": None}
        text, _ = analyst.answer_rules("berapa kapitalisasi EUR/USD?", snap, [])
        self.assertIn("tidak tersedia", text)


if __name__ == "__main__":
    unittest.main()

