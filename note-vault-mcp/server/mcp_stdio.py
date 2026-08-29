"""Standards-compliant MCP stdio entrypoint backed by the official SDK."""

from __future__ import annotations

import argparse
import json
from typing import Any

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .main import LocalAdminMCP, create_server
from .schemas import SideEffects

_SERVER_INSTRUCTIONS = (
    "Operate only on the configured structured vault using vault-relative paths. "
    "Read relevant notes before modifying them. Journal, decision, template, and "
    "archive policies are enforced by the server; treat tool errors as failed writes."
)
_DESTRUCTIVE_TOOLS = {"archive_note", "resolve_inbox"}


def create_protocol_server(local: LocalAdminMCP) -> Server:
    """Bridge the deterministic local registry onto the MCP SDK lifecycle."""
    protocol = Server(
        name=local.name,
        version=local.version,
        instructions=_SERVER_INSTRUCTIONS,
    )

    @protocol.list_tools()
    async def list_tools() -> list[types.Tool]:
        tools: list[types.Tool] = []
        for item in local.list_tools():
            side_effects = SideEffects(item["side_effects"])
            read_only = side_effects in {SideEffects.NONE, SideEffects.READ_ONLY}
            tools.append(
                types.Tool(
                    name=str(item["name"]),
                    description=str(item["description"]),
                    inputSchema=dict(item["input_schema"]),
                    outputSchema=dict(item["output_schema"]),
                    annotations=types.ToolAnnotations(
                        readOnlyHint=read_only,
                        destructiveHint=str(item["name"]) in _DESTRUCTIVE_TOOLS,
                        idempotentHint=read_only,
                        openWorldHint=(
                            side_effects == SideEffects.EXTERNAL_NETWORK_CALL
                        ),
                    ),
                )
            )
        return tools

    @protocol.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        result = local.invoke_tool(name, arguments, context=None)
        metadata = result.pop("_meta", None)
        is_error = "error" in result
        return types.CallToolResult(
            content=[
                types.TextContent(type="text", text=json.dumps(result, sort_keys=True))
            ],
            structuredContent=None if is_error else result,
            isError=is_error,
            _meta=metadata if isinstance(metadata, dict) else None,
        )

    return protocol


async def _serve(config_path: str | None, audit_db_path: str) -> None:
    local = create_server(config_path=config_path, audit_db_path=audit_db_path)
    protocol = create_protocol_server(local)
    async with stdio_server() as (read_stream, write_stream):
        await protocol.run(
            read_stream,
            write_stream,
            protocol.create_initialization_options(),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="note-vault-mcp", add_help=True)
    parser.add_argument(
        "--config",
        dest="config_path",
        default=None,
        help="Path to config YAML (defaults to the bundled config/config.yaml).",
    )
    parser.add_argument(
        "--audit-db",
        dest="audit_db_path",
        default="logs/audit.sqlite3",
        help="Path to audit sqlite db (default: logs/audit.sqlite3).",
    )
    args = parser.parse_args(argv)

    anyio.run(_serve, args.config_path, args.audit_db_path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
