# Project Lifecycle and Recovery

> Russian version: [ru-docs/07-project-lifecycle.md](../ru-docs/07-project-lifecycle.md)

Use this runbook for create/import/rebuild/reload/drop operations.

## Main Tools

- `kb_create_project`
- `kb_import_project`
- `kb_rebuild_project_projection`
- `kb_reload_project`
- `kb_drop_project`
- `python scripts/bootstrap_workspace.py drop-project`

## Safety Rules

- Start destructive operations with `dry_run=true`.
- `kb_reload_project` is the standard re-import path.
- `delete_lightrag=true` removes only derived LightRAG runtime state.

## Notes

`knowledge_base/{project_id}` can be rebuilt/deleted without losing canonical DB truth.

## CLI Drop Workflow

The local CLI command delegates to the same canonical lifecycle deletion logic as `kb_drop_project`.

```powershell
# Safe preview (default dry-run)
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"

# Execute destructive deletion
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```
