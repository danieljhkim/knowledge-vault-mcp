from pathlib import Path

from pydantic import BaseModel, ConfigDict

from server.logging import AuditLogger
from server.main import LocalAdminMCP
from server.schemas import SideEffects


class InModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str


class OutModel(BaseModel):
    ok: bool


def test_audit_log_records_success_and_redaction(tmp_path: Path) -> None:
    logger = AuditLogger(tmp_path / "audit.sqlite3")
    server = LocalAdminMCP(audit_logger=logger)

    server.register_tool(
        name="redaction_test",
        description="test tool",
        side_effects=SideEffects.NONE,
        input_model=InModel,
        output_model=OutModel,
        handler=lambda _req, _ctx: OutModel(ok=True),
    )

    result = server.invoke_tool(
        "redaction_test", {"token": "abc"}, {"agent_id": "agent-1"}
    )
    assert result["ok"] is True

    rows = logger.fetch_all()
    assert len(rows) == 1
    assert rows[0]["tool_name"] == "redaction_test"
    assert rows[0]["agent_id"] == "agent-1"
    assert rows[0]["redacted_input"]["token"] == "[REDACTED]"
    assert rows[0]["result"] == "success"


def test_audit_log_records_errors(tmp_path: Path) -> None:
    logger = AuditLogger(tmp_path / "audit.sqlite3")
    server = LocalAdminMCP(audit_logger=logger)

    server.register_tool(
        name="err",
        description="error tool",
        side_effects=SideEffects.NONE,
        input_model=InModel,
        output_model=OutModel,
        handler=lambda _req, _ctx: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result = server.invoke_tool("err", {"token": "abc"})
    assert result["error"]["type"] == "internal_error"

    rows = logger.fetch_all()
    assert len(rows) == 1
    assert rows[0]["result"] == "error"
