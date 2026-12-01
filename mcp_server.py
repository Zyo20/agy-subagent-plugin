#!/usr/bin/env python3
"""Zero-dependency stdio MCP server exposing ``agy_run`` and ``agy_models`` for Claude Code."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Allow running directly as `python3 /path/to/mcp_server.py`.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from runner import AGY_MODELS_SCHEMA, AGY_RUN_SCHEMA, list_agy_models, run_agy_task  # noqa: E402

_SERVER_INFO = {"name": "agy-subagent", "version": "1.0.0"}
_DEFAULT_PROTOCOL_VERSION = "2024-11-05"


def _mcp_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": AGY_RUN_SCHEMA["name"],
            "description": AGY_RUN_SCHEMA["description"],
            "inputSchema": AGY_RUN_SCHEMA["parameters"],
        },
        {
            "name": AGY_MODELS_SCHEMA["name"],
            "description": AGY_MODELS_SCHEMA["description"],
            "inputSchema": AGY_MODELS_SCHEMA["parameters"],
            "annotations": {"readOnlyHint": True},
        },
    ]


def handle_rpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP request and return a response dict (or None for notifications)."""
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if not isinstance(method, str):
        if msg_id is None:
            return None
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32600, "message": "Invalid Request"}}

    # Notifications have no id and expect no reply.
    if msg_id is None:
        return None

    if method == "initialize":
        proto = str(params.get("protocolVersion") or _DEFAULT_PROTOCOL_VERSION)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": proto,
                "capabilities": {"tools": {}},
                "serverInfo": _SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _mcp_tools()}}

    if method == "tools/call":
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if tool_name == "agy_models":
            payload = list_agy_models()
        elif tool_name == "agy_run":
            payload = run_agy_task(
                prompt=str(arguments.get("prompt") or ""),
                model=arguments.get("model"),
                cwd=arguments.get("cwd"),
                mode=str(arguments.get("mode") or "plan"),
                conversation_id=arguments.get("conversation_id"),
                add_dirs=arguments.get("add_dirs"),
                sandbox=bool(arguments.get("sandbox", False)),
                json_schema=arguments.get("json_schema"),
                timeout_seconds=int(arguments.get("timeout_seconds") or 300),
            )
        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": f"Unknown tool: {tool_name!r}"},
            }
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                "isError": not bool(payload.get("ok")),
            },
        }

    if method == "shutdown":
        return {"jsonrpc": "2.0", "id": msg_id, "result": None}

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    """Line-delimited JSON-RPC 2.0 stdio loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
        else:
            resp = handle_rpc_message(msg) if isinstance(msg, dict) else None
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
