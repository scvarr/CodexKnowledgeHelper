# Project Operating Model

> Russian version: [ru-docs/PROJECT_OPERATING_MODEL.md](../ru-docs/PROJECT_OPERATING_MODEL.md)

## Core Model

- PostgreSQL stores canonical project truth.
- `knowledge_base/{project_id}` is generated projection and audit representation.
- Graph runtime is PostgreSQL-native (`GRAPH_RUNTIME_BACKEND=postgres`).
- Local Codex repository is an execution snapshot.

## Bootstrap and Sync

- Bootstrap materializes local working projection from KB.
- After each meaningful step, sync back through MCP update path.
- After sync, prune local projection to keep active working set only.

## Practical Rule

Minimal local working set is preferred over local archive completeness.
