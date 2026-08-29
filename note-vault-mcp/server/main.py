"""MCP server bootstrap and in-process tool registry."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import version as package_version
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, TypeAlias

from pydantic import BaseModel, ValidationError

from .config import AppConfig, SecurityConfig, ServerConfig, VaultConfig, load_config
from .errors import InvalidInputError, MCPError, normalize_error
from .logging import AuditLogger
from .permissions import assert_side_effect_allowed
from .schemas import SideEffects, ToolMetadata
from .tools.notes import NotesService, register_notes_tools

ToolHandler: TypeAlias = Callable[[BaseModel, dict[str, Any] | None], BaseModel]


@dataclass(slots=True)
class _RegisteredTool:
    metadata: ToolMetadata
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    handler: ToolHandler


class LocalAdminMCP:
    """Local tool registry backing MCP discovery and deterministic invocation."""

    def __init__(
        self,
        name: str = "note-vault-mcp",
        version: str | None = None,
        config: AppConfig | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.name = name
        self.version = version or _read_version()
        self.config = config or _default_config(name)
        self.audit_logger = audit_logger
        self._tools: dict[str, _RegisteredTool] = {}

    def register_tool(
        self,
        *,
        name: str,
        description: str,
        side_effects: SideEffects,
        input_model: type[BaseModel],
        output_model: type[BaseModel],
        handler: ToolHandler,
    ) -> None:
        metadata = ToolMetadata(
            name=name,
            description=description,
            side_effects=side_effects,
            input_schema=input_model.model_json_schema(),
            output_schema=output_model.model_json_schema(),
        )
        self._tools[name] = _RegisteredTool(
            metadata=metadata,
            input_model=input_model,
            output_model=output_model,
            handler=handler,
        )

    def list_tools(self) -> list[dict[str, object]]:
        return [tool.metadata.model_dump() for tool in self._tools.values()]

    def invoke_tool(
        self,
        name: str,
        payload: dict[str, object] | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, object]:
        incoming = payload or {}
        started = perf_counter()
        result_status = "error"

        try:
            if name not in self._tools:
                raise InvalidInputError(f"unknown tool: {name}")

            tool = self._tools[name]
            assert_side_effect_allowed(tool.metadata.side_effects, self.config)
            model = tool.input_model.model_validate(incoming)
            result = tool.handler(model, context)
            if not isinstance(result, tool.output_model):
                result = tool.output_model.model_validate(result)
            duration_ms = (perf_counter() - started) * 1000
            result_status = "success"
            response = result.model_dump()
            response["_meta"] = {"duration_ms": round(duration_ms, 3)}
            return response
        except ValidationError as exc:
            envelope = normalize_error(
                InvalidInputError(_validation_error_message(exc))
            )
            return envelope
        except MCPError as exc:
            return normalize_error(exc)
        except Exception as exc:  # pragma: no cover
            return normalize_error(exc)
        finally:
            if self.audit_logger is not None:
                self.audit_logger.log_invocation(
                    tool_name=name,
                    payload=incoming,
                    result=result_status,
                    duration_ms=(perf_counter() - started) * 1000,
                    agent_id=_agent_id(context),
                )


def create_server(
    config_path: str | Path | None = None,
    audit_db_path: str | Path = "logs/audit.sqlite3",
) -> LocalAdminMCP:
    config = load_config(config_path)
    _validate_vault_root(config.vault.root_path)
    logger = AuditLogger(audit_db_path)
    server = LocalAdminMCP(name=config.server.name, config=config, audit_logger=logger)
    register_notes_tools(server, NotesService(vault_root=config.vault.root_path))
    return server


def _validate_vault_root(root: Path) -> None:
    if not root.is_dir():
        raise InvalidInputError(f"vault root not found: {root}")

    required = [
        root / "vault.json",
        root / "vault.schema.json",
        root / "_Templates",
    ]
    missing = [path.name for path in required if not path.exists()]
    if missing:
        raise InvalidInputError(
            f"vault root is missing required paths: {', '.join(missing)}"
        )


def _default_config(name: str) -> AppConfig:
    return AppConfig(
        server=ServerConfig(name=name, log_level="INFO"),
        vault=VaultConfig(root_path=Path("/tmp/note-vault-mcp-vault")),
        security=SecurityConfig(allow_network_calls=False),
    )


def _read_version() -> str:
    try:
        return package_version("note-vault-mcp")
    except Exception:
        return "0.1.0"


def _validation_error_message(exc: ValidationError) -> str:
    first = exc.errors()[0]
    location = ".".join(str(i) for i in first.get("loc", [])) or "input"
    return f"invalid field '{location}': {first.get('msg', 'validation error')}"


def _agent_id(context: dict[str, Any] | None) -> str | None:
    if context is None:
        return None
    value = context.get("agent_id")
    return str(value) if value is not None else None
