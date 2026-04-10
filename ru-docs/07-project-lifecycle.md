# Жизненный Цикл И Recovery

> English version: [docs/07-project-lifecycle.md](../docs/07-project-lifecycle.md)

Используй этот runbook для create/import/rebuild/reload/drop операций.

## Основные Tools

- `kb_create_project`
- `kb_import_project`
- `kb_rebuild_project_projection`
- `kb_reload_project`
- `kb_drop_project`

## Правила Безопасности

- Любой destructive path начинай с `dry_run=true`.
- `kb_reload_project` - стандартный re-import path.

## Примечание

`knowledge_base/{project_id}` можно rebuild/delete без потери canonical DB truth.

## CLI Drop Workflow

Локальная команда CLI использует ту же canonical логику удаления, что и `kb_drop_project`.

```powershell
# Безопасный preview (dry-run по умолчанию)
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"

# Выполнить удаление
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```