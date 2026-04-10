# External Codex Quickstart

> English version: [docs/EXTERNAL_CODEX_QUICKSTART.md](../docs/EXTERNAL_CODEX_QUICKSTART.md)

Единая точка входа для внешних Codex-проектов, использующих KnowledgeHelper как long-term memory.

## Rehydrate Flow

1. Используй rehydrate prompt template.
2. Вызови `kb_project_status`, `kb_project_readiness` и `kb_bootstrap_projection`.
3. Materialize минимальный local working projection.

## Sync Flow

1. Используй sync prompt template.
2. Собери changed-only bundle.
3. Запусти preflight:
   - `python scripts/bootstrap_workspace.py validate-bundle --project-id "<project_id>" --bundle-file <bundle.md>`
4. Примени через `kb_apply_update_bundle`.
5. Выполни prune локальных файлов.

## Graph-By-Exception

- По умолчанию не включай `graph_entities*`/`graph_relations*`.
- Включай graph только при семантических изменениях графа.
- Для `graph_relations` используй structured поля `Source/Relation/Target`, а не free-form `A -> rel -> B`.

## Правила

- Нельзя писать напрямую в `knowledge_base` из внешнего workspace.
- Для canonical mutations используй MCP tools.

## Удалить тестовый проект (безопасно сначала)

```powershell
# Только preview
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"

# Применить удаление
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```