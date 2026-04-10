# AI Workflow

Quickstart:

- `docs/EXTERNAL_CODEX_QUICKSTART.md`

## 1. Cold Start

- Поднять минимальный scaffold.
- Определить первый meaningful step.
- После первого структурированного шага выполнить `kb_capture_project_bundle`.

## 2. Rehydrate From KB

- Проверить проект через `kb_project_status(project_id)`.
- При необходимости проверить readiness через `kb_project_readiness(project_id)`.
- Получить минимальную projection через `kb_bootstrap_projection(project_id)`.
- Сохранить projection во временный JSON-файл.
- Materialize локальный working set:
  - `python scripts/rehydrate_from_projection.py --projection-file ...`
- Helper потребляет MCP output и делегирует в low-level `bootstrap_workspace.py rehydrate`.

## 3. Work

- Работать только в рамках active task и current focus.
- При нехватке контекста добирать его из deterministic readers или LightRAG по demand.
- Не materialize исторический архив по умолчанию.

## 4. Sync

- После meaningful step собрать canonical update bundle:
  - `python scripts/bootstrap_workspace.py sync --project-id "..."`.
- Применить bundle через `kb_apply_update_bundle`.
- Bundle обновляет canonical bootstrap projection slice `09_bootstrap_projection/...`.
- Для внешней Codex-сессии использовать prompt-template:
  - `ai/prompts/sync_after_meaningful_step_template.md`

## 5. Prune

- После sync запустить:
  - `python scripts/bootstrap_workspace.py prune`
- Локально оставлять только core files, active task и active ADR при необходимости.
