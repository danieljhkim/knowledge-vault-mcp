"""MCP stdio server entrypoint.

This implements a minimal MCP-compatible JSON-RPC 2.0 loop over stdio using
LSP-style Content-Length framing. It exposes the canonical tool surface from
LocalAdminMCP (see server/main.py).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from typing import Any, Literal

from .main import create_server


@dataclass(frozen=True)
class _RpcRequest:
    id: object | None
    method: str
    params: dict[str, Any]
    jsonrpc: str = "2.0"


@dataclass(frozen=True)
class _ReadMessageResult:
    status: Literal["ok", "invalid", "eof"]
    message: dict[str, Any] | None = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="note-vault-mcp", add_help=True)
    parser.add_argument(
        "--config",
        dest="config_path",
        default=None,
        help="Path to config YAML (defaults to config/config.yaml).",
    )
    parser.add_argument(
        "--audit-db",
        dest="audit_db_path",
        default="logs/audit.sqlite3",
        help="Path to audit sqlite db (default: logs/audit.sqlite3).",
    )
    args = parser.parse_args(argv)

    server = create_server(
        config_path=args.config_path, audit_db_path=args.audit_db_path
    )

    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        read_result = _read_message(stdin)
        if read_result.status == "eof":
            return 0
        if read_result.status == "invalid":
            continue
        message = read_result.message
        if message is None:
            continue

        req = _parse_request(message)
        if req is None:
            # Notification or invalid message; ignore to stay deterministic.
            continue

        try:
            if req.method == "initialize":
                result: dict[str, Any] = {
                    "protocolVersion": req.params.get("protocolVersion", "2.0"),
                    "serverInfo": {"name": server.name, "version": server.version},
                    "capabilities": {"tools": {}},
                }
                _write_response(stdout, req.id, result)
                continue

            if req.method == "tools/list":
                tools = []
                for item in server.list_tools():
                    tools.append(
                        {
                            "name": item["name"],
                            "description": item["description"],
                            "inputSchema": item["input_schema"],
                        }
                    )
                _write_response(stdout, req.id, {"tools": tools})
                continue

            if req.method == "tools/call":
                name = req.params.get("name")
                arguments = req.params.get("arguments", {})
                if not isinstance(name, str):
                    _write_response(stdout, req.id, _tool_error("invalid tool name"))
                    continue
                if not isinstance(arguments, dict):
                    _write_response(
                        stdout, req.id, _tool_error("arguments must be an object")
                    )
                    continue

                out = server.invoke_tool(name, arguments, context=None)
                is_error = isinstance(out, dict) and "error" in out
                payload = json.dumps(out, sort_keys=True)
                _write_response(
                    stdout,
                    req.id,
                    {
                        "content": [{"type": "text", "text": payload}],
                        "isError": bool(is_error),
                    },
                )
                continue

            _write_response(
                stdout,
                req.id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(
                                {"error": f"unsupported method: {req.method}"}
                            ),
                        }
                    ],
                    "isError": True,
                },
            )
        except Exception:
            # Never leak internal exception details across the protocol boundary.
            _write_response(
                stdout,
                req.id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps({"error": "internal server error"}),
                        }
                    ],
                    "isError": True,
                },
            )


def _tool_error(message: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps({"error": message})}],
        "isError": True,
    }


def _parse_request(message: dict[str, Any]) -> _RpcRequest | None:
    if not isinstance(message, dict):
        return None
    if message.get("jsonrpc") != "2.0":
        return None
    method = message.get("method")
    if not isinstance(method, str):
        return None

    # Notifications have no id.
    req_id = message.get("id")
    if req_id is None and "id" not in message:
        return None

    params = message.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return None

    return _RpcRequest(id=req_id, method=method, params=params)


def _read_message(stream) -> _ReadMessageResult:
    content_length = None
    while True:
        line = stream.readline()
        if not line:
            return _ReadMessageResult(status="eof")
        if line in (b"\n", b"\r\n"):
            break
        if b":" not in line:
            continue
        key, value = line.split(b":", 1)
        if key.strip().lower() == b"content-length":
            try:
                content_length = int(value.strip())
            except ValueError:
                content_length = None

    if content_length is None or content_length < 0:
        return _ReadMessageResult(status="invalid")

    raw = stream.read(content_length)
    if not raw:
        return _ReadMessageResult(status="eof")
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError:
        return _ReadMessageResult(status="invalid")
    try:
        obj = json.loads(decoded)
    except json.JSONDecodeError:
        return _ReadMessageResult(status="invalid")
    if not isinstance(obj, dict):
        return _ReadMessageResult(status="invalid")
    return _ReadMessageResult(status="ok", message=obj)


def _write_response(stream, req_id: object | None, result: dict[str, Any]) -> None:
    envelope = {"jsonrpc": "2.0", "id": req_id, "result": result}
    payload = json.dumps(envelope, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )
    header = f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
    stream.write(header)
    stream.write(payload)
    stream.flush()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
