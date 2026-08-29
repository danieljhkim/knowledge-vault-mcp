from __future__ import annotations

import shutil
import sys
from pathlib import Path

import anyio
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


def test_official_client_can_initialize_list_and_call(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[1]
    vault = tmp_path / "vault"
    shutil.copytree(project.parent / "vault", vault)
    config = tmp_path / "config.yaml"
    config.write_text(
        """server:
  name: note-vault-mcp
vault:
  root_path: vault
security:
  allow_network_calls: false
""",
        encoding="utf-8",
    )

    async def exercise_server() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "server.mcp_stdio",
                "--config",
                str(config),
                "--audit-db",
                str(tmp_path / "audit.sqlite3"),
            ],
            cwd=project,
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                initialized = await session.initialize()
                assert initialized.serverInfo.name == "note-vault-mcp"

                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                assert "read_note" in names
                assert "create_note" in names
                assert next(
                    tool for tool in tools.tools if tool.name == "read_note"
                ).annotations.readOnlyHint is True
                assert next(
                    tool for tool in tools.tools if tool.name == "create_note"
                ).annotations.readOnlyHint is False

                result = await session.call_tool("get_vault_manifest", {})
                assert result.isError is False
                assert result.structuredContent is not None
                assert result.structuredContent["manifest"]["version"] == "1.0"

                created = await session.call_tool(
                    "create_note",
                    {
                        "note_type": "note",
                        "title": "MCP Integration Probe",
                        "frontmatter": {},
                    },
                )
                assert created.isError is False
                assert created.structuredContent == {
                    "path": "11-Notes/mcp-integration-probe.md"
                }
                assert (vault / "11-Notes" / "mcp-integration-probe.md").is_file()

    anyio.run(exercise_server)
