# Р–РёР·РЅРµРЅРЅС‹Р№ Р¦РёРєР» Р Recovery

> English version: [docs/07-project-lifecycle.md](../docs/07-project-lifecycle.md)

РСЃРїРѕР»СЊР·СѓР№ СЌС‚РѕС‚ runbook РґР»СЏ create/import/rebuild/reload/drop РѕРїРµСЂР°С†РёР№.

## РћСЃРЅРѕРІРЅС‹Рµ Tools

- `kb_create_project`
- `kb_import_project`
- `kb_rebuild_project_projection`
- `kb_reload_project`
- `kb_drop_project`

## РџСЂР°РІРёР»Р° Р‘РµР·РѕРїР°СЃРЅРѕСЃС‚Рё

- Р›СЋР±РѕР№ destructive path РЅР°С‡РёРЅР°Р№ СЃ `dry_run=true`.
- `kb_reload_project` вЂ” СЃС‚Р°РЅРґР°СЂС‚РЅС‹Р№ re-import path.
- `delete_lightrag=true` СѓРґР°Р»СЏРµС‚ С‚РѕР»СЊРєРѕ derived LightRAG runtime state.

## РџСЂРёРјРµС‡Р°РЅРёРµ

`knowledge_base/{project_id}` РјРѕР¶РЅРѕ rebuild/delete Р±РµР· РїРѕС‚РµСЂРё canonical DB truth.
## CLI Drop Workflow

Локальная команда CLI использует ту же canonical логику удаления, что и `kb_drop_project`.

```powershell
# Безопасный preview (dry-run по умолчанию)
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"

# Выполнить удаление
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```
