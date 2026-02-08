"""Canonical Obsidian vault tools with manifest/policy/schema enforcement."""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ..errors import InvalidInputError, PermissionDeniedError
from ..permissions import resolve_vault_path
from ..schemas import SideEffects

if False:  # pragma: no cover
    from ..main import LocalAdminMCP

_NOTE_TYPES = {
    "daily",
    "journal",
    "idea",
    "plan",
    "project",
    "decision",
    "goal",
    "review",
    "note",
}

_APPEND_ALLOWED_TYPES = {"daily", "project", "review", "note"}
_REVIEW_PERIODS = {"weekly", "monthly", "quarterly"}
_REQUIRED_STRUCTURE_KEYS = {
    "inbox",
    "daily",
    "journal",
    "plans",
    "projects",
    "decisions",
    "ideas",
    "notes",
    "goals",
    "reviews",
    "archive",
}


class CreateNoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_type: Literal[
        "daily",
        "journal",
        "idea",
        "plan",
        "project",
        "decision",
        "goal",
        "review",
        "note",
    ]
    title: str = Field(min_length=1)
    date: str | None = None
    frontmatter: dict[str, Any] = Field(default_factory=dict)


class CreateNoteOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class AppendSectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    section: str = Field(min_length=1)
    content: str = Field(min_length=1)
    create_if_missing: bool = False


class AppendSectionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class UpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    content: str


class UpdateOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class ReadNoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class ReadNoteOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    content: str


class ListNotesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_type: Literal[
        "daily",
        "journal",
        "idea",
        "plan",
        "project",
        "decision",
        "goal",
        "review",
        "note",
    ]
    status: str | None = None


class ListNotesOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: list[str]


class ResolveInboxInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inbox_path: str
    target_type: Literal[
        "daily",
        "journal",
        "idea",
        "plan",
        "project",
        "decision",
        "goal",
        "review",
        "note",
    ]
    title: str = Field(min_length=1)


class ResolveInboxOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_path: str
    target_path: str


class ArchiveNoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class ArchiveNoteOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    archived_path: str


class CreateReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Literal["weekly", "monthly", "quarterly"]
    date: str


class CreateReviewOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class ValidateNoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str


class ValidateNoteOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    valid: bool
    errors: list[str]


class GetVaultManifestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetVaultManifestOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest: dict[str, Any]


