from pathlib import Path

import pytest

from server.config import AppConfig, SecurityConfig, ServerConfig, VaultConfig
from server.errors import PermissionDeniedError
from server.permissions import assert_side_effect_allowed, resolve_vault_path
from server.schemas import SideEffects


def _config(tmp_path: Path, allow_network: bool = False) -> AppConfig:
    vault = tmp_path / "vault"
    vault.mkdir()
    return AppConfig(
        server=ServerConfig(),
        vault=VaultConfig(root_path=vault),
        security=SecurityConfig(allow_network_calls=allow_network),
    )


def test_network_side_effect_denied_by_default(tmp_path: Path) -> None:
    cfg = _config(tmp_path, allow_network=False)
    with pytest.raises(PermissionDeniedError):
        assert_side_effect_allowed(SideEffects.EXTERNAL_NETWORK_CALL, cfg)


def test_network_side_effect_allowed_when_enabled(tmp_path: Path) -> None:
    cfg = _config(tmp_path, allow_network=True)
    assert_side_effect_allowed(SideEffects.EXTERNAL_NETWORK_CALL, cfg)


def test_absolute_path_denied(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    with pytest.raises(PermissionDeniedError):
        resolve_vault_path(cfg.vault.root_path, "/tmp/a.md")


def test_traversal_denied(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    with pytest.raises(PermissionDeniedError):
        resolve_vault_path(cfg.vault.root_path, "../escape.md")


def test_non_markdown_denied(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    with pytest.raises(PermissionDeniedError):
        resolve_vault_path(cfg.vault.root_path, "note.txt")


def test_valid_markdown_path_allowed(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    path = resolve_vault_path(cfg.vault.root_path, "safe/note.md")
    assert str(path).endswith("safe/note.md")
