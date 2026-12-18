"""Order flow from Binance public depth + aggregated trades.

Two readings:
  * book imbalance  - resting bid vs ask liquidity in the top N levels
  * taker delta     - aggressive buys vs aggressive sells over recent trades
Both are normalised to [-1, 1]; no claim is made that either predicts price.
"""

LARGE_TRADE_USD = 50_000.0


def book_imbalance(depth):
    bids = depth.get("bids") or []
    asks = depth.get("asks") or []
    bid_notional = sum(p * q for p, q in bids)
    ask_notional = sum(p * q for p, q in asks)
    total = bid_notional + ask_notional
    if total <= 0:
        return {"bid_usd": bid_notional, "ask_usd": ask_notional, "imbalance": 0.0}
    return {
        "bid_usd": round(bid_notional, 2),
        "ask_usd": round(ask_notional, 2),
        "imbalance": (bid_notional - ask_notional) / total,
    }


def taker_delta(trades):
    buy_usd = sell_usd = 0.0
    large_buy = large_sell = 0
    first_ts = min((t["t"] for t in trades), default=0)
    last_ts = max((t["t"] for t in trades), default=0)
    for t in trades:
        notional = t["p"] * t["q"]
        if t["buyer_maker"]:
            sell_usd += notional
            if notional >= LARGE_TRADE_USD:
                large_sell += 1
        else:
            buy_usd += notional
            if notional >= LARGE_TRADE_USD:
                large_buy += 1
    total = buy_usd + sell_usd
    return {
        "buy_usd": round(buy_usd, 2),
        "sell_usd": round(sell_usd, 2),
        "delta": (buy_usd - sell_usd) / total if total else 0.0,
        "large_buy": large_buy,
        "large_sell": large_sell,
        "trades": len(trades),
        "window_sec": max(0, last_ts - first_ts),
    }


def summarize(depth, trades):
    book = book_imbalance(depth)
    flow = taker_delta(trades)
    return {
        "book": book,
        "taker": flow,
        "book_imbalance": round(book["imbalance"], 4),
        "taker_delta": round(flow["delta"], 4),
    }