class NotesService:
    def __init__(self, vault_root: Path) -> None:
        self.vault_root = vault_root.resolve()

    def create_note(self, req: CreateNoteInput) -> CreateNoteOutput:
        note_date = _validated_date(req.date) if req.date else _today()
        frontmatter = self._build_frontmatter(
            note_type=req.note_type,
            title=req.title,
            note_date=note_date,
            extras=req.frontmatter,
        )
        target = self._path_for_new_note(
            req.note_type, req.title, note_date, frontmatter
        )
        if target.exists():
            raise InvalidInputError("note already exists")

        template = self._read_template(req.note_type)
        rendered = _render_template(template, req.title, note_date, frontmatter)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_with_frontmatter(frontmatter, rendered), encoding="utf-8")
        return CreateNoteOutput(path=str(target.relative_to(self.vault_root)))

    def append_section(self, req: AppendSectionInput) -> AppendSectionOutput:
        path = self._resolve_note_path(req.path, for_write=True)
        if not path.exists():
            raise InvalidInputError("note does not exist")

        self._assert_path_modifiable(path)
        note_type = self._note_type_for_path(path)
        if note_type not in _APPEND_ALLOWED_TYPES:
            raise PermissionDeniedError("append_section not allowed for this note type")

        text = path.read_text(encoding="utf-8")
        updated = _append_to_section(
            text,
            section=req.section,
            content=req.content,
            create_if_missing=req.create_if_missing,
        )
        path.write_text(updated, encoding="utf-8")
        return AppendSectionOutput(path=str(path.relative_to(self.vault_root)))

    def update(self, req: UpdateInput) -> UpdateOutput:
        path = self._resolve_note_path(req.path, for_write=True)
        if not path.exists():
            raise InvalidInputError("note does not exist")
        self._assert_path_modifiable(path)

        text = path.read_text(encoding="utf-8")
        frontmatter, _body = _split_frontmatter(text)
        if frontmatter:
            path.write_text(
                _with_frontmatter(frontmatter, req.content), encoding="utf-8"
            )
        else:
            path.write_text(req.content.rstrip("\n") + "\n", encoding="utf-8")
        return UpdateOutput(path=str(path.relative_to(self.vault_root)))

    def read_note(self, req: ReadNoteInput) -> ReadNoteOutput:
        path = self._resolve_note_path(req.path)
        if not path.exists():
            raise InvalidInputError("note does not exist")
        return ReadNoteOutput(
            path=str(path.relative_to(self.vault_root)),
            content=path.read_text(encoding="utf-8"),
        )

    def list_notes(self, req: ListNotesInput) -> ListNotesOutput:
        folder = self._folder_for_type(req.note_type)
        root = self.vault_root / folder
        if not root.exists():
            return ListNotesOutput(notes=[])

        notes: list[str] = []
        for path in sorted(root.rglob("*.md")):
            if not path.is_file():
                continue
            if req.status is not None:
                frontmatter, _ = _split_frontmatter(path.read_text(encoding="utf-8"))
                if str(frontmatter.get("status")) != req.status:
                    continue
            notes.append(str(path.relative_to(self.vault_root)))
        return ListNotesOutput(notes=notes)

    def resolve_inbox(self, req: ResolveInboxInput) -> ResolveInboxOutput:
        inbox_rel = Path(req.inbox_path)
        inbox_root = self._folder_for_key("inbox")
        if inbox_rel.is_absolute() or not str(inbox_rel).startswith(f"{inbox_root}/"):
            raise PermissionDeniedError("inbox_path must be inside inbox folder")
        source = self._resolve_note_path(str(inbox_rel))
        if not source.exists():
            raise InvalidInputError("inbox item does not exist")
        if req.target_type not in _APPEND_ALLOWED_TYPES:
            raise PermissionDeniedError("resolve_inbox target is immutable by policy")
        self._assert_note_type_modifiable(req.target_type)

        body = source.read_text(encoding="utf-8")
        created = self.create_note(
            CreateNoteInput(
                note_type=req.target_type,
                title=req.title,
                frontmatter={},
            )
        )
        created_abs = self.vault_root / created.path
        try:
            self.append_section(
                AppendSectionInput(
                    path=created.path,
                    section="Inbox Capture",
                    content=body.strip(),
                    create_if_missing=True,
                )
            )
            source.unlink()
            return ResolveInboxOutput(
                source_path=req.inbox_path, target_path=created.path
            )
        except Exception:
            if created_abs.exists():
                created_abs.unlink()
            raise

    def archive_note(self, req: ArchiveNoteInput) -> ArchiveNoteOutput:
        source = self._resolve_note_path(req.path, for_write=True)
        if not source.exists():
            raise InvalidInputError("note does not exist")
        if self._is_in_archive(source):
            raise InvalidInputError("note is already archived")
        self._assert_path_modifiable(source)
        note_type = self._note_type_for_path(source)

        frontmatter, body = _split_frontmatter(source.read_text(encoding="utf-8"))
        frontmatter["status"] = "archived"

        archive_root = self.vault_root / self._folder_for_key("archive")
        bucket = _archive_bucket(note_type)
        target = archive_root / bucket / source.name
        if target.exists():
            target = archive_root / bucket / f"{source.stem}-{_today()}{source.suffix}"

        target.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(_with_frontmatter(frontmatter, body), encoding="utf-8")
        shutil.move(str(source), str(target))
        return ArchiveNoteOutput(archived_path=str(target.relative_to(self.vault_root)))

    def create_review(self, req: CreateReviewInput) -> CreateReviewOutput:
        review_date = _validated_date(req.date)
        out = self.create_note(
            CreateNoteInput(
                note_type="review",
                title=f"{req.period.capitalize()} Review {review_date}",
                date=review_date,
                frontmatter={"period": req.period},
            )
        )
        return CreateReviewOutput(path=out.path)

    def validate_note(self, req: ValidateNoteInput) -> ValidateNoteOutput:
        path = self._resolve_note_path(req.path)
        if not path.exists():
            raise InvalidInputError("note does not exist")

        frontmatter, _ = _split_frontmatter(path.read_text(encoding="utf-8"))
        note_type = str(frontmatter.get("type") or self._note_type_for_path(path))
        errors = self._validate_frontmatter(note_type, frontmatter)
        return ValidateNoteOutput(
            path=str(path.relative_to(self.vault_root)),
            valid=not errors,
            errors=errors,
        )

    def get_vault_manifest(self, _req: GetVaultManifestInput) -> GetVaultManifestOutput:
        return GetVaultManifestOutput(manifest=self._manifest())

    def _build_frontmatter(
        self,
        *,
        note_type: str,
        title: str,
        note_date: str,
        extras: dict[str, Any],
    ) -> dict[str, Any]:
        if note_type not in _NOTE_TYPES:
            raise InvalidInputError("unsupported note_type")

        frontmatter = {
            "type": note_type,
            "created": note_date,
            "status": "active",
        }
        if note_type in {"idea", "plan", "project", "decision", "goal", "note"}:
            frontmatter["title"] = title

        frontmatter.update(extras)
        errors = self._validate_frontmatter(note_type, frontmatter)
        if errors:
            raise InvalidInputError("; ".join(errors))
        return frontmatter

    def _path_for_new_note(
        self, note_type: str, title: str, note_date: str, frontmatter: dict[str, Any]
    ) -> Path:
        root = self.vault_root / self._folder_for_type(note_type)

        if note_type in {"daily", "journal"}:
            return root / note_date[:7] / f"{note_date}.md"
        if note_type == "review":
            period = str(frontmatter.get("period", "")).lower()
            if period not in _REVIEW_PERIODS:
                raise InvalidInputError(
                    "review frontmatter.period must be weekly/monthly/quarterly"
                )
            return root / period / f"{note_date}.md"

        return root / f"{_slugify(title)}.md"

    def _read_template(self, note_type: str) -> str:
        template_path = self.vault_root / "_Templates" / f"{note_type.capitalize()}.md"
        if not template_path.exists():
            raise InvalidInputError(f"missing template: {template_path.name}")
        return template_path.read_text(encoding="utf-8")

    def _manifest(self) -> dict[str, Any]:
        path = self.vault_root / "vault.json"
        if not path.exists():
            raise InvalidInputError("vault.json not found")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InvalidInputError("vault.json is invalid JSON") from exc
        if not isinstance(data, dict):
            raise InvalidInputError("vault.json must contain an object")
        structure = data.get("structure")
        if not isinstance(structure, dict):
            raise InvalidInputError("vault.json missing structure")
        for key in sorted(_REQUIRED_STRUCTURE_KEYS):
            value = structure.get(key)
            if not isinstance(value, str):
                raise InvalidInputError(f"vault.json missing structure.{key}")
        return data

    def _schema_definitions(self) -> dict[str, Any]:
        path = self.vault_root / "vault.schema.json"
        if not path.exists():
            raise InvalidInputError("vault.schema.json not found")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InvalidInputError("vault.schema.json is invalid JSON") from exc
        definitions = data.get("definitions")
        if not isinstance(definitions, dict):
            raise InvalidInputError("vault.schema.json missing definitions")
        return definitions

    def _folder_for_key(self, key: str) -> str:
        manifest = self._manifest()
        structure = manifest.get("structure", {})
        value = structure.get(key)
        if not isinstance(value, str):
            raise InvalidInputError(f"vault.json missing structure.{key}")
        return value

    def _folder_for_type(self, note_type: str) -> str:
        mapping = {
            "daily": "daily",
            "journal": "journal",
            "idea": "ideas",
            "plan": "plans",
            "project": "projects",
            "decision": "decisions",
            "goal": "goals",
            "review": "reviews",
            "note": "notes",
        }
        key = mapping.get(note_type)
        if key is None:
            raise InvalidInputError("unsupported note_type")
        return self._folder_for_key(key)

    def _resolve_note_path(
        self, relative_path: str, *, for_write: bool = False
    ) -> Path:
        path = resolve_vault_path(self.vault_root, relative_path)
        rel = path.relative_to(self.vault_root)
        top = rel.parts[0] if rel.parts else ""

        if for_write and top == "_Templates":
            raise PermissionDeniedError("writes to _Templates are not allowed")
        if not self._is_canonical_top_folder(top):
            raise PermissionDeniedError("path must be inside a canonical vault folder")
        return path

    def _is_canonical_top_folder(self, folder: str) -> bool:
        structure = self._manifest().get("structure", {})
        if not isinstance(structure, dict):
            return False
        return any(
            isinstance(value, str) and value == folder for value in structure.values()
        )

    def _assert_path_modifiable(self, path: Path) -> None:
        note_type = self._note_type_for_path(path)
        self._assert_note_type_modifiable(note_type)

    def _assert_note_type_modifiable(self, note_type: str) -> None:
        if note_type == "archive":
            raise PermissionDeniedError("note is immutable by policy")

        policy = self._policy_for_note_type(note_type)
        if bool(policy.get("immutable")) or bool(policy.get("read_only")):
            raise PermissionDeniedError("note is immutable by policy")

    def _policy_for_note_type(self, note_type: str) -> dict[str, Any]:
        manifest = self._manifest()
        raw_policies = manifest.get("agent_policies")
        if not isinstance(raw_policies, dict):
            return {}

        policy_key_map = {
            "daily": "daily",
            "journal": "journal",
            "idea": "ideas",
            "plan": "plans",
            "project": "projects",
            "decision": "decisions",
            "goal": "goals",
            "review": "reviews",
            "note": "notes",
            "archive": "archive",
        }
        key = policy_key_map.get(note_type, note_type)
        value = raw_policies.get(key)
        return value if isinstance(value, dict) else {}

    def _is_in_archive(self, path: Path) -> bool:
        archive_root = (self.vault_root / self._folder_for_key("archive")).resolve()
        resolved = path.resolve()
        return resolved == archive_root or archive_root in resolved.parents

    def _note_type_for_path(self, path: Path) -> str:
        rel = path.relative_to(self.vault_root)
        top = rel.parts[0] if rel.parts else ""

        structure = self._manifest()["structure"]
        reverse: dict[str, str] = {
            structure["daily"]: "daily",
            structure["journal"]: "journal",
            structure["ideas"]: "idea",
            structure["plans"]: "plan",
            structure["projects"]: "project",
            structure["decisions"]: "decision",
            structure["goals"]: "goal",
            structure["reviews"]: "review",
            structure["notes"]: "note",
            structure["archive"]: "archive",
        }
        return reverse.get(top, "note")

    def _validate_frontmatter(
        self, note_type: str, frontmatter: dict[str, Any]
    ) -> list[str]:
        if not isinstance(frontmatter, dict):
            return ["frontmatter must be an object"]

        definitions = self._schema_definitions()
        errors: list[str] = []

        required: set[str] = set()
        properties: dict[str, dict[str, Any]] = {}

        def collect(node: dict[str, Any]) -> None:
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/definitions/"):
                ref_name = ref.rsplit("/", 1)[-1]
                ref_node = definitions.get(ref_name)
                if isinstance(ref_node, dict):
                    collect(ref_node)
            for child in node.get("allOf", []):
                if isinstance(child, dict):
                    collect(child)
            for item in node.get("required", []):
                if isinstance(item, str):
                    required.add(item)
            props = node.get("properties")
            if isinstance(props, dict):
                for key, value in props.items():
                    if isinstance(value, dict):
                        properties[key] = value

        if note_type == "note":
            base = definitions.get("base")
            if isinstance(base, dict):
                collect(base)
            properties["type"] = {"const": "note"}
        else:
            node = definitions.get(note_type)
            if not isinstance(node, dict):
                return [f"unsupported note_type for schema validation: {note_type}"]
            collect(node)

        for key in sorted(required):
            if key not in frontmatter:
                errors.append(f"missing required field: {key}")

        for key, rule in properties.items():
            if key not in frontmatter:
                continue
            value = frontmatter[key]
            const = rule.get("const")
            if const is not None and value != const:
                errors.append(f"field '{key}' must equal '{const}'")

            enum = rule.get("enum")
            if isinstance(enum, list) and value not in enum:
                errors.append(f"field '{key}' must be one of {enum}")

            kind = rule.get("type")
            if kind is not None and not _value_matches_type(value, str(kind)):
                errors.append(f"field '{key}' must be type {kind}")

            if rule.get("format") == "date":
                try:
                    date.fromisoformat(str(value))
                except ValueError:
                    errors.append(f"field '{key}' must be YYYY-MM-DD")

        if note_type == "review":
            period = str(frontmatter.get("period", "")).lower()
            if period and period not in _REVIEW_PERIODS:
                errors.append(
                    "field 'period' must be one of ['weekly', 'monthly', 'quarterly']"
                )

        return errors


