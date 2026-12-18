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


SYMBOLS = {
    # --- Crypto (Binance spot public mirror) ---------------------------------
    "BTC/USDT": Symbol(
        key="BTC/USDT", slug="btc", kind="crypto", provider="binance",
        binance_symbol="BTCUSDT", yahoo_symbol="BTC-USD",
        decimals=2, pip_size=1.0, news_query="bitcoin", group="Crypto",
    ),
    "ETH/USDT": Symbol(
        key="ETH/USDT", slug="eth", kind="crypto", provider="binance",
        binance_symbol="ETHUSDT", yahoo_symbol="ETH-USD",
        decimals=2, pip_size=1.0, news_query="ethereum", group="Crypto",
    ),
    "SOL/USDT": Symbol(
        key="SOL/USDT", slug="sol", kind="crypto", provider="binance",
        binance_symbol="SOLUSDT", yahoo_symbol="SOL-USD",
        decimals=2, pip_size=1.0, news_query="solana", group="Crypto",
    ),
    "BNB/USDT": Symbol(
        key="BNB/USDT", slug="bnb", kind="crypto", provider="binance",
        binance_symbol="BNBUSDT", yahoo_symbol="BNB-USD",
        decimals=2, pip_size=1.0, news_query="binance coin bnb", group="Crypto",
    ),
    # --- Forex majors (Yahoo Finance) ----------------------------------------
    "EUR/USD": Symbol(
        key="EUR/USD", slug="eurusd", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="EURUSD=X",
        decimals=5, pip_size=0.0001, news_query="EUR USD forex euro dollar", group="Forex majors",
    ),
    "GBP/USD": Symbol(
        key="GBP/USD", slug="gbpusd", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="GBPUSD=X",
        decimals=5, pip_size=0.0001, news_query="GBP USD pound sterling forex", group="Forex majors",
    ),
    "USD/JPY": Symbol(
        key="USD/JPY", slug="usdjpy", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="USDJPY=X",
        decimals=3, pip_size=0.01, news_query="USD JPY yen forex dollar", group="Forex majors",
    ),
    "USD/CHF": Symbol(
        key="USD/CHF", slug="usdchf", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="USDCHF=X",
        decimals=5, pip_size=0.0001, news_query="USD CHF swiss franc forex", group="Forex majors",
    ),
    "USD/CAD": Symbol(
        key="USD/CAD", slug="usdcad", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="USDCAD=X",
        decimals=5, pip_size=0.0001, news_query="USD CAD canadian dollar forex", group="Forex majors",
    ),
    "AUD/USD": Symbol(
        key="AUD/USD", slug="audusd", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="AUDUSD=X",
        decimals=5, pip_size=0.0001, news_query="AUD USD aussie forex", group="Forex majors",
    ),
    "NZD/USD": Symbol(
        key="NZD/USD", slug="nzdusd", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="NZDUSD=X",
        decimals=5, pip_size=0.0001, news_query="NZD USD new zealand dollar forex", group="Forex majors",
    ),
    # --- Forex crosses (Yahoo Finance) ---------------------------------------
    "EUR/GBP": Symbol(
        key="EUR/GBP", slug="eurgbp", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="EURGBP=X",
        decimals=5, pip_size=0.0001, news_query="EUR GBP euro pound forex", group="Forex crosses",
    ),
    "EUR/JPY": Symbol(
        key="EUR/JPY", slug="eurjpy", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="EURJPY=X",
        decimals=3, pip_size=0.01, news_query="EUR JPY euro yen forex", group="Forex crosses",
    ),
    "GBP/JPY": Symbol(
        key="GBP/JPY", slug="gbpjpy", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="GBPJPY=X",
        decimals=3, pip_size=0.01, news_query="GBP JPY pound yen forex", group="Forex crosses",
    ),
    "AUD/JPY": Symbol(
        key="AUD/JPY", slug="audjpy", kind="fx", provider="yahoo",
        binance_symbol="", yahoo_symbol="AUDJPY=X",
        decimals=3, pip_size=0.01, news_query="AUD JPY aussie yen forex", group="Forex crosses",
    ),
}

GROUP_ORDER = ["Crypto", "Forex majors", "Forex crosses"]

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
