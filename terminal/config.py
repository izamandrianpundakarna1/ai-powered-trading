"""Symbol registry and timeframe mapping for the terminal."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Symbol:
    key: str            # display key, e.g. "BTC/USDT"
    slug: str           # short id used in URLs
    kind: str           # "crypto" or "fx"
    provider: str       # "binance" or "yahoo"
    binance_symbol: str
    yahoo_symbol: str
    decimals: int
    pip_size: float
    news_query: str
    group: str          # heading the pair sits under in the watchlist


def _fx(base, quote):
    """A forex pair backed by Yahoo Finance; JPY quotes carry 3 decimals."""
    return Symbol(
        key="%s/%s" % (base, quote),
        slug="%s%s" % (base.lower(), quote.lower()),
        kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="%s%s=X" % (base, quote),
        decimals=3 if quote == "JPY" else 5,
        pip_size=0.01 if quote == "JPY" else 0.0001,
        news_query="%s %s forex" % (base, quote),
        group="Forex",
    )


# The 27 FX pairs from the user's broker quote list, alphabetical like the app.
# GOLD (XAU/USD) is deliberately absent: the user asked to skip XAUUSD.
_FX_PAIRS = [
    ("AUD", "CAD"), ("AUD", "CHF"), ("AUD", "JPY"), ("AUD", "NZD"), ("AUD", "USD"),
    ("CAD", "CHF"), ("CAD", "JPY"), ("CHF", "JPY"),
    ("EUR", "AUD"), ("EUR", "CHF"), ("EUR", "GBP"), ("EUR", "JPY"), ("EUR", "NZD"), ("EUR", "USD"),
    ("GBP", "AUD"), ("GBP", "CAD"), ("GBP", "CHF"), ("GBP", "JPY"), ("GBP", "NZD"), ("GBP", "USD"),
    ("NZD", "CAD"), ("NZD", "CHF"), ("NZD", "JPY"), ("NZD", "USD"),
    ("USD", "CAD"), ("USD", "CHF"), ("USD", "JPY"),
]

SYMBOLS = {
    "BTC/USDT": Symbol(
        key="BTC/USDT", slug="btc", kind="crypto", provider="binance",
        binance_symbol="BTCUSDT", yahoo_symbol="BTC-USD",
        decimals=2, pip_size=1.0, news_query="bitcoin", group="Crypto",
    ),
}
SYMBOLS.update({s.key: s for s in (_fx(b, q) for b, q in _FX_PAIRS)})

GROUP_ORDER = ["Crypto", "Forex"]

TIMEFRAMES = {
    "15m": {"label": "15m", "binance_interval": "15m", "binance_limit": 300,
            "yahoo_interval": "15m", "yahoo_range": "60d", "resample_hours": None},
    "1h":  {"label": "1H",  "binance_interval": "1h",  "binance_limit": 300,
            "yahoo_interval": "1h",  "yahoo_range": "90d", "resample_hours": None},
    "4h":  {"label": "4H",  "binance_interval": "4h",  "binance_limit": 300,
            "yahoo_interval": "1h",  "yahoo_range": "180d", "resample_hours": 4},
    "1d":  {"label": "1D",  "binance_interval": "1d",  "binance_limit": 300,
            "yahoo_interval": "1d",  "yahoo_range": "2y",  "resample_hours": None},
}

CANDLE_WINDOW = 220  # bars shown on the chart / used for signals
DISCLAIMER = (
    "Sinyal ini hasil olahan data publik, bukan nasihat keuangan. "
    "Selalu cek ulang dan pakai manajemen risiko."
)
