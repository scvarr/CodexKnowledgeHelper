# `/ai`

`/ai` хранит минимальный локальный working snapshot проекта. Canonical memory живет в PostgreSQL через KnowledgeHelper; `knowledge_base/{project_id}` является generated projection и audit layer.

## Start Modes

1. `cold start`
   - Поднять scaffold.
   - Сделать первый meaningful step.
   - Зафиксировать canonical bundle через `kb_capture_project_bundle`.
2. `rehydrate from KB`
   - Проверить проект через `kb_project_status`.
   - При необходимости проверить `kb_project_readiness`.
   - Получить projection через `kb_bootstrap_projection`.
   - Сохранить projection во временный JSON-файл.
   - Materialize локальный working set через `python scripts/rehydrate_from_projection.py --projection-file <path>`.

### Rehydrate Example

```text
kb_project_status(project_id="proj-my-game")
kb_project_readiness(project_id="proj-my-game")
kb_bootstrap_projection(project_id="proj-my-game")
save projection to .codex/tmp/proj-my-game-bootstrap-projection.json
python scripts/rehydrate_from_projection.py --projection-file .codex/tmp/proj-my-game-bootstrap-projection.json
```

Готовые prompt templates:

- `ai/prompts/rehydrate_from_kb_template.md`
- `ai/prompts/sync_after_meaningful_step_template.md`

Единый quickstart:

- `docs/EXTERNAL_CODEX_QUICKSTART.md`

## Keep Local

- `AGENTS.md`
- `README_AI.md`
- `ai/context/project_memory_manifest.md`
- `ai/context/next_steps.md`
- `ai/artifacts/RepoMap.md`
- активную задачу
- активный ADR при необходимости

## Do Not Materialize By Default

- исторические задачи
- старые ADR
- устаревшие ветки
- полный диалоговый архив
- старые альтернативы

## Loop

1. `rehydrate`
2. `work`
3. `sync`
4. `auto-rehydrate`
5. `prune`

## Sync

- После meaningful step собрать canonical update bundle:
  - `python scripts/bootstrap_workspace.py sync --project-id "..."`.
- Применить bundle через `kb_apply_update_bundle`.
- `kb_apply_update_bundle` now auto-rehydrates local `/ai` when mutation affects `09_bootstrap_projection` or `00_project`.
- Response telemetry includes:
  - `auto_rehydrate_executed`
  - `auto_rehydrate_projection_path`
  - `auto_rehydrate_updated_ai_files`
  - `auto_rehydrate_error`
- Local `ai/...` files не являются canonical KB files напрямую; sync пишет canonical projection slice `09_bootstrap_projection/...`.
- `bootstrap_workspace.py rehydrate --projection-json ...` и `rehydrate_from_projection.py` остаются helper/fallback path, не primary write/read API.

## Editing Safety (Windows)

- При проблемах кодировки/EOL используйте `skills/safe-file-edit-windows/SKILL.md`.
- Если `apply_patch` не применяется из-за mismatch контекста, не делайте многократные ретраи.
- Делайте full rewrite файла в UTF-8 without BOM с безопасной записью:
  - `[System.IO.File]::WriteAllText(path, text, [System.Text.UTF8Encoding]::new($false))`.