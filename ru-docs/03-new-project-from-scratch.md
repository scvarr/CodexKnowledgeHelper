# Новый Проект С Нуля

> English version: [docs/03-new-project-from-scratch.md](../docs/03-new-project-from-scratch.md)

Используй этот runbook для старта нового Codex-assisted проекта с DB-first memory.

## Цель

Создать проект в DB, поднять scaffold и перейти в цикл `rehydrate -> work -> sync -> prune`.

## Шаги

1. Создай project record:

```text
kb_create_project(project_id="proj-new", title="Project Name")
```

2. Инициализируй workspace scaffold.
3. Выполни первый meaningful step.
4. Зафиксируй canonical bundle:

```text
kb_capture_project_bundle(project_id="proj-new", bundle_text="<full # FILE bundle>")
```

5. Проверь состояние:

```text
kb_project_status(project_id="proj-new")
kb_project_readiness(project_id="proj-new")
```

## Примечание

Scaffold-файлы — локальные артефакты, canonical truth всегда в PostgreSQL.