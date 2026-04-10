# Update Knowledge Base

> Russian version: [ru-docs/04-update-knowledge-base.md](../ru-docs/04-update-knowledge-base.md)

Use this runbook after a meaningful step to update only changed canonical sections.

## Primary Write Path

```text
kb_apply_update_bundle(project_id="...", bundle_text="<changed # FILE blocks>")
```

This path:

- stores audit copy,
- applies DB mutation,
- re-renders projection,
- triggers deterministic LightRAG graph sync.

## Required Gate

Before update:

```text
lightrag_health()
kb_project_status(project_id="...")
```

If gate fails, restore stack health first.

## Standard Loop

1. Update local working snapshot.
2. Build changed canonical bundle.
3. Apply via `kb_apply_update_bundle`.
4. Validate telemetry and deterministic readers.
5. Prune local snapshot.

## Rule

Direct DB writes outside `kb_*` mutation tools are prohibited.