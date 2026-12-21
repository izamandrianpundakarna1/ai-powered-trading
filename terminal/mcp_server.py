"""MCP server (stdio, JSON-RPC 2.0) so Claude/ChatGPT can use the terminal as tools.

Run:  python -m terminal.mcp_server
Tools: market_snapshot, analyze, latest_news, ask_terminal
"""

import json
import sys
import traceback

from . import analyst, dotenv, service
from .config import SYMBOLS, TIMEFRAMES

dotenv.load()  # stdio server started by a client may have no shell env; .env fills the LLM chain

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "ai-trading-terminal", "version": "0.1.0"}

TOOLS = [
    {
        "name": "market_snapshot",
        "description": "Snapshot pasar untuk satu simbol: harga, candle, indikator, order flow, dan sinyal deterministik.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "enum": list(SYMBOLS), "default": "BTC/USDT"},
                "timeframe": {"type": "string", "enum": list(TIMEFRAMES), "default": "1h"},
            },
        },
    },
    {
        "name": "analyze",
        "description": "Sinyal AI (deterministik) untuk satu simbol: bias, skor, level entry/stop/TP, alasan, dan peringatan risiko.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "enum": list(SYMBOLS), "default": "BTC/USDT"},
                "timeframe": {"type": "string", "enum": list(TIMEFRAMES), "default": "1h"},
            },
        },
    },
    {
        "name": "latest_news",
        "description": "Headline berita terbaru untuk simbol atau kata kunci bebas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "enum": list(SYMBOLS)},
                "query": {"type": "string", "description": "Kata kunci bebas bila symbol tidak diisi"},
            },
        },
    },
    {
        "name": "ask_terminal",
        "description": "Tanya terminal tentang kondisi pasar satu simbol. Jawaban memakai angka dari snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "symbol": {"type": "string", "enum": list(SYMBOLS), "default": "BTC/USDT"},
                "timeframe": {"type": "string", "enum": list(TIMEFRAMES), "default": "1h"},
            },
            "required": ["question"],
        },
    },
]


def _compact_snapshot(snap):
    return {
        "symbol": snap["symbol"], "timeframe": snap["timeframe"], "source": snap["source"],
        "notice": snap.get("notice"), "updated_at": snap["updated_at"], "last_candle_at": snap["last_candle_at"],
        "price": snap["price"], "change_24h_pct": snap["change_24h_pct"],
        "indicators": snap["indicators"], "structure": snap["structure"],
        "orderflow": snap["orderflow"], "signal": snap["signal"],
    }


def call_tool(name, args):
    args = args or {}
    if name == "market_snapshot":
        snap = service.get_snapshot(args.get("symbol", "BTC/USDT"), args.get("timeframe", "1h"))
        return _compact_snapshot(snap)
    if name == "analyze":
        snap = service.get_snapshot(args.get("symbol", "BTC/USDT"), args.get("timeframe", "1h"))
        return snap.get("signal") or {"note": "data belum cukup untuk sinyal"}
    if name == "latest_news":
        if args.get("symbol"):
            return {"symbol": args["symbol"], "news": service.get_news(args["symbol"])}
        if args.get("query"):
            return {"query": args["query"], "news": service.search_news(args["query"])}
        return {"error": "isi symbol atau query"}
    if name == "ask_terminal":
        snap = service.get_snapshot(args.get("symbol", "BTC/USDT"), args.get("timeframe", "1h"))
        return analyst.answer(args.get("question", ""), snap, service.get_news(args.get("symbol", "BTC/USDT")))
    raise KeyError("tool tidak dikenal: %s" % name)


def handle(req):
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "notifications/initialized":
        return None
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        try:
            payload = call_tool(name, params.get("arguments"))
            result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}], "isError": False}
        except Exception as exc:  # noqa: BLE001 - surface tool failures to the client
            result = {"content": [{"type": "text", "text": "error: %s" % exc}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method tidak dikenal: %s" % method}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        try:
            resp = handle(req)
        except Exception:  # noqa: BLE001 - keep the stdio loop alive
            traceback.print_exc(file=sys.stderr)
            resp = {"jsonrpc": "2.0", "id": req.get("id"), "error": {"code": -32603, "message": "internal error"}}
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
