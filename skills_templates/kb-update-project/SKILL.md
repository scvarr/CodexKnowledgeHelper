---
name: kb-update-project
description: Prepare a KnowledgeHelper update bundle for an existing project using changed FILE blocks. Use after work in an external Codex project changes decisions, backlog, components, hypotheses, source map, or graph relations.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Update Project

Use this template when a project already has a canonical KnowledgeHelper base and an external Codex project needs to update it.

## Workflow

1. Query deterministic DB-backed readers first: `kb_project_status`, `kb_get_project_overview`, `kb_get_active_tasks`, `kb_get_decisions`, `kb_get_components`.
2. Build an update bundle with only changed/new `# FILE: <relative-path>` blocks.
3. Run preflight:
   - `python scripts/bootstrap_workspace.py validate-bundle --project-id "<project_id>" --bundle-file <path-to-bundle.md>`
4. If preflight passes, call `kb_apply_update_bundle(project_id="<project_id>", bundle_text="<changed FILE blocks>")`.
5. Verify telemetry: `auto_rehydrate_executed`, `auto_rehydrate_projection_path`, `auto_rehydrate_updated_ai_files`, `auto_rehydrate_error`.

## Rules

- Direct DB edits are forbidden (`SQL`, `psql`, ORM mutations outside `kb_*` tools).
- Canonical memory changes are allowed only through KnowledgeHelper MCP `kb_*` tools.
- Preserve stable IDs.
- Bundle/markdown/json artifacts must be UTF-8 **without BOM**.

## Notes

`kb_apply_update_bundle` saves an audit copy in `source_updates/{project_id}`, applies a DB mutation, refreshes the generated projection, and auto-rehydrates local `/ai` when mutation affects `09_bootstrap_projection` or `00_project`.
PostgreSQL remains the source of truth.