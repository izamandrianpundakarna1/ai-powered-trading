"""News headlines from public RSS feeds (Google News per topic, Cointelegraph for crypto)."""

import email.utils
import xml.etree.ElementTree as ET
import urllib.parse

from . import ProviderError, http_text

GOOGLE_NEWS = "https://news.google.com/rss/search"
COINTELEGRAPH = "https://cointelegraph.com/rss"


def _parse_items(xml_text, default_source):
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as exc:
        raise ProviderError("rss tidak valid: %s" % exc) from exc
    items = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        source = (item.findtext("source") or default_source or "").strip()
        if default_source == "Google News" and source.endswith(", Google News"):
            source = source[: -len(", Google News")]
        ts = 0
        if pub:
            try:
                ts = int(email.utils.parsedate_to_datetime(pub).timestamp())
            except Exception:
                ts = 0
        if title and link:
            items.append({"title": title, "link": link, "source": source or default_source, "ts": ts})
    return items


def google_news(query, limit=10):
    q = urllib.parse.quote_plus(query + " when:3d")
    url = "%s?q=%s&hl=en-US&gl=US&ceid=US:en" % (GOOGLE_NEWS, q)
    return _parse_items(http_text(url, timeout=15), "Google News")[:limit]


def cointelegraph(limit=6):
    return _parse_items(http_text(COINTELEGRAPH, timeout=15), "Cointelegraph")[:limit]


def _dedupe(items, limit):
    seen, out = set(), []
    for it in sorted(items, key=lambda x: x["ts"], reverse=True):
        key = it["title"].lower()[:90]
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
        if len(out) >= limit:
            break
    return out


def headlines(query, include_cointelegraph=False, limit=12):
    items = []
    errors = []
    sources = [("google", google_news)] if not include_cointelegraph else [("google", google_news), ("ct", cointelegraph)]
    for name, fn in sources:
        try:
            items.extend(fn() if name == "ct" else fn(query))
        except ProviderError as exc:
            errors.append(str(exc))
    if not items and errors:
        raise ProviderError("; ".join(errors))
    return _dedupe(items, limit)


def search(query, limit=12):
    return _dedupe(google_news(query), limit)
