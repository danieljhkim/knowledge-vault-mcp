from pathlib import Path

import pytest

from server.config import load_config
from server.errors import InvalidInputError


def test_load_config_ok() -> None:
    config = load_config(Path("config/config.yaml"))
    assert config.server.name == "note-vault-mcp"
    assert config.security.allow_network_calls is False


def test_missing_config_fails() -> None:
    with pytest.raises(InvalidInputError):
        load_config(Path("config/does-not-exist.yaml"))


def test_relative_vault_path_resolves_from_config(tmp_path: Path) -> None:
    path = tmp_path / "config" / "config.yaml"
    path.parent.mkdir()
    path.write_text(
        """
server:
  name: note-vault-mcp
vault:
  root_path: relative/path
security:
  allow_network_calls: false
""".strip(),
        encoding="utf-8",
    )

    config = load_config(path)
    assert config.vault.root_path == (path.parent / "relative/path").resolve()
