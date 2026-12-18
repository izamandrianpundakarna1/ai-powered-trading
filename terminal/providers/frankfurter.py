"""Daily ECB reference rates from Frankfurter, used when intraday FX is unavailable."""

from . import ProviderError, http_json

URL = "https://api.frankfurter.dev/v1/latest"


def usd_quotes():
    """Return {pair: rate} for the pairs the terminal tracks."""
    data = http_json(URL, {"base": "EUR", "symbols": "USD,GBP,JPY,CHF,AUD"}, timeout=12)
    r = data.get("rates") or {}
    try:
        return {
            "EUR/USD": r["USD"],
            "GBP/USD": r["USD"] / r["GBP"],
            "USD/JPY": r["JPY"] / r["USD"],
            "AUD/USD": r["USD"] / r["AUD"],
            "USD/CHF": r["CHF"] / r["USD"],
            "date": data.get("date"),
        }
    except (KeyError, ZeroDivisionError) as exc:
        raise ProviderError("frankfurter: rates tidak lengkap") from exc
