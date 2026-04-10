---
name: kb-sync-to-lightrag
description: Synchronize changed canonical KnowledgeHelper markdown files into LightRAG using changed-only sync. Use after canonical files changed or after apply_knowledge_update.py was run without --sync.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Sync To LightRAG

Use this template when DB-backed project memory changed and the LightRAG index must be updated.
For normal external-project updates, prefer `kb_apply_update_bundle(..., sync=True)`. Use this skill for manual edits, recovery, or verification.

## Workflow

1. Confirm the project exists in DB with `kb_project_status(project_id)`.
2. Run tests or at least validate changed projection inputs if parser/MCP code changed.
3. If the update was applied with `apply_knowledge_update.py --sync`, reuse that sync result.
4. Otherwise use `lightrag_sync_changed_project(project_id)` for updates after the initial ingest.
5. Capture the returned `track_id` from `ingest_response.track_id`.
6. Poll `lightrag_track_status(track_id)` until every changed document is `processed`.
7. If a document fails because of input size, split that section further instead of deleting content.
8. Verify with `lightrag_query_context` using the project id and the changed topic.

## Rules

Do not run full reingest for routine updates. Use changed-only sync.

