"""GET /api/snapshot — Vercel serverless function."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from terminal.vercel_api import ApiHandler as handler  # noqa: E402,F401
