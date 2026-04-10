# Проекты Только Из Диалогов

> English version: [docs/01-dialog-only-projects.md](../docs/01-dialog-only-projects.md)

Используй этот runbook, когда проект существует только в LLM-диалогах (без репозитория).

## Цель

Создать каноническую project memory в KnowledgeHelper и проверить deterministic readers.

## Шаги

1. Определи `project_id` (например: `proj-my-idea`).
2. Собери полный `# FILE:` bundle из диалогового материала.
3. Передай bundle через MCP:

```text
kb_capture_project_bundle(project_id="proj-my-idea", bundle_text="<full # FILE bundle>")
```

4. Проверь canonical state:

```text
kb_project_status(project_id="proj-my-idea")
kb_get_project_overview(project_id="proj-my-idea")
kb_get_active_tasks(project_id="proj-my-idea")
kb_get_decisions(project_id="proj-my-idea")
kb_get_next_steps(project_id="proj-my-idea")
```

## Примечания

- Каноническая truth хранится в PostgreSQL.
- `knowledge_base/{project_id}` — generated projection.
- Если MCP временно недоступен, CLI/manual import — только fallback.