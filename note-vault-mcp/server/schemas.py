"""Shared schemas and metadata models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class SideEffects(StrEnum):
    NONE = "none"
    READ_ONLY = "read_only"
    WRITES_LOCAL_STATE = "writes_local_state"
    EXTERNAL_NETWORK_CALL = "external_network_call"


class ToolMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    side_effects: SideEffects
    input_schema: dict[str, object]
    output_schema: dict[str, object]


class AuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    tool_name: str
    agent_id: str | None = None
    redacted_input: dict[str, object] = Field(default_factory=dict)
    result: str
    duration_ms: float


class ServerMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    version: str


class VaultPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root_path: Path
