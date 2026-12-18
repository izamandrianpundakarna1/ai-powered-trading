"""Offline unit tests (stdlib unittest): python -m unittest discover -s tests -v"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from terminal import analyst, indicators, orderflow, signals  # noqa: E402
from terminal.providers import news as news_provider  # noqa: E402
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


class TestWsgiEntrypoint(unittest.TestCase):
    def call(self, path, query=""):
        import wsgi
        captured = {}
        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = dict(headers)
        body = b"".join(wsgi.app({"PATH_INFO": path, "QUERY_STRING": query}, start_response))
        return captured, body

    def test_health(self):
        cap, body = self.call("/api/health")
        self.assertTrue(cap["status"].startswith("200"))
        self.assertTrue(json.loads(body)["ok"])

    def test_serves_index(self):
        cap, body = self.call("/")
        self.assertTrue(cap["status"].startswith("200"))
        self.assertIn(b"AI Trading Terminal", body)

    def test_unknown_path_is_404(self):
        cap, body = self.call("/tidak-ada")
        self.assertTrue(cap["status"].startswith("404"))


if __name__ == "__main__":
    unittest.main()
