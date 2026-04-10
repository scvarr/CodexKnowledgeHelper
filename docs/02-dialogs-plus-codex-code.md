# Dialogs Plus Existing Code

> Russian version: [ru-docs/02-dialogs-plus-codex-code.md](../ru-docs/02-dialogs-plus-codex-code.md)

Use this runbook when context is split between LLM dialogs and an existing codebase.

## Goal

Build one DB-authoritative project memory where code facts dominate and dialogs provide rationale.

## Steps

1. Extract current facts from code, tests, docs, and repository structure.
2. Add relevant dialog context as supporting source.
3. Build a full `# FILE:` bundle.
4. Capture via MCP:

```text
kb_capture_project_bundle(project_id="proj-existing", bundle_text="<full # FILE bundle>")
```

5. Validate deterministic readers:

```text
kb_project_status(project_id="proj-existing")
kb_get_project_overview(project_id="proj-existing")
kb_get_decisions(project_id="proj-existing")
kb_get_components(project_id="proj-existing")
kb_get_graph_projection(project_id="proj-existing")
```

6. If needed, run readiness diagnostics:

```text
kb_project_readiness(project_id="proj-existing")
kb_shadow_diagnostics(project_id="proj-existing")
```

## ChatGPT Prompt

Use this prompt to build a strict `# FILE:` bundle from dialogs + repository facts:

```text
You are preparing a KnowledgeHelper canonical update bundle from (a) chat history and (b) repository facts.

Priority rules:
1) Codebase facts override chat claims when they conflict.
2) Unverified chat claims must be marked as `unknown`.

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
3) Do not invent facts.
4) Keep IDs stable and machine-friendly (`dec-001`, `task-001`, `cmp-001`, etc.).
5) Record source provenance in `08_source_map.md` for code vs dialog evidence.

Input:
- project_id: <PROJECT_ID>
- dialog transcript: <PASTE CHAT HERE>
- code facts summary: <PASTE FACTS HERE>
```
## Rule

Do not edit `knowledge_base` directly from external repositories.