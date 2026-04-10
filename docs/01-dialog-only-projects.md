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

## ChatGPT Prompt

Use this prompt to convert dialog history into a strict `# FILE:` bundle:

```text
You are preparing a KnowledgeHelper canonical update bundle from chat history.

Output format rules (strict):
1) Return ONLY markdown with `# FILE:` blocks.
2) Use exactly these files (include all):
   - # FILE: 00_project.md
   - # FILE: 03_decisions.md
   - # FILE: 04_hypotheses.md
   - # FILE: 05_backlog.md
   - # FILE: 06_components.md
   - # FILE: 07_links.md
   - # FILE: 08_source_map.md
   - # FILE: 09_bootstrap_projection/manifest.md
3) Do not invent facts. If a value is unknown, write `unknown`.
4) Keep IDs stable and machine-friendly (`dec-001`, `task-001`, `cmp-001`, etc.).
5) Prefer concise, structured records over prose.

Input:
- project_id: <PROJECT_ID>
- dialog transcript: <PASTE CHAT HERE>
```
## Notes

- Canonical truth is stored in PostgreSQL.
- `knowledge_base/{project_id}` is generated projection.
- If MCP is temporarily unavailable, treat any CLI/manual import as fallback only.