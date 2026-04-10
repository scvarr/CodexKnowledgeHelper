# Branch Workflow

> English version: [docs/08-branch-workflow.md](../docs/08-branch-workflow.md)

Используй этот runbook для branch-layer execution state, изолированного от canonical truth.

## Основные Tools

- `kb_create_branch(project_id, branch_id, git_branch_name, ...)`
- `kb_set_branch_status(project_id, branch_id, status)`
- `kb_list_work_branches(project_id)`
- `kb_get_branch_state(project_id, branch_id)`
- `kb_get_branch_notes(project_id, branch_id)`
- `kb_get_branch_tasks(project_id, branch_id)`
- `kb_get_branch_bootstrap(project_id, branch_id)`

## Правило

Факты branch-слоя не промотируются автоматически в canonical project memory.