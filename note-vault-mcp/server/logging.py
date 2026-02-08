"""Audit logging for tool invocations."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .schemas import AuditRecord


class AuditLogger:
    """Append-only sqlite audit log."""

    def __init__(self, db_path: str | Path = "logs/audit.sqlite3") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    agent_id TEXT,
                    tool_name TEXT NOT NULL,
                    redacted_input TEXT NOT NULL,
                    result TEXT NOT NULL,
                    duration_ms REAL NOT NULL
                )
                """
            )

    def log_invocation(
        self,
        *,
        tool_name: str,
        payload: dict[str, Any],
        result: str,
        duration_ms: float,
        agent_id: str | None = None,
    ) -> None:
        record = AuditRecord(
            timestamp=datetime.now(UTC),
            tool_name=tool_name,
            agent_id=agent_id,
            redacted_input=redact_payload(payload),
            result=result,
            duration_ms=duration_ms,
        )
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_log
                (timestamp, agent_id, tool_name, redacted_input, result, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.timestamp.isoformat(),
                    record.agent_id,
                    record.tool_name,
                    json.dumps(record.redacted_input, sort_keys=True),
                    record.result,
                    record.duration_ms,
                ),
            )

    def fetch_all(self) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT timestamp, agent_id, tool_name, redacted_input, result, duration_ms
                FROM audit_log
                ORDER BY id ASC
                """
            ).fetchall()
        return [
            {
                "timestamp": row[0],
                "agent_id": row[1],
                "tool_name": row[2],
                "redacted_input": json.loads(row[3]),
                "result": row[4],
                "duration_ms": row[5],
            }
            for row in rows
        ]


SENSITIVE_KEYS = {"password", "token", "secret", "authorization", "content"}


def redact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    def _redact(value: Any, key: str | None = None) -> Any:
        if key is not None and key.lower() in SENSITIVE_KEYS:
            return "[REDACTED]"
        if isinstance(value, dict):
            return {k: _redact(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [_redact(item) for item in value]
        return value

    return _redact(payload)
