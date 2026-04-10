---
name: kb-capture-project
description: Create the first KnowledgeHelper structured bundle for a project from LLM dialogs, an external Codex project, README/docs/tests, or current project context. Use when a project does not yet have a canonical knowledge base entry in PostgreSQL.
---
# Языковое правило

- Все сообщения агента пользователю — только на русском языке.
- Исключения: код, команды, пути, идентификаторы, API/tool names и обязательные форматные блоки (# FILE: ..., JSON/TOML/CLI output) не переводятся.

# KB Capture Project

Use this template inside an external Codex project when you need to create the first KnowledgeHelper bundle for that project.

## Workflow

1. Inspect the current project files, README, docs, tests, open task notes, and conversation context available in the current Codex session.
2. Produce a structured bundle only with `# FILE: <filename>` blocks.
3. Use the standard logical files: `00_project.md`, `03_decisions.md`, `04_hypotheses.md`, `05_backlog.md`, `06_components.md`, `07_links.md`, `08_source_map.md`, `graph_entities.md`, `graph_relations.md`.
4. Keep stable IDs such as `dec-001`, `task-001`, and `component-001`.
5. Mark missing facts as `РЅРµ СѓРєР°Р·Р°РЅРѕ`; do not invent project history.
6. If the project does not yet exist in DB, create it first with `kb_create_project(project_id="<project_id>", title="<title>")`.
7. Call `kb_capture_project_bundle(project_id="<project_id>", bundle_text="<full bundle>")` through the KnowledgeHelper MCP server.
8. If MCP is unavailable or failing, stop and restore MCP first before continuing.

## Rules

- Direct DB edits are forbidden (`SQL`, `psql`, ORM mutations outside `kb_*` tools).
- After capture, all further updates should follow `rehydrate -> work -> sync(apply) -> auto-rehydrate -> prune`.
- Canonical memory changes are allowed only through KnowledgeHelper MCP `kb_*` tools.
- Do not continue capture or apply flows until MCP health is restored.
- Bundle/markdown/json artifacts must be UTF-8 **without BOM**.
- Avoid PowerShell `Set-Content` default encoding for bundle artifacts.
- Windows-safe write pattern: `[System.IO.File]::WriteAllText(path, text, [System.Text.UTF8Encoding]::new($false))`.
- Python write pattern remains `Path(...).write_text(text, encoding="utf-8")`.

## Prompt

```text
РЎС„РѕСЂРјРёСЂСѓР№ structured bundle РґР»СЏ KnowledgeHelper/LightRAG РїРѕ С‚РµРєСѓС‰РµРјСѓ РїСЂРѕРµРєС‚Сѓ.
РћС‚РІРµС‚ РґРѕР»Р¶РµРЅ СЃРѕСЃС‚РѕСЏС‚СЊ С‚РѕР»СЊРєРѕ РёР· Р±Р»РѕРєРѕРІ "# FILE: <filename>".
РќРµ РґРѕР±Р°РІР»СЏР№ РїРѕСЏСЃРЅРµРЅРёСЏ РІРЅРµ FILE-Р±Р»РѕРєРѕРІ.
РЎРѕС…СЂР°РЅСЏР№ stable IDs Рё СЏРІРЅРѕ РїРѕРјРµС‡Р°Р№ РЅРµРёР·РІРµСЃС‚РЅРѕРµ РєР°Рє "РЅРµ СѓРєР°Р·Р°РЅРѕ".
```

After generating the bundle, pass the full text directly to:

```text
kb_capture_project_bundle(project_id="<project_id>", bundle_text="<РїРѕР»РЅС‹Р№ # FILE bundle>")
```

