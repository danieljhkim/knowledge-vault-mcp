from pathlib import Path

import pytest
from pydantic import BaseModel

from server.errors import InvalidInputError
from server.main import LocalAdminMCP, create_server
from server.schemas import SideEffects


class InModel(BaseModel):
    name: str


class OutModel(BaseModel):
    greeting: str


def test_create_server() -> None:
    server = create_server()
    assert server.name == "note-vault-mcp"


def test_create_server_does_not_create_missing_vault(tmp_path: Path) -> None:
    missing = tmp_path / "missing-vault"
    config = tmp_path / "config.yaml"
    config.write_text(
        f"vault:\n  root_path: {missing}\n",
        encoding="utf-8",
    )

    with pytest.raises(InvalidInputError, match="vault root not found"):
        create_server(config_path=config, audit_db_path=tmp_path / "audit.sqlite3")

    assert not missing.exists()


def test_register_and_invoke_tool() -> None:
    server = LocalAdminMCP()

    def handler(req: InModel, _ctx: dict | None) -> OutModel:
        return OutModel(greeting=f"hello {req.name}")

    server.register_tool(
        name="hello",
        description="Greet the caller",
        side_effects=SideEffects.NONE,
        input_model=InModel,
        output_model=OutModel,
        handler=handler,
    )

    result = server.invoke_tool("hello", {"name": "world"})
    assert result["greeting"] == "hello world"
    assert "_meta" in result


def test_tool_discovery_exposes_contract() -> None:
    server = LocalAdminMCP()
    server.register_tool(
        name="hello",
        description="Greet the caller",
        side_effects=SideEffects.NONE,
        input_model=InModel,
        output_model=OutModel,
        handler=lambda req, _ctx: OutModel(greeting=req.name),
    )

    tools = server.list_tools()
    assert len(tools) == 1
    assert tools[0]["name"] == "hello"
    assert tools[0]["side_effects"] == "none"