def register_notes_tools(server: "LocalAdminMCP", service: NotesService) -> None:
    server.register_tool(
        name="create_note",
        description="Create canonical vault note from type, title, and optional date/frontmatter",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=CreateNoteInput,
        output_model=CreateNoteOutput,
        handler=lambda req, _ctx: service.create_note(req),
    )
    server.register_tool(
        name="append_section",
        description="Append content to a named markdown section with policy enforcement",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=AppendSectionInput,
        output_model=AppendSectionOutput,
        handler=lambda req, _ctx: service.append_section(req),
    )
    server.register_tool(
        name="update",
        description="Replace note body content for an existing note with policy enforcement",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=UpdateInput,
        output_model=UpdateOutput,
        handler=lambda req, _ctx: service.update(req),
    )
    server.register_tool(
        name="read_note",
        description="Read a note by vault-relative path",
        side_effects=SideEffects.READ_ONLY,
        input_model=ReadNoteInput,
        output_model=ReadNoteOutput,
        handler=lambda req, _ctx: service.read_note(req),
    )
    server.register_tool(
        name="list_notes",
        description="List notes by canonical note type and optional status",
        side_effects=SideEffects.READ_ONLY,
        input_model=ListNotesInput,
        output_model=ListNotesOutput,
        handler=lambda req, _ctx: service.list_notes(req),
    )
    server.register_tool(
        name="resolve_inbox",
        description="Promote inbox capture into canonical note type and remove source inbox item",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=ResolveInboxInput,
        output_model=ResolveInboxOutput,
        handler=lambda req, _ctx: service.resolve_inbox(req),
    )
    server.register_tool(
        name="archive_note",
        description="Move note to archive with status=archived",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=ArchiveNoteInput,
        output_model=ArchiveNoteOutput,
        handler=lambda req, _ctx: service.archive_note(req),
    )
    server.register_tool(
        name="create_review",
        description="Create a structured review note for weekly/monthly/quarterly periods",
        side_effects=SideEffects.WRITES_LOCAL_STATE,
        input_model=CreateReviewInput,
        output_model=CreateReviewOutput,
        handler=lambda req, _ctx: service.create_review(req),
    )
    server.register_tool(
        name="validate_note",
        description="Validate note frontmatter against vault.schema.json",
        side_effects=SideEffects.READ_ONLY,
        input_model=ValidateNoteInput,
        output_model=ValidateNoteOutput,
        handler=lambda req, _ctx: service.validate_note(req),
    )
    server.register_tool(
        name="get_vault_manifest",
        description="Return parsed vault.json metadata",
        side_effects=SideEffects.READ_ONLY,
        input_model=GetVaultManifestInput,
        output_model=GetVaultManifestOutput,
        handler=lambda req, _ctx: service.get_vault_manifest(req),
    )


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def _validated_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise InvalidInputError("date must be YYYY-MM-DD") from exc


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    if not slug:
        raise InvalidInputError("title must contain alphanumeric characters")
    return slug


