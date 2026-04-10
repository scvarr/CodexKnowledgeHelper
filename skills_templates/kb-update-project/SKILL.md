---
name: kb-update-project
description: Prepare a KnowledgeHelper update bundle for an existing project using changed FILE blocks. Use after work in an external Codex project changes decisions, backlog, components, hypotheses, source map, or graph relations.
---
# Языковое правило

- Все сообщения агента пользователю - только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Update Project

Use this template when a project already has a canonical KnowledgeHelper base and an external Codex project needs to update it.

## Workflow

1. Query deterministic DB-backed readers first: `kb_project_status`, `kb_get_project_overview`, `kb_get_active_tasks`, `kb_get_decisions`, `kb_get_components`.
2. Use `lightrag_query_context` only as a semantic supplement when you need broader recall.
3. Compare retrieved context with the actual project state and current work.
4. Build update bundle with only changed or new `# FILE: <relative-path>` blocks.
5. Run preflight before MCP apply:
   - `python scripts/bootstrap_workspace.py validate-bundle --project-id "<project_id>" --bundle-file <path-to-bundle.md>`
6. If preflight passes, call `kb_apply_update_bundle(project_id="<project_id>", bundle_text="<changed FILE blocks>")`.
7. Verify apply telemetry: `auto_rehydrate_executed`, `auto_rehydrate_projection_path`, `auto_rehydrate_updated_ai_files`, `auto_rehydrate_error`.
8. If MCP is unavailable or failing, stop and restore MCP first before continuing.

## Graph-By-Exception Rule

- Do not include `graph_entities.md` and `graph_relations.md` by default.
- Include graph files only when the meaningful step changes semantic graph structure (new/removed/changed entities or relations).
- For bootstrap/snapshot sync use only `09_bootstrap_projection/*` via:
  - `python scripts/bootstrap_workspace.py sync --project-id "<project_id>" --output .codex/tmp/<project_id>-bootstrap-update.md`

## Graph Format (strict)

If graph changes are needed, use structured records only.

`graph_entities/001.md` example:

```md
## [entity-task-001] MVP sync task
- Type: task

Tracks MVP sync stabilization.
```

`graph_relations/001.md` example:

```md
## [rel-001]
- Source: entity-task-001
- Relation: implements
- Target: entity-component-001

Task implements component hardening.
```

Forbidden format:
- `A -> relation -> B` free-form lines without `Source/Relation/Target` fields.

## Rules

- Direct DB edits are forbidden (`SQL`, `psql`, ORM mutations outside `kb_*` tools).
- Canonical memory changes are allowed only through KnowledgeHelper MCP `kb_*` tools.
- Do not use non-MCP mutation paths while MCP is degraded.
- Preserve stable IDs; add new numbered files for new entities.
- Do not include `project_id`, `knowledge_base`, absolute paths, `../`, delete directives, or rename directives.
- For bootstrap projection updates use only standard `09_bootstrap_projection` files: `manifest.md`, `current_state.md`, `active_constraints.md`, `next_steps.md`, `active_task.md`, `active_adr.md`.
- Bundle/markdown/json artifacts must be UTF-8 **without BOM**.
- Avoid PowerShell `Set-Content` default encoding for bundle artifacts.
- Windows-safe write pattern: `[System.IO.File]::WriteAllText(path, text, [System.Text.UTF8Encoding]::new($false))`.
- Python write pattern remains `Path(...).write_text(text, encoding="utf-8")`.

## Prompt

```text
Обнови KnowledgeHelper-базу для проекта <project_id> по текущему состоянию проекта.

Требования:
- Верни только измененные или новые canonical-секции.
- По умолчанию НЕ включай graph_entities и graph_relations.
- Включай graph_* только при реальных изменениях семантического графа.
- Если graph_* включен, используй только structured формат с Source/Relation/Target.
- Перед kb_apply_update_bundle прогоняй preflight через bootstrap_workspace.py validate-bundle.
- Ответ должен состоять только из блоков "# FILE: <relative-path>".
- Каждый блок должен содержать полный новый текст файла.
- Не переписывай всю базу.
- Сохраняй stable IDs.
- Не используй пути с project_id, knowledge_base, абсолютные пути или "../".
```

## Notes

`kb_apply_update_bundle` saves an audit copy in `source_updates/{project_id}`, applies a DB mutation, refreshes the generated projection, syncs LightRAG by default, and auto-rehydrates local `/ai` when mutation affects `09_bootstrap_projection` or `00_project`. PostgreSQL remains the source of truth; LightRAG is a derived index.