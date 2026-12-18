"""Daily ECB reference rates from Frankfurter, used when intraday FX is unavailable.

Every FX pair in the registry is derived from one EUR-based table, so adding a
pair there is enough for the fallback to cover it.
"""

from . import ProviderError, http_json

URL = "https://api.frankfurter.dev/v1/latest"


def _fx_currencies():
    from ..config import SYMBOLS

    currencies = set()
    for sym in SYMBOLS.values():
        if sym.kind != "fx":
            continue
        base, quote = sym.key.split("/")
        currencies.update((base, quote))
    currencies.discard("EUR")
    return sorted(currencies)


def usd_quotes():
    """Return {pair: rate} for every fx pair in the registry (ECB daily reference)."""
    from ..config import SYMBOLS

    data = http_json(URL, {"base": "EUR", "symbols": ",".join(_fx_currencies())}, timeout=12)
    rates = {"EUR": 1.0}
    rates.update(data.get("rates") or {})
    out = {}
    for sym in SYMBOLS.values():
        if sym.kind != "fx":
            continue
        base, quote = sym.key.split("/")
        try:
            out[sym.key] = rates[quote] / rates[base]
        except (KeyError, ZeroDivisionError) as exc:
            raise ProviderError("frankfurter: kurs %s tidak lengkap" % sym.key) from exc
    out["date"] = data.get("date")
    return out
