---
name: kb-merge-sources
description: Merge multiple KnowledgeHelper source bundles, conversation branches, or draft parses into one canonical project base. Use when several source files describe the same project and need conflict resolution before LightRAG sync.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Merge Sources

Use this template when multiple source bundles or conversation branches must become one canonical project base.
Use KnowledgeHelper as the centralized canonical store even after external project implementation starts.

## Workflow

1. Call `kb_create_merge_draft(project_id="<project_id>", sources_json="<json sources>", code_summary="<summary>")`.
2. Query current canonical memory with `lightrag_query_context`.
3. Compare draft sources, current canonical memory, and current code state.
4. Use priority: current code > current canonical KB > newer dialogs > older dialogs.
5. Preserve existing stable IDs where meaning is unchanged.
6. Put old or unimplemented ideas into hypotheses or links instead of accepted decisions.
7. Produce a final changed FILE bundle for canonical sections only.
8. Apply it with `kb_apply_update_bundle(project_id="<project_id>", bundle_text="<changed FILE blocks>")`.

## Rules

Do not ingest draft sources directly. Do not let MCP perform semantic conflict resolution automatically. The canonical update is the only durable merge result.
Bundle/markdown/json artifacts must be UTF-8 **without BOM**.
Avoid PowerShell `Set-Content` default encoding for bundle artifacts.
Windows-safe write pattern: `[System.IO.File]::WriteAllText(path, text, [System.Text.UTF8Encoding]::new($false))`.
Python write pattern remains `Path(...).write_text(text, encoding="utf-8")`.

