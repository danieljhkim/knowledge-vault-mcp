from pathlib import Path

from server.main import create_server


def test_v1_discovery_exposes_expected_tools(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "vault.json").write_text(
        '{"structure": {"inbox": "00-Inbox", "daily": "01-Daily", "journal": "03-Journal", "plans": "04-Plans", "projects": "05-Projects", "decisions": "06-Decisions", "ideas": "10-Ideas", "notes": "11-Notes", "goals": "13-Goals", "reviews": "14-Reviews", "archive": "15-Archive"}}',
        encoding="utf-8",
    )
    (vault / "vault.schema.json").write_text(
        '{"definitions": {"base": {"required": ["type", "created"], "properties": {"type": {"type": "string"}, "created": {"type": "string", "format": "date"}}}, "note": {"allOf": [{"$ref": "#/definitions/base"}]}}}',
        encoding="utf-8",
    )
    (vault / "_Templates").mkdir()

    config = tmp_path / "config.yaml"
    config.write_text(
        f"""
server:
  name: note-vault-mcp
  log_level: INFO
vault:
  root_path: {vault}
security:
  allow_network_calls: false
""".strip(),
        encoding="utf-8",
    )

    server = create_server(config_path=config, audit_db_path=tmp_path / "audit.sqlite3")
    names = {item["name"] for item in server.list_tools()}
    assert names == {
        "create_note",
        "append_section",
        "update",
        "read_note",
        "list_notes",
        "resolve_inbox",
        "archive_note",
        "create_review",
        "validate_note",
        "get_vault_manifest",
    }
