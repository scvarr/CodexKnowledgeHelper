# RepoMap

## Формат

- Дерево файлов.
- Краткое назначение ключевых директорий.
- TODO-секции для будущего расширения.
- Без перегруза деталями, с сохранением читаемости.

## Дерево

```text
+-- ai/
|   +-- adr/
|   |   +-- ADR-0001-bootstrap.md
|   |   +-- ADR-0002-kb-first-bootstrap.md
|   |   \-- adr_template.md
|   +-- artifacts/
|   |   +-- ChangeLog_AI.md
|   |   +-- ModuleTree.md
|   |   +-- Plan.json
|   |   \-- RepoMap.md
|   +-- context/
|   |   +-- active_constraints.md
|   |   +-- current_state.md
|   |   +-- current_task.md
|   |   +-- next_steps.md
|   |   \-- project_memory_manifest.md
|   +-- plans/
|   +-- prompts/
|   |   +-- architecture_exploration_template.md
|   |   +-- artifact_update_template.md
|   |   +-- codex_task_template.md
|   |   +-- context_resume_template.md
|   |   \-- mini_pr_template.md
|   +-- reports/
|   +-- reviews/
|   +-- schemas/
|   +-- snippets/
|   \-- tasks/
|       +-- items/
|       +-- active.md
|       +-- backlog.md
|       +-- done.md
|       \-- task_template.md
+-- docs/
|   +-- AI_WORKFLOW.md
|   \-- PROJECT_OPERATING_MODEL.md
+-- scripts/
|   +-- bootstrap_workspace.py
|   +-- generate_ai_artifacts.py
|   +-- new_adr.py
|   +-- new_task.py
|   +-- repo_map.py
|   \-- update_repo_map.py
+-- skills/
|   +-- adr-management/
|   |   \-- SKILL.md
|   +-- artifact-discipline/
|   |   \-- SKILL.md
|   +-- artifact-refresh/
|   |   \-- SKILL.md
|   +-- context-recovery/
|   |   \-- SKILL.md
|   +-- mini-pr/
|   |   \-- SKILL.md
|   +-- repo-maintenance/
|   |   \-- SKILL.md
|   \-- task-bootstrap/
|       \-- SKILL.md
+-- AGENTS.md
\-- README_AI.md
```

## Ключевые директории

- `AGENTS.md` — короткие правила работы в репозитории
- `ai` — контекст, задачи, артефакты и шаблоны для AI-assisted работы
- `docs` — краткие инструкции по процессу и модели работы
- `README_AI.md` — быстрый вход в AI-структуру проекта
- `scripts` — служебные CLI-скрипты для поддержки bootstrap
- `skills` — прикладные навыки для типовых AI-процедур

## TODO

- Добавить заметки по нетривиальным зонам репозитория.
- Обновлять после структурных изменений.
- Не превращать карту в подробную документацию.
