# Project Operating Model

- PostgreSQL хранит canonical project truth.
- `knowledge_base/{project_id}` хранит generated markdown projection и audit trail representation.
- Graph runtime PostgreSQL-native (`GRAPH_RUNTIME_BACKEND=postgres`).
- Локальный Codex-репозиторий является execution snapshot.
- Bootstrap нужен для materialize/rehydrate локальной projection из KB.
- Minimal local working set важнее локального архива.
- После каждого meaningful step рабочая проекция синхронизируется обратно через MCP update path.
- После sync локальная проекция может быть сокращена через prune.

## Role Split

- `knowledge_base/proj-codex-bootstrap`
  - generated projection and audit-friendly example, not canonical writable truth
- `scaffold_templates/codex-bootstrap`
  - starter files, orchestration script и минимальная локальная структура