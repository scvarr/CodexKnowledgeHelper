---
name: kb-query-context
description: Query project context from deterministic KnowledgeHelper MCP readers. Use when Codex needs project memory, decisions, backlog, components, links, and next steps.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Query Context

Use this template when Codex needs project context from canonical DB-backed readers.

## Workflow

1. Start with `kb_project_status(project_id)` and `kb_get_project_overview(project_id)`.
2. Pull focused slices: `kb_get_active_tasks`, `kb_get_decisions`, `kb_get_components`, `kb_get_links`, `kb_get_next_steps`.
3. Use `kb_get_source_refs` when source traceability is required.
4. If context is stale, prepare changed FILE blocks and call `kb_apply_update_bundle`.