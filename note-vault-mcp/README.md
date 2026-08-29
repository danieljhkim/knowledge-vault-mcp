# note-vault-mcp

Local-first MCP-style tool server for operating on a structured Obsidian vault with a **small, deterministic, policy-aware** tool surface.

This is intentionally **not** a generic note editor. The server exposes only the canonical tools documented below and enforces:
- Manifest-based path resolution via `vault.json`
- Frontmatter validation via `vault.schema.json`
- Policy restrictions (journal read-only by default, decisions immutable, archive immutable)
- No arbitrary file write tool

## Requirements

- Python 3.12+
- A vault directory containing:
  - `vault.json` (structure + policies)
  - `vault.schema.json` (frontmatter schema definitions)
  - `_Templates/*.md` (templates used by `create_note`)

## Configuration

Default config path: `config/config.yaml`

Example:

```yaml
server:
  name: note-vault-mcp
  log_level: INFO

vault:
  root_path: /absolute/path/to/your/vault

security:
  allow_network_calls: false
```

Notes:
- `vault.root_path` may be absolute or relative to the config file.
- Network calls are blocked by default (`allow_network_calls: false`).

## Canonical Tools

These are the only supported tools.

- `create_note`
  - Creates a canonical note from a template and validated frontmatter.
  - Folder/filename are derived from `note_type`, `title`, and optional `date`.
- `append_section`
  - Appends content to a named `## <Section>`.
- `update`
  - Replaces body content of an existing note while preserving existing frontmatter.
  - Allowed/denied by `agent_policies` in `vault.json`.
- `read_note`
  - Reads a vault-confined markdown note.
- `list_notes`
  - Lists notes by canonical type, optionally filtered by `status`.
- `resolve_inbox`
  - Promotes an inbox item into a canonical note and deletes the inbox item.
- `archive_note`
  - Moves a note into Archive and sets `status: archived`.
- `create_review`
  - Creates a structured review note (`weekly|monthly|quarterly`) at the correct path.
- `validate_note`
  - Validates a note's frontmatter against `vault.schema.json` definitions.
- `get_vault_manifest`
  - Returns parsed `vault.json`.

## Vault Confinement and Policies

- All note paths are vault-relative and must end with `.md`.
- Absolute paths and path traversal are rejected.
- Policy enforcement:
  - Mutating tools (`append_section`, `update`, `archive_note`) consult `agent_policies` in `vault.json`.
  - A note is treated as non-modifiable when its policy sets `read_only: true` or `immutable: true`.
  - Notes under Archive remain immutable.

## Audit Logging

All tool invocations are recorded in an append-only sqlite database (default: `logs/audit.sqlite3`).
Sensitive fields in tool inputs are redacted in the audit log.

## Usage

Install dependencies:

```bash
make install
```

This installs `note-vault-mcp` with `pipx` in an isolated environment and exposes `note-vault-mcp` on your PATH.
For local development/testing in a project venv, use:

```bash
make dev-install
```

Run a simple bootstrap and print discovered tools:

```bash
make run
```

Run as an MCP stdio server (what Claude Desktop / Codex connect to):

```bash
make serve
```

Run tests:

```bash
make test
```

### Programmatic Invocation

`create_server()` returns a local registry that you can introspect and invoke deterministically:

```python
from server.main import create_server

server = create_server()  # reads config/config.yaml
print([t["name"] for t in server.list_tools()])

out = server.invoke_tool(
    "create_note",
    {
        "note_type": "note",
        "title": "Example",
        "frontmatter": {},
    },
)
print(out)
```

## Connect From Claude Code / Desktop (MCP)

On macOS, Claude Desktop reads MCP servers from:
- `~/Library/Application Support/Claude/claude_desktop_config.json`

After `make install`, Claude Code can register the local stdio server directly:

```bash
claude mcp add --scope user note-vault -- \
  note-vault-mcp \
  --config /absolute/path/to/knowledge-vault-mcp/note-vault-mcp/config/config.yaml
```

For Claude Desktop, add an entry like this (adjust paths to your checkout):

```json
{
  "mcpServers": {
    "note-vault-mcp": {
      "command": "note-vault-mcp",
      "args": ["--config", "/absolute/path/to/knowledge-vault-mcp/note-vault-mcp/config/config.yaml"],
      "cwd": "/absolute/path/to/knowledge-vault-mcp/note-vault-mcp"
    }
  }
}
```

Notes:
- `make install` uses `pipx install --force -e .`, so `note-vault-mcp` stays isolated and still reflects local code changes.
- If you prefer not to install a script, use:
  - `command: "python"`
  - `args: ["-m", "server.mcp_stdio", "--config", ".../config.yaml"]`

## Connect From Codex (MCP)

After `make install`, register the server with Codex:

```bash
codex mcp add note-vault -- \
  note-vault-mcp \
  --config /absolute/path/to/knowledge-vault-mcp/note-vault-mcp/config/config.yaml
```

Equivalent `~/.codex/config.toml`:

```toml
[mcp_servers.note-vault]
command = "note-vault-mcp"
args = ["--config", "/absolute/path/to/knowledge-vault-mcp/note-vault-mcp/config/config.yaml"]
cwd = "/absolute/path/to/knowledge-vault-mcp/note-vault-mcp"
```

If you want to run without installing the console script:
- Command: `python`
- Args: `-m server.mcp_stdio --config /absolute/path/to/note-vault-mcp/config/config.yaml`

## Tool Inputs (Examples)

### create_note

```json
{
  "note_type": "plan",
  "title": "Launch",
  "date": "2026-02-07",
  "frontmatter": {"goal": "13-Goals/launch.md"}
}
```

### append_section

```json
{
  "path": "11-Notes/example.md",
  "section": "Notes",
  "content": "- item",
  "create_if_missing": false
}
```

### list_notes

```json
{
  "note_type": "note",
  "status": "active"
}
```

### resolve_inbox

```json
{
  "inbox_path": "00-Inbox/capture.md",
  "target_type": "note",
  "title": "Captured"
}
```

### archive_note

```json
{
  "path": "04-Plans/launch.md"
}
```

### create_review

```json
{
  "period": "weekly",
  "date": "2026-02-07"
}
```

### validate_note

```json
{
  "path": "11-Notes/example.md"
}
```

### get_vault_manifest

```json
{}
```
