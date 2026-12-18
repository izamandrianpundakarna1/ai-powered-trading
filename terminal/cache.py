"""Tiny in-process TTL cache to keep upstream API traffic polite."""

import threading
import time

_lock = threading.Lock()
_store = {}


def get(key):
    with _lock:
        item = _store.get(key)
        if not item:
            return None
        expires_at, value = item
        if expires_at < time.time():
            del _store[key]
            return None
        return value


def set(key, value, ttl):
    with _lock:
        _store[key] = (time.time() + ttl, value)
        # opportunistic cleanup so the dict cannot grow forever
        if len(_store) > 400:
            now = time.time()
            for k in [k for k, (exp, _) in _store.items() if exp < now]:
                del _store[k]


def get_or_set(key, ttl, producer):
    hit = get(key)
    if hit is not None:
        return hit
    value = producer()
    if value is not None:
        set(key, value, ttl)
    return value
