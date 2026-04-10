# Работа Из Внешних Проектов

> English version: [docs/05-use-from-external-projects.md](../docs/05-use-from-external-projects.md)

Используй этот guide, когда код пишется в другом репозитории, а long-term memory хранится в KnowledgeHelper.

## Модель

- PostgreSQL хранит canonical truth.
- `knowledge_base/{project_id}` — generated projection.
- Внешний workspace хранит только task-focused execution snapshot.

## Режимы Старта

### Cold start

- Подготовь scaffold во внешнем репозитории.
- Выполни первый meaningful step.
- Отправь полный canonical bundle.

### Rehydrate from KB

```text
kb_project_status(project_id)
kb_project_readiness(project_id)
kb_bootstrap_projection(project_id)
python scripts/rehydrate_from_projection.py --projection-file <path>
```

## Sync Обратно

После meaningful step:

1. Собери changed bundle.
2. Примени через `kb_apply_update_bundle`.
3. Проверь deterministic reads.
4. Выполни prune локального snapshot.

## Минимальный Local Set

Оставляй только active context files, active task и нужный ADR.