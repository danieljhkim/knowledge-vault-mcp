from pydantic import BaseModel, ConfigDict

from server.errors import InvalidInputError, PermissionDeniedError, normalize_error
from server.main import LocalAdminMCP
from server.schemas import SideEffects


class InModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int


class OutModel(BaseModel):
    ok: bool


def test_normalize_error_known_type() -> None:
    out = normalize_error(PermissionDeniedError("denied"))
    assert out == {"error": {"type": "permission_denied", "message": "denied"}}


def test_normalize_error_unknown_type_maps_internal() -> None:
    out = normalize_error(RuntimeError("x"))
    assert out == {
        "error": {"type": "internal_error", "message": "internal server error"}
    }


def test_deterministic_invalid_input_envelope() -> None:
    server = LocalAdminMCP()
    server.register_tool(
        name="requires_count",
        description="count tool",
        side_effects=SideEffects.NONE,
        input_model=InModel,
        output_model=OutModel,
        handler=lambda _req, _ctx: OutModel(ok=True),
    )

    first = server.invoke_tool("requires_count", {"count": "abc"})
    second = server.invoke_tool("requires_count", {"count": "abc"})

    assert first["error"]["type"] == "invalid_input"
    assert first == second


def test_unknown_tool_returns_invalid_input() -> None:
    server = LocalAdminMCP()
    out = server.invoke_tool("missing")
    assert out == {
        "error": {"type": "invalid_input", "message": "unknown tool: missing"}
    }


def test_network_side_effect_blocked_by_policy() -> None:
    server = LocalAdminMCP()
    server.register_tool(
        name="networked",
        description="network tool",
        side_effects=SideEffects.EXTERNAL_NETWORK_CALL,
        input_model=InModel,
        output_model=OutModel,
        handler=lambda _req, _ctx: OutModel(ok=True),
    )

    out = server.invoke_tool("networked", {"count": 1})
    assert out["error"]["type"] == "permission_denied"
