---
name: kb-merge-sources
description: Merge multiple KnowledgeHelper source bundles, conversation branches, or draft parses into one canonical project base. Use when several source files describe the same project and need conflict resolution before canonical apply.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Merge Sources

Use this template when multiple source bundles or conversation branches must become one canonical project base.

## Workflow

1. Call `kb_create_merge_draft(project_id="<project_id>", sources_json="<json sources>", code_summary="<summary>")`.
2. Query current canonical state with deterministic readers (`kb_get_project_overview`, `kb_get_decisions`, `kb_get_active_tasks`, `kb_get_components`).
3. Compare draft sources, canonical memory, and current code state.
4. Use priority: current code > current canonical KB > newer dialogs > older dialogs.
5. Preserve existing stable IDs where meaning is unchanged.
6. Produce a final changed FILE bundle for canonical sections only.
7. Apply it with `kb_apply_update_bundle(project_id="<project_id>", bundle_text="<changed FILE blocks>")`.