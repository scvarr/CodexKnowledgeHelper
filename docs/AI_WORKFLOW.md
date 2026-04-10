# AI Workflow

> Russian version: [ru-docs/AI_WORKFLOW.md](../ru-docs/AI_WORKFLOW.md)

## Cold Start

1. Create minimal scaffold.
2. Complete first meaningful step.
3. Capture canonical bundle with `kb_capture_project_bundle`.

## Rehydrate

```text
kb_project_status(project_id)
kb_project_readiness(project_id)
kb_bootstrap_projection(project_id)
python scripts/rehydrate_from_projection.py --projection-file <path>
```

## Work Loop

- Stay inside active task and current focus.
- Pull missing context from deterministic readers.
- Avoid materializing full history by default.

## Sync

```text
kb_apply_update_bundle(project_id, bundle_text)
```

Then validate and prune local snapshot.