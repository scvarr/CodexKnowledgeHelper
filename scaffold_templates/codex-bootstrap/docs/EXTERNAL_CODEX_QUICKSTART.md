# External Codex Quickstart

Единая точка входа для внешнего Codex-проекта, который использует KnowledgeHelper как long-term project memory.

## Loop

```text
rehydrate -> work -> sync -> validate -> apply -> prune
```

## 1. Rehydrate From KB

Используй prompt-template:

- `ai/prompts/rehydrate_from_kb_template.md`

Короткий flow:

```text
kb_project_status(project_id="proj-my-game")
kb_project_readiness(project_id="proj-my-game")
kb_bootstrap_projection(project_id="proj-my-game")
save projection to .codex/tmp/proj-my-game-bootstrap-projection.json
python scripts/rehydrate_from_projection.py --projection-file .codex/tmp/proj-my-game-bootstrap-projection.json
```

## 2. Work

- работай только в рамках current focus;
- добирай недостающий контекст из deterministic readers / LightRAG;
- держи локальный `/ai` минимальным working snapshot.

## 3. Sync After Meaningful Step

Используй prompt-template:

- `ai/prompts/sync_after_meaningful_step_template.md`

Короткий flow:

```text
python scripts/bootstrap_workspace.py sync --project-id "proj-my-game" --output .codex/tmp/proj-my-game-bootstrap-update.md
python scripts/bootstrap_workspace.py validate-bundle --project-id "proj-my-game" --bundle-file .codex/tmp/proj-my-game-bootstrap-update.md
kb_apply_update_bundle(project_id="proj-my-game", bundle_text="<contents of .codex/tmp/proj-my-game-bootstrap-update.md>")
python scripts/bootstrap_workspace.py prune
```

### Graph-by-exception

- По умолчанию не включай `graph_entities*` и `graph_relations*` в update bundle.
- Добавляй graph-файлы только при реальном изменении semantic graph структуры.
- Для graph relations используй только structured поля (`Source`, `Relation`, `Target`), без free-form строк `A -> rel -> B`.

## 4. Boundaries

- `kb_bootstrap_projection` и `kb_apply_update_bundle` вызываются из Codex/MCP.
- `rehydrate_from_projection.py` только materialize локальную projection.
- `bootstrap_workspace.py sync` только собирает canonical bundle.
- `bootstrap_workspace.py validate-bundle` делает preflight проверку до MCP apply.
- `bootstrap_workspace.py prune` только сокращает локальный snapshot.
- Нельзя писать напрямую в `knowledge_base` из внешнего проекта.

## 5. Drop Test Project (Safe First)

```text
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```