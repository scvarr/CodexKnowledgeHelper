---
name: kb-capture-project
description: Create the first KnowledgeHelper structured bundle for a project from LLM dialogs, an external Codex project, README/docs/tests, or current project context. Use when a project does not yet have a canonical knowledge base entry in PostgreSQL.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Capture Project

Use this template inside an external Codex project when you need to create the first KnowledgeHelper bundle for that project.

## Workflow

1. Inspect current project files, README, docs, tests, and conversation context.
2. Produce a structured bundle only with `# FILE: <filename>` blocks.
3. Use standard logical files: `00_project.md`, `03_decisions.md`, `04_hypotheses.md`, `05_backlog.md`, `06_components.md`, `07_links.md`, `08_source_map.md`, `graph_entities.md`, `graph_relations.md`.
4. Keep stable IDs such as `dec-001`, `task-001`, `component-001`.
5. Mark missing facts as `не указано`; do not invent project history.
6. If the project does not yet exist in DB, create it first with `kb_create_project(project_id="<project_id>", title="<title>")`.
7. Call `kb_capture_project_bundle(project_id="<project_id>", bundle_text="<full bundle>")`.

## Rules

- Direct DB edits are forbidden (`SQL`, `psql`, ORM mutations outside `kb_*` tools).
- Canonical memory changes are allowed only through KnowledgeHelper MCP `kb_*` tools.
- Bundle/markdown/json artifacts must be UTF-8 **without BOM**.

## Prompt

```text
Сформируй structured bundle для KnowledgeHelper по текущему проекту.
Ответ должен состоять только из блоков "# FILE: <filename>".
Не добавляй пояснения вне FILE-блоков.
Сохраняй stable IDs и явно помечай неизвестное как "не указано".
```