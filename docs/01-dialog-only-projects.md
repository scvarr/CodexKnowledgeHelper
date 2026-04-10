# Dialog-Only Projects

> Russian version: [ru-docs/01-dialog-only-projects.md](../ru-docs/01-dialog-only-projects.md)

Use this runbook when the project exists only in LLM conversations (no repository yet).

## Goal

Create canonical project memory in KnowledgeHelper and validate deterministic reads.

## Steps

1. Define `project_id` (for example: `proj-my-idea`).
2. Build a full `# FILE:` bundle from dialog material.
3. Capture bundle via MCP:

```text
kb_capture_project_bundle(project_id="proj-my-idea", bundle_text="<full # FILE bundle>")
```

4. Validate canonical state:

```text
kb_project_status(project_id="proj-my-idea")
kb_get_project_overview(project_id="proj-my-idea")
kb_get_active_tasks(project_id="proj-my-idea")
kb_get_decisions(project_id="proj-my-idea")
kb_get_next_steps(project_id="proj-my-idea")
```

## Notes

- Canonical truth is stored in PostgreSQL.
- `knowledge_base/{project_id}` is generated projection.
- If MCP is temporarily unavailable, treat any CLI/manual import as fallback only.