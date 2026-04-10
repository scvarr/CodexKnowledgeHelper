# Обновление Базы Знаний

> English version: [docs/04-update-knowledge-base.md](../docs/04-update-knowledge-base.md)

Используй этот runbook после meaningful step, чтобы обновлять только изменённые canonical sections.

## Основной Write Path

```text
kb_apply_update_bundle(project_id="...", bundle_text="<changed # FILE blocks>")
```

Этот путь:

- сохраняет audit copy,
- применяет DB mutation,
- перерендеривает projection.

## Обязательный Gate

Перед update:

```text
kb_project_status(project_id="...")
```

Если gate не проходит, сначала восстанови состояние стека.

## Стандартный Цикл

1. Обнови локальный working snapshot.
2. Собери changed canonical bundle.
3. Примени через `kb_apply_update_bundle`.
4. Проверь telemetry и deterministic readers.
5. Выполни prune.

## Правило

Direct DB writes вне `kb_*` mutation tools запрещены.