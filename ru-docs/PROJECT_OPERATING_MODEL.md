# Project Operating Model

> English version: [docs/PROJECT_OPERATING_MODEL.md](../docs/PROJECT_OPERATING_MODEL.md)

## Core Model

- PostgreSQL хранит canonical project truth.
- `knowledge_base/{project_id}` - generated projection и audit representation.
- Graph runtime PostgreSQL-native (`GRAPH_RUNTIME_BACKEND=postgres`).
- Локальный Codex-репозиторий - execution snapshot.

## Bootstrap И Sync

- Bootstrap materialize-ит локальный working projection из KB.
- После каждого meaningful step делается sync обратно через MCP update path.
- После sync локальная проекция сокращается через prune.

## Практическое Правило

Минимальный local working set важнее локальной архивной полноты.