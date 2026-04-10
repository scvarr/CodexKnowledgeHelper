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
- `kb_reload_project` - СЃС‚Р°РЅРґР°СЂС‚РЅС‹Р№ re-import path.

## РџСЂРёРјРµС‡Р°РЅРёРµ

`knowledge_base/{project_id}` РјРѕР¶РЅРѕ rebuild/delete Р±РµР· РїРѕС‚РµСЂРё canonical DB truth.

## CLI Drop Workflow

Р›РѕРєР°Р»СЊРЅР°СЏ РєРѕРјР°РЅРґР° CLI РёСЃРїРѕР»СЊР·СѓРµС‚ С‚Сѓ Р¶Рµ canonical Р»РѕРіРёРєСѓ СѓРґР°Р»РµРЅРёСЏ, С‡С‚Рѕ Рё `kb_drop_project`.

```powershell
# Р‘РµР·РѕРїР°СЃРЅС‹Р№ preview (dry-run РїРѕ СѓРјРѕР»С‡Р°РЅРёСЋ)
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"

# Р’С‹РїРѕР»РЅРёС‚СЊ СѓРґР°Р»РµРЅРёРµ
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```
## Production Migration Safety (Two-Phase)

1. Phase A - preflight:
   - capture schema snapshot;
   - record row counts for canonical tables (`projects`, `constraints`, `decisions`, `hypotheses`, `backlog_items`, `components`, `links`, `graph_entities`, `graph_relations`, `import_artifacts`, `source_audits`, `source_updates`);
   - create backup and dry-run migration on a copy.
2. Phase B - migration window:
   - apply migration;
   - deploy runtime;
   - run post-migration bootstrap and lifecycle checks.
3. Phase C - verify and rollback readiness:
   - smoke MCP calls (`kb_project_status`, `kb_get_project_overview`, `kb_bootstrap_projection`, `kb_apply_update_bundle`);
   - compare row counts/checksums with preflight baselines;
   - keep rollback SQL and restore plan ready until verification is complete.