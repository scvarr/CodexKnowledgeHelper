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

## Rule

Do not edit `knowledge_base` directly from external repositories.