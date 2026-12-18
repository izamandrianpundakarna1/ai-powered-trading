"""Daily ECB reference rates from Frankfurter, used when intraday FX is unavailable."""

from . import ProviderError, http_json

URL = "https://api.frankfurter.dev/v1/latest"


def usd_quotes():
    """Return {pair: rate} for the pairs the terminal tracks (ECB daily reference)."""
    data = http_json(URL, {"base": "EUR", "symbols": "USD,GBP,JPY,CHF,CAD,AUD,NZD"}, timeout=12)
    r = data.get("rates") or {}
    try:
        return {
            "EUR/USD": r["USD"],
            "GBP/USD": r["USD"] / r["GBP"],
            "USD/JPY": r["JPY"] / r["USD"],
            "USD/CHF": r["CHF"] / r["USD"],
            "USD/CAD": r["CAD"] / r["USD"],
            "AUD/USD": r["USD"] / r["AUD"],
            "NZD/USD": r["USD"] / r["NZD"],
            "EUR/GBP": r["GBP"],
            "EUR/JPY": r["JPY"],
            "GBP/JPY": r["JPY"] / r["GBP"],
            "AUD/JPY": r["JPY"] / r["AUD"],
            "date": data.get("date"),
        }
    except (KeyError, ZeroDivisionError) as exc:
        raise ProviderError("frankfurter: rates tidak lengkap") from exc
