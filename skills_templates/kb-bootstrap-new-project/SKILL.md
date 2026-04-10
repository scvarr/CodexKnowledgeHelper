---
name: kb-bootstrap-new-project
description: Start a new Codex-assisted project from the KnowledgeHelper bootstrap scaffold. Use when creating a new project from scratch, applying scaffold_templates/codex-bootstrap, filling AI context, and preparing the first KnowledgeHelper capture.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Bootstrap New Project

Use this template when starting a new Codex-assisted project from the KnowledgeHelper bootstrap scaffold.

## Workflow

1. Copy files from `E:\KnowledgeHelper\scaffold_templates\codex-bootstrap` into the new project.
2. Do not overwrite existing files unless the user explicitly chooses overwrite.
3. Fill the local working snapshot files under `ai/context` and `ai/tasks` with the first meaningful project facts.
4. Create or update ADRs in `ai/adr` for project-specific decisions.
5. Generate a full `# FILE` bundle for canonical sections.
6. If the project is not yet present in DB, create it with `kb_create_project(project_id="<project_id>", title="<title>")`.
7. Call `kb_capture_project_bundle(project_id="<project_id>", bundle_text="<full bundle>")`.
8. Verify the result with `kb_project_status(project_id="<project_id>")` and `kb_project_readiness(project_id="<project_id>")`.
9. Use deterministic DB-backed readers when additional context is needed.

## Rules

- Treat scaffold files as starter templates, not project facts.
- For ongoing updates after bootstrap, follow `rehydrate -> work -> sync(apply) -> auto-rehydrate -> prune`.
- Treat PostgreSQL as the canonical KnowledgeHelper source of truth after capture.
- Treat `knowledge_base/{project_id}` as a generated projection and audit artifact, never as canonical input storage.
- Keep stable IDs for tasks, decisions, components, and hypotheses.
- Direct DB edits are forbidden (`SQL`, `psql`, ORM mutations outside `kb_*` tools).
- Canonical memory changes are allowed only through KnowledgeHelper MCP `kb_*` tools.
- If MCP is unavailable or failing, stop canonical updates and restore MCP first.
- Bundle/markdown/json artifacts must be UTF-8 **without BOM**.