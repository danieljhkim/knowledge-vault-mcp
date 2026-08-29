"""Typed configuration loading for note-vault-mcp."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .errors import InvalidInputError


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "note-vault-mcp"
    log_level: str = "INFO"


class VaultConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_path: Path

    @field_validator("root_path")
    @classmethod
    def _must_be_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("vault.root_path must be an absolute path")
        return value


class SecurityConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow_network_calls: bool = False


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    server: ServerConfig = Field(default_factory=ServerConfig)
    vault: VaultConfig
    security: SecurityConfig = Field(default_factory=SecurityConfig)


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "config.yaml"


def load_config(path: str | Path | None = None) -> AppConfig:
    """Load and validate YAML config into typed application settings."""
    target = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    if not target.exists():
        raise InvalidInputError(f"config file not found: {target}")

    raw = yaml.safe_load(target.read_text(encoding="utf-8"))
    if raw is None:
        raise InvalidInputError("config file is empty")
    if not isinstance(raw, dict):
        raise InvalidInputError("config file must contain an object")

    vault = raw.get("vault")
    if isinstance(vault, dict) and "root_path" in vault:
        configured_root = Path(str(vault["root_path"])).expanduser()
        if not configured_root.is_absolute():
            configured_root = (target.resolve().parent / configured_root).resolve()
        raw = {**raw, "vault": {**vault, "root_path": configured_root}}

    try:
        return AppConfig.model_validate(raw)
    except ValidationError as exc:
        raise InvalidInputError(str(exc)) from exc
