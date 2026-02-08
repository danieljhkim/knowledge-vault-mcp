from pathlib import Path

import pytest

from server.errors import InvalidInputError, PermissionDeniedError
from server.tools.notes import (
    AppendSectionInput,
    ArchiveNoteInput,
    CreateNoteInput,
    CreateReviewInput,
    GetVaultManifestInput,
    ListNotesInput,
    NotesService,
    ReadNoteInput,
    ResolveInboxInput,
    UpdateInput,
    ValidateNoteInput,
)


def _service(tmp_path: Path) -> tuple[Path, NotesService]:
    vault = tmp_path / "vault"
    vault.mkdir()

    (vault / "vault.json").write_text(
        """
{
  "version": "1.0",
  "root": "vault",
  "structure": {
    "inbox": "00-Inbox",
    "daily": "01-Daily",
    "todos": "02-TODOs",
    "journal": "03-Journal",
    "plans": "04-Plans",
    "projects": "05-Projects",
    "decisions": "06-Decisions",
    "learning": "07-Learning",
    "resources": "08-Resources",
    "tools": "09-Tools",
    "ideas": "10-Ideas",
    "notes": "11-Notes",
    "scratchpad": "12-Scratchpad",
    "goals": "13-Goals",
    "reviews": "14-Reviews",
    "archive": "15-Archive"
  },
  "agent_policies": {
    "journal": {"read_only": true},
    "decisions": {"immutable": true}
  }
}
""".strip(),
        encoding="utf-8",
    )

    (vault / "vault.schema.json").write_text(
        """
{
  "definitions": {
    "base": {
      "type": "object",
      "required": ["type", "created"],
      "properties": {
        "type": {"type": "string"},
        "created": {"type": "string", "format": "date"},
        "status": {"type": "string", "enum": ["active", "paused", "done", "archived"]}
      }
    },
    "plan": {
      "allOf": [
        {"$ref": "#/definitions/base"},
        {
          "required": ["title", "goal"],
          "properties": {
            "type": {"const": "plan"},
            "title": {"type": "string"},
            "goal": {"type": "string"}
          }
        }
      ]
    },
    "decision": {
      "allOf": [
        {"$ref": "#/definitions/base"},
        {
          "required": ["title", "context"],
          "properties": {
            "type": {"const": "decision"},
            "title": {"type": "string"},
            "context": {"type": "string"}
          }
        }
      ]
    },
    "review": {
      "allOf": [
        {"$ref": "#/definitions/base"},
        {
          "required": ["period"],
          "properties": {
            "type": {"const": "review"},
            "period": {"type": "string", "enum": ["weekly", "monthly", "quarterly"]}
          }
        }
      ]
    }
  }
}
""".strip(),
        encoding="utf-8",
    )

    templates = vault / "_Templates"
    templates.mkdir()
    (templates / "Plan.md").write_text(
        "# Plan -- {{title}}\n\n## Objective\n", encoding="utf-8"
    )
    (templates / "Decision.md").write_text(
        "# Decision -- {{title}}\n\n## Context\n", encoding="utf-8"
    )
    (templates / "Review.md").write_text(
        "# Review -- {{date}}\n\n## Highlights\n", encoding="utf-8"
    )
    (templates / "Note.md").write_text(
        "# Note -- {{title}}\n\n## Notes\n", encoding="utf-8"
    )

    for folder in [
        "00-Inbox",
        "04-Plans",
        "06-Decisions",
        "11-Notes",
        "14-Reviews",
        "15-Archive",
    ]:
        (vault / folder).mkdir(parents=True, exist_ok=True)

    return vault, NotesService(vault_root=vault)


