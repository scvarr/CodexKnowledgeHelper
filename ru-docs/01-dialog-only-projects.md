# РџСЂРѕРµРєС‚С‹ РўРѕР»СЊРєРѕ РР· Р”РёР°Р»РѕРіРѕРІ

> English version: [docs/01-dialog-only-projects.md](../docs/01-dialog-only-projects.md)

РСЃРїРѕР»СЊР·СѓР№ СЌС‚РѕС‚ runbook, РєРѕРіРґР° РїСЂРѕРµРєС‚ СЃСѓС‰РµСЃС‚РІСѓРµС‚ С‚РѕР»СЊРєРѕ РІ LLM-РґРёР°Р»РѕРіР°С… (Р±РµР· СЂРµРїРѕР·РёС‚РѕСЂРёСЏ).

## Р¦РµР»СЊ

РЎРѕР·РґР°С‚СЊ РєР°РЅРѕРЅРёС‡РµСЃРєСѓСЋ project memory РІ KnowledgeHelper Рё РїСЂРѕРІРµСЂРёС‚СЊ deterministic readers.

## РЁР°РіРё

1. РћРїСЂРµРґРµР»Рё `project_id` (РЅР°РїСЂРёРјРµСЂ: `proj-my-idea`).
2. РЎРѕР±РµСЂРё РїРѕР»РЅС‹Р№ `# FILE:` bundle РёР· РґРёР°Р»РѕРіРѕРІРѕРіРѕ РјР°С‚РµСЂРёР°Р»Р°.
3. РџРµСЂРµРґР°Р№ bundle С‡РµСЂРµР· MCP:

```text
kb_capture_project_bundle(project_id="proj-my-idea", bundle_text="<full # FILE bundle>")
```

4. РџСЂРѕРІРµСЂСЊ canonical state:

```text
kb_project_status(project_id="proj-my-idea")
kb_get_project_overview(project_id="proj-my-idea")
kb_get_active_tasks(project_id="proj-my-idea")
kb_get_decisions(project_id="proj-my-idea")
kb_get_next_steps(project_id="proj-my-idea")
```

## РџСЂРёРјРµС‡Р°РЅРёСЏ

- РљР°РЅРѕРЅРёС‡РµСЃРєР°СЏ truth С…СЂР°РЅРёС‚СЃСЏ РІ PostgreSQL.
- `knowledge_base/{project_id}` вЂ” generated projection.
- Р•СЃР»Рё MCP РІСЂРµРјРµРЅРЅРѕ РЅРµРґРѕСЃС‚СѓРїРµРЅ, CLI/manual import вЂ” С‚РѕР»СЊРєРѕ fallback.
## ChatGPT Prompt

```text
Собери canonical KnowledgeHelper bundle из диалога.

Требования к формату:
1) Верни ТОЛЬКО markdown с блоками `# FILE:`.
2) Обязательно включи файлы:
   - # FILE: 00_project.md
   - # FILE: 03_decisions.md
   - # FILE: 04_hypotheses.md
   - # FILE: 05_backlog.md
   - # FILE: 06_components.md
   - # FILE: 07_links.md
   - # FILE: 08_source_map.md
   - # FILE: 09_bootstrap_projection/manifest.md
3) Не выдумывай факты; если данных нет — пиши `unknown`.
4) Используй стабильные id (`dec-001`, `task-001`, `cmp-001`).

Вход:
- project_id: <PROJECT_ID>
- диалог: <PASTE CHAT HERE>
```