"""Permission and safety checks for tool execution."""

from __future__ import annotations

from pathlib import Path

from .config import AppConfig
from .errors import InvalidInputError, PermissionDeniedError
from .schemas import SideEffects


ALLOWED_SIDE_EFFECTS = {
    SideEffects.NONE,
    SideEffects.READ_ONLY,
    SideEffects.WRITES_LOCAL_STATE,
    SideEffects.EXTERNAL_NETWORK_CALL,
}


def assert_side_effect_allowed(side_effect: SideEffects, config: AppConfig) -> None:
    if side_effect not in ALLOWED_SIDE_EFFECTS:
        raise PermissionDeniedError("tool declared unknown side effects")
    if (
        side_effect == SideEffects.EXTERNAL_NETWORK_CALL
        and not config.security.allow_network_calls
    ):
        raise PermissionDeniedError("network calls are disabled by policy")


def resolve_vault_path(vault_root: Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise PermissionDeniedError("absolute paths are not allowed")
    if candidate.suffix.lower() != ".md":
        raise PermissionDeniedError("only .md files are allowed")

    normalized = (vault_root / candidate).resolve()
    root_resolved = vault_root.resolve()
    if normalized == root_resolved:
        raise PermissionDeniedError("path must target a markdown file")
    if root_resolved not in normalized.parents:
        raise PermissionDeniedError("path traversal denied")
    return normalized


def assert_no_shell_execution(command: str) -> None:
    raise PermissionDeniedError(f"shell execution is forbidden: {command}")


def assert_no_dynamic_import(module_name: str) -> None:
    raise PermissionDeniedError(f"dynamic import is forbidden: {module_name}")


def assert_env_not_mutated(variable: str) -> None:
    raise PermissionDeniedError(f"environment mutation is forbidden: {variable}")


def validate_note_payload(content: str) -> None:
    if not content.strip():
        raise InvalidInputError("note content cannot be empty")
