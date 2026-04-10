# Р”РёР°Р»РѕРіРё РџР»СЋСЃ РЎСѓС‰РµСЃС‚РІСѓСЋС‰РёР№ РљРѕРґ

> English version: [docs/02-dialogs-plus-codex-code.md](../docs/02-dialogs-plus-codex-code.md)

РСЃРїРѕР»СЊР·СѓР№ СЌС‚РѕС‚ runbook, РєРѕРіРґР° РєРѕРЅС‚РµРєСЃС‚ РїСЂРѕРµРєС‚Р° СЂР°СЃРїСЂРµРґРµР»РµРЅ РјРµР¶РґСѓ LLM-РґРёР°Р»РѕРіР°РјРё Рё СЃСѓС‰РµСЃС‚РІСѓСЋС‰РµР№ РєРѕРґРѕРІРѕР№ Р±Р°Р·РѕР№.

## Р¦РµР»СЊ

РЎРѕР±СЂР°С‚СЊ РµРґРёРЅСѓСЋ DB-authoritative project memory, РіРґРµ С„Р°РєС‚С‹ РёР· РєРѕРґР° РїСЂРёРѕСЂРёС‚РµС‚РЅРµРµ, Р° РґРёР°Р»РѕРіРё РґР°СЋС‚ rationale.

## РЁР°РіРё

1. РР·РІР»РµРєРё Р°РєС‚СѓР°Р»СЊРЅС‹Рµ С„Р°РєС‚С‹ РёР· РєРѕРґР°, С‚РµСЃС‚РѕРІ Рё docs.
2. Р”РѕР±Р°РІСЊ СЂРµР»РµРІР°РЅС‚РЅС‹Рµ РґРёР°Р»РѕРіРё РєР°Рє supporting source.
3. РЎРѕР±РµСЂРё РїРѕР»РЅС‹Р№ `# FILE:` bundle.
4. РџСЂРёРјРµРЅРё capture:

```text
kb_capture_project_bundle(project_id="proj-existing", bundle_text="<full # FILE bundle>")
```

5. РџСЂРѕРІРµСЂСЊ deterministic readers:

```text
kb_project_status(project_id="proj-existing")
kb_get_project_overview(project_id="proj-existing")
kb_get_decisions(project_id="proj-existing")
kb_get_components(project_id="proj-existing")
kb_get_graph_projection(project_id="proj-existing")
```

6. РџСЂРё РЅРµРѕР±С…РѕРґРёРјРѕСЃС‚Рё Р·Р°РїСѓСЃС‚Рё readiness diagnostics:

```text
kb_project_readiness(project_id="proj-existing")
kb_shadow_diagnostics(project_id="proj-existing")
```

## РџСЂР°РІРёР»Рѕ

РР· РІРЅРµС€РЅРёС… СЂРµРїРѕР·РёС‚РѕСЂРёРµРІ РЅРµР»СЊР·СЏ РЅР°РїСЂСЏРјСѓСЋ СЂРµРґР°РєС‚РёСЂРѕРІР°С‚СЊ `knowledge_base`.
## ChatGPT Prompt

```text
Собери canonical KnowledgeHelper bundle из диалога и фактов из кода.

Правила приоритета:
1) Факты из кода приоритетнее утверждений из диалога.
2) Неподтверждённые утверждения помечай как `unknown`.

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
3) Не выдумывай факты.
4) Используй стабильные id (`dec-001`, `task-001`, `cmp-001`).
5) В `08_source_map.md` явно разделяй источники: code/dialog.

Вход:
- project_id: <PROJECT_ID>
- диалог: <PASTE CHAT HERE>
- факты из кода: <PASTE FACTS HERE>
```