def _render_template(
    template: str, title: str, note_date: str, frontmatter: dict[str, Any]
) -> str:
    output = template
    output = output.replace("{{title}}", title)
    output = output.replace("{{date}}", note_date)
    if "period" in frontmatter:
        output = output.replace("{{period}}", str(frontmatter["period"]))
    return output


def _split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        return {}, text

    end = text.find("\n---\n", 4)
    if end == -1:
        raise InvalidInputError("invalid frontmatter block")

    raw = text[4:end]
    rest = text[end + 5 :]
    parsed = yaml.safe_load(raw) if raw.strip() else {}
    if parsed is None:
        parsed = {}
    if not isinstance(parsed, dict):
        raise InvalidInputError("frontmatter must be an object")
    return parsed, rest.lstrip("\n")


def _with_frontmatter(frontmatter: dict[str, Any], body: str) -> str:
    dumped = yaml.safe_dump(frontmatter, sort_keys=False).strip()
    clean_body = body.lstrip("\n")
    return f"---\n{dumped}\n---\n\n{clean_body}\n"


def _append_to_section(
    text: str, *, section: str, content: str, create_if_missing: bool
) -> str:
    normalized = section.strip().lower()
    if not normalized:
        raise InvalidInputError("section cannot be empty")

    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]

    target_start = None
    for idx in starts:
        heading = lines[idx][3:].strip().lower()
        if heading == normalized:
            target_start = idx
            break

    content_lines = content.rstrip("\n").splitlines() or [""]

    if target_start is None:
        if not create_if_missing:
            raise InvalidInputError("section does not exist")
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(f"## {section.strip()}")
        lines.extend(content_lines)
        return "\n".join(lines) + "\n"

    insert_at = len(lines)
    for idx in starts:
        if idx > target_start:
            insert_at = idx
            break

    block = lines[:insert_at]
    if block and block[-1] != "":
        block.append("")
    block.extend(content_lines)
    block.extend(lines[insert_at:])
    return "\n".join(block) + "\n"


def _value_matches_type(value: Any, kind: str) -> bool:
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
    if kind == "object":
        return isinstance(value, dict)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "boolean":
        return isinstance(value, bool)
    return True


def _archive_bucket(note_type: str) -> str:
    if note_type == "plan":
        return "plans"
    if note_type == "project":
        return "projects"
    if note_type == "goal":
        return "goals"
    return "notes"
