# New Project From Scratch

> Russian version: [ru-docs/03-new-project-from-scratch.md](../ru-docs/03-new-project-from-scratch.md)

Use this runbook to start a new Codex-assisted project with DB-first memory from day one.

## Goal

Create project record, bootstrap workspace, and enter normal loop: `rehydrate -> work -> sync -> prune`.

## Steps

1. Create project in DB:

```text
kb_create_project(project_id="proj-new", title="Project Name")
```

2. Initialize workspace scaffold.
3. Fill initial local context and complete first meaningful step.
4. Capture canonical bundle:

```text
kb_capture_project_bundle(project_id="proj-new", bundle_text="<full # FILE bundle>")
```

5. Validate:

```text
kb_project_status(project_id="proj-new")
kb_project_readiness(project_id="proj-new")
```

## Notes

- Scaffold files are local working artifacts.
- Canonical truth is always in PostgreSQL.