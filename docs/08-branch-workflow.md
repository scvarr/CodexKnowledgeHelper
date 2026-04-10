# Branch Workflow

> Russian version: [ru-docs/08-branch-workflow.md](../ru-docs/08-branch-workflow.md)

Use this runbook for branch-layer execution state isolated from canonical truth.

## Main Tools

- `kb_create_branch(project_id, branch_id, git_branch_name, ...)`
- `kb_set_branch_status(project_id, branch_id, status)`
- `kb_list_work_branches(project_id)`
- `kb_get_branch_state(project_id, branch_id)`
- `kb_get_branch_notes(project_id, branch_id)`
- `kb_get_branch_tasks(project_id, branch_id)`
- `kb_get_branch_bootstrap(project_id, branch_id)`

## Rule

Branch facts do not auto-promote into canonical project memory.