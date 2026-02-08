"""Normalized error primitives for MCP tool execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ErrorType = Literal["permission_denied", "invalid_input", "internal_error"]


@dataclass(slots=True)
class MCPError(Exception):
    """Application-level error mapped to the public MCP error envelope."""

    error_type: ErrorType
    message: str

    def __str__(self) -> str:
        return self.message


class PermissionDeniedError(MCPError):
    def __init__(self, message: str) -> None:
        super().__init__("permission_denied", message)


class InvalidInputError(MCPError):
    def __init__(self, message: str) -> None:
        super().__init__("invalid_input", message)


class InternalError(MCPError):
    def __init__(self, message: str) -> None:
        super().__init__("internal_error", message)


def normalize_error(exc: Exception) -> dict[str, dict[str, str]]:
    """Convert any exception to the deterministic public error envelope."""
    if isinstance(exc, MCPError):
        return {"error": {"type": exc.error_type, "message": exc.message}}
    return {"error": {"type": "internal_error", "message": "internal server error"}}
