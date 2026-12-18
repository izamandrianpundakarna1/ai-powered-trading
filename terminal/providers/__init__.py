"""Data providers. Each raises ProviderError with a human readable reason."""

import json
import urllib.parse
import urllib.request


class ProviderError(Exception):
    pass


USER_AGENT = "Mozilla/5.0 (ai-trading-terminal/0.1)"


def http_json(url, params=None, timeout=15):
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as exc:  # URLError, timeout, HTTPError, socket errors
        raise ProviderError(str(exc)) from exc
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ProviderError("respons bukan JSON: " + raw[:120]) from exc


def http_text(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise ProviderError(str(exc)) from exc
