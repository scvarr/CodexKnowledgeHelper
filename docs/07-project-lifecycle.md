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
## Production Migration Safety (Two-Phase)

1. Phase A - preflight:
   - capture schema snapshot;
   - record row counts for canonical tables (`projects`, `constraints`, `decisions`, `hypotheses`, `backlog_items`, `components`, `links`, `graph_entities`, `graph_relations`, `import_artifacts`, `source_audits`, `source_updates`);
   - create backup and dry-run migration on a copy.
2. Phase B - migration window:
   - apply migration;
   - deploy runtime;
   - run post-migration bootstrap and lifecycle checks.
3. Phase C - verify and rollback readiness:
   - smoke MCP calls (`kb_project_status`, `kb_get_project_overview`, `kb_bootstrap_projection`, `kb_apply_update_bundle`);
   - compare row counts/checksums with preflight baselines;
   - keep rollback SQL and restore plan ready until verification is complete.