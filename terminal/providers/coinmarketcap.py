"""CoinMarketCap market data without an API key.

Uses the public data-api endpoint behind coinmarketcap.com/currencies/<slug>/
(the same JSON the coin page renders). It is undocumented and can change, so
every field is optional and callers must treat failures as "no data": the
snapshot keeps working with `cmc: null` and the signal engine never reads it.
Display enrichment only: market cap, dominance, rank, 24h volume.
"""

from . import ProviderError, http_json

BASE = "https://api.coinmarketcap.com/data-api/v3"

# watchlist key -> coinmarketcap slug (only Bitcoin is a coin here; the rest are FX)
SLUGS = {"BTC/USDT": "bitcoin"}


def slug_for(symbol_key):
    return SLUGS.get(symbol_key)


def _num(v):
    return float(v) if isinstance(v, (int, float)) else None


def parse(detail):
    """Raw detail JSON -> flat dict; anything missing becomes None, never a crash."""
    data = (detail or {}).get("data") or {}
    st = data.get("statistics") or {}
    rank = st.get("rank")
    return {
        "source": "coinmarketcap",
        "slug": data.get("slug"),
        "price": _num(st.get("price")),
        "change_1h_pct": _num(st.get("priceChangePercentage1h")),
        "change_24h_pct": _num(st.get("priceChangePercentage24h")),
        "change_7d_pct": _num(st.get("priceChangePercentage7d")),
        "market_cap": _num(st.get("marketCap")),
        "volume_24h": _num(st.get("volume24h")),
        "dominance_pct": _num(st.get("marketCapDominance")),
        "rank": int(rank) if isinstance(rank, (int, float)) else None,
        "circulating_supply": _num(st.get("circulatingSupply")),
        "max_supply": _num(st.get("maxSupply")),
        "high_24h": _num(st.get("high24h")),
        "low_24h": _num(st.get("low24h")),
    }


def stats(symbol_key):
    slug = slug_for(symbol_key)
    if not slug:
        raise ProviderError("CoinMarketCap tidak punya slug untuk %s" % symbol_key)
    raw = http_json(BASE + "/cryptocurrency/detail", {"slug": slug})
    out = parse(raw)
    if out["price"] is None:
        raise ProviderError("CoinMarketCap: harga kosong untuk %s" % slug)
    return out
