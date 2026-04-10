# Use From External Projects

> Russian version: [ru-docs/05-use-from-external-projects.md](../ru-docs/05-use-from-external-projects.md)

Use this guide when coding happens in another repository while long-term memory stays in KnowledgeHelper.

## Model

- PostgreSQL stores canonical truth.
- `knowledge_base/{project_id}` is generated projection.
- External workspace keeps task-focused execution snapshot only.

## Start Modes

### Cold start

- Prepare scaffold in external repo.
- Complete first meaningful step.
- Capture full canonical bundle.

### Rehydrate from KB

```text
kb_project_status(project_id)
kb_project_readiness(project_id)
kb_bootstrap_projection(project_id)
python scripts/rehydrate_from_projection.py --projection-file <path>
```

## Sync Back

After meaningful step:

1. Build changed bundle.
2. Apply via `kb_apply_update_bundle`.
3. Validate deterministic reads.
4. Prune local snapshot.

## Keep Local Minimal

Keep only active context files, active task, and required ADR.