def test_create_note_happy_path(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    out = service.create_note(
        CreateNoteInput(
            note_type="plan",
            title="Launch",
            frontmatter={"goal": "13-Goals/launch.md"},
        )
    )
    created = vault / out.path
    assert created.exists()
    assert "type: plan" in created.read_text(encoding="utf-8")


def test_create_note_missing_schema_fields_fails(tmp_path: Path) -> None:
    _vault, service = _service(tmp_path)
    with pytest.raises(InvalidInputError):
        service.create_note(CreateNoteInput(note_type="plan", title="Launch"))


def test_append_section_enforces_immutability(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    decision = service.create_note(
        CreateNoteInput(
            note_type="decision",
            title="DB Choice",
            frontmatter={"context": "Cost"},
        )
    )

    with pytest.raises(PermissionDeniedError):
        service.append_section(
            AppendSectionInput(path=decision.path, section="Context", content="extra")
        )

    # sanity check note exists
    assert (vault / decision.path).exists()


def test_append_section_create_if_missing(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    created = service.create_note(
        CreateNoteInput(note_type="note", title="Scratch", frontmatter={})
    )

    out = service.append_section(
        AppendSectionInput(
            path=created.path,
            section="Follow-ups",
            content="- item",
            create_if_missing=True,
        )
    )
    assert out.path == created.path
    assert "## Follow-ups" in (vault / created.path).read_text(encoding="utf-8")


def test_update_replaces_body_and_preserves_frontmatter(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    created = service.create_note(
        CreateNoteInput(note_type="note", title="Editable", frontmatter={})
    )

    out = service.update(
        UpdateInput(path=created.path, content="# Rewritten\n\nupdated text")
    )
    assert out.path == created.path
    data = (vault / created.path).read_text(encoding="utf-8")
    assert data.startswith("---\n")
    assert "type: note" in data
    assert "# Rewritten" in data
    assert "updated text" in data


def test_update_enforces_agent_policy_immutability(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    journal = vault / "03-Journal" / "2026-02"
    journal.mkdir(parents=True, exist_ok=True)
    note = journal / "2026-02-07.md"
    note.write_text("# Journal\n\nbody\n", encoding="utf-8")

    with pytest.raises(PermissionDeniedError):
        service.update(
            UpdateInput(path="03-Journal/2026-02/2026-02-07.md", content="new body")
        )


def test_read_note_rejects_non_canonical_folder(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    template_file = vault / "_Templates" / "Note.md"
    template_file.write_text("# Template\n", encoding="utf-8")

    with pytest.raises(PermissionDeniedError):
        service.read_note(ReadNoteInput(path="_Templates/Note.md"))


def test_append_section_rejects_template_writes(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    template_file = vault / "_Templates" / "Note.md"
    template_file.write_text("# Template\n", encoding="utf-8")

    with pytest.raises(PermissionDeniedError):
        service.append_section(
            AppendSectionInput(
                path="_Templates/Note.md",
                section="Notes",
                content="x",
                create_if_missing=True,
            )
        )


def test_append_section_works_with_symlinked_vault_root(tmp_path: Path) -> None:
    vault, _unused = _service(tmp_path)
    link = tmp_path / "vault-link"
    link.symlink_to(vault, target_is_directory=True)
    service = NotesService(vault_root=link)

    created = service.create_note(
        CreateNoteInput(note_type="note", title="Via link", frontmatter={})
    )
    out = service.append_section(
        AppendSectionInput(
            path=created.path,
            section="Follow-ups",
            content="- item",
            create_if_missing=True,
        )
    )
    assert out.path == created.path


def test_list_notes_by_type_and_status(tmp_path: Path) -> None:
    _vault, service = _service(tmp_path)
    first = service.create_note(
        CreateNoteInput(note_type="note", title="One", frontmatter={"status": "active"})
    )
    service.create_note(
        CreateNoteInput(note_type="note", title="Two", frontmatter={"status": "done"})
    )

    active = service.list_notes(ListNotesInput(note_type="note", status="active"))
    assert active.notes == [first.path]


def test_resolve_inbox_promotes_and_deletes_source(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    inbox = vault / "00-Inbox" / "capture.md"
    inbox.write_text("capture text", encoding="utf-8")

    out = service.resolve_inbox(
        ResolveInboxInput(
            inbox_path="00-Inbox/capture.md",
            target_type="note",
            title="Captured",
        )
    )

    assert not inbox.exists()
    assert (vault / out.target_path).exists()


def test_resolve_inbox_rolls_back_created_note_on_append_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault, service = _service(tmp_path)
    inbox = vault / "00-Inbox" / "capture.md"
    inbox.write_text("capture text", encoding="utf-8")

    def _boom(*_args, **_kwargs):
        raise InvalidInputError("forced append failure")

    monkeypatch.setattr(service, "append_section", _boom)

    with pytest.raises(InvalidInputError):
        service.resolve_inbox(
            ResolveInboxInput(
                inbox_path="00-Inbox/capture.md",
                target_type="note",
                title="Captured",
            )
        )

    assert inbox.exists()
    assert not (vault / "11-Notes" / "captured.md").exists()


def test_resolve_inbox_preflight_blocks_immutable_target(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    inbox = vault / "00-Inbox" / "capture.md"
    inbox.write_text("capture text", encoding="utf-8")

    with pytest.raises(PermissionDeniedError):
        service.resolve_inbox(
            ResolveInboxInput(
                inbox_path="00-Inbox/capture.md",
                target_type="journal",
                title="Captured",
            )
        )

    assert inbox.exists()
    assert list((vault / "03-Journal").rglob("*.md")) == []


def test_archive_note_moves_file_and_sets_status(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    created = service.create_note(
        CreateNoteInput(
            note_type="plan",
            title="Archive me",
            frontmatter={"goal": "13-Goals/g.md"},
        )
    )

    out = service.archive_note(ArchiveNoteInput(path=created.path))
    archived = vault / out.archived_path
    assert archived.exists()
    assert "status: archived" in archived.read_text(encoding="utf-8")


def test_create_review_uses_period_bucket(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    out = service.create_review(CreateReviewInput(period="weekly", date="2026-02-07"))
    assert out.path == "14-Reviews/weekly/2026-02-07.md"
    assert (vault / out.path).exists()


def test_validate_note_reports_errors(tmp_path: Path) -> None:
    vault, service = _service(tmp_path)
    bad = vault / "11-Notes" / "bad.md"
    bad.write_text("---\ntype: note\n---\n\n# Bad\n", encoding="utf-8")

    out = service.validate_note(ValidateNoteInput(path="11-Notes/bad.md"))
    assert out.valid is False
    assert "missing required field: created" in out.errors


def test_manifest_requires_all_core_structure_keys(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "vault.json").write_text(
        '{"structure": {"daily": "01-Daily"}}',
        encoding="utf-8",
    )
    (vault / "vault.schema.json").write_text(
        '{"definitions":{"base":{"required":["type","created"],"properties":{"type":{"type":"string"},"created":{"type":"string","format":"date"}}}}}',
        encoding="utf-8",
    )
    service = NotesService(vault_root=vault)

    with pytest.raises(InvalidInputError, match="vault.json missing structure.archive"):
        service.get_vault_manifest(GetVaultManifestInput())
