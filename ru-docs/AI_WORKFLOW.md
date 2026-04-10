# AI Workflow

> English version: [docs/AI_WORKFLOW.md](../docs/AI_WORKFLOW.md)

## Cold Start

1. Подними минимальный scaffold.
2. Выполни первый meaningful step.
3. Сделай capture через `kb_capture_project_bundle`.

## Rehydrate

```text
kb_project_status(project_id)
kb_project_readiness(project_id)
kb_bootstrap_projection(project_id)
python scripts/rehydrate_from_projection.py --projection-file <path>
```

## Work Loop

- Работай в рамках active task и current focus.
- Добирай контекст через deterministic readers.
- Не materialize полный архив по умолчанию.

## Sync

```text
kb_apply_update_bundle(project_id, bundle_text)
```

После этого проверь состояние и сделай prune.