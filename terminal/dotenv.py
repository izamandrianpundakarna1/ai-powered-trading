"""Minimal .env loader (stdlib only).

The terminal advertises "copy .env.example to .env", so the process has to read
that file itself: plain `os.environ` does not see it. Real environment variables
always win, which keeps Vercel settings safe from a stray local file.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PATH = os.path.join(ROOT, ".env")


def parse(text):
    """KEY=VALUE pairs from .env text. Comments, `export`, and quotes are handled."""
    pairs = {}
    for raw in text.splitlines():
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, _, value = line.partition("=")
        name = name.strip()
        if not name:
            continue
        value = value.strip()
        if value[:1] in ("'", '"'):
            quote = value[0]
            end = value.find(quote, 1)
            value = value[1:end] if end != -1 else value[1:]
        else:
            hash_at = value.find(" #")
            if hash_at != -1:
                value = value[:hash_at].rstrip()
        pairs[name] = value
    return pairs


def load(path=None, override=False):
    """Apply a .env file to os.environ. Returns the names that were set."""
    path = path or DEFAULT_PATH
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            pairs = parse(fh.read())
    except OSError:
        return []
    applied = []
    for name, value in pairs.items():
        if not override and name in os.environ:
            continue
        os.environ[name] = value
        applied.append(name)
    return applied
