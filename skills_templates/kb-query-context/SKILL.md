---
name: kb-query-context
description: Query project context from the LightRAG derived index through KnowledgeHelper MCP tools. Use when Codex needs project memory, decisions, backlog, components, or references from an indexed project.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Query Context

Use this template when Codex needs project context from the LightRAG derived index.

## Workflow

1. Prefer `lightrag_query_context` over `lightrag_query` when using results as working evidence.
2. Include the exact `project_id` in the query.
3. Use `mode="mix"` by default.
4. Ask for references and chunk content when debugging retrieval quality.
5. Treat LightRAG output as derived context and verify important facts against deterministic DB-backed readers when editing.
6. If LightRAG returns stale data from an external project, prepare changed FILE blocks and call `kb_apply_update_bundle`.
7. Use `kb_project_status(project_id)` when you need to confirm canonical/audit state before querying.

