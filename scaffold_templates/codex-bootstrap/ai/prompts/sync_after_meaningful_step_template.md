# Sync After Meaningful Step Template

Используй этот prompt во внешнем Codex-проекте, когда после meaningful step нужно обновить DB-backed project memory и сократить локальный working set.

## Prompt

```text
Нужно синхронизировать KB-first projection для проекта <project_id> после meaningful step.

Сделай строго следующие шаги:
1. Убедись, что локальная рабочая projection обновлена:
   - `ai/context/project_memory_manifest.md`
   - `ai/context/current_state.md`
   - `ai/context/active_constraints.md`
   - `ai/context/next_steps.md`
   - активная задача
   - активный ADR, если нужен для следующего шага
2. Если были структурные изменения в репозитории, при необходимости обнови `RepoMap.md`.

3. Выбери один из режимов sync:

   A) Bootstrap-only sync (по умолчанию)
   - Используй, если менялся только локальный working snapshot/контекст.
   - Запусти:
     `python scripts/bootstrap_workspace.py sync --project-id "<project_id>" --output .codex/tmp/<project_id>-bootstrap-update.md`

   B) Canonical structural update
   - Используй, если изменились canonical сущности (`00_project`, `03..08`, `09_bootstrap_projection`, опционально `graph_*`).
   - Собери changed-only bundle с блоками `# FILE: <relative-path>`.
   - По умолчанию НЕ включай `graph_entities*` и `graph_relations*`.
   - Включай graph только при реальных semantic graph изменениях.
   - Для graph используй только structured формат (Source/Relation/Target), без free-form `A -> rel -> B`.

4. Прогони preflight перед apply:
   `python scripts/bootstrap_workspace.py validate-bundle --project-id "<project_id>" --bundle-file .codex/tmp/<project_id>-bootstrap-update.md`
   (для canonical structural update укажи путь к соответствующему bundle)

5. Возьми содержимое bundle и вызови:
   `kb_apply_update_bundle(project_id="<project_id>", bundle_text="<contents of bundle>")`

6. После успешного apply запусти:
   `python scripts/bootstrap_workspace.py prune`

Требования:
- Не редактируй `knowledge_base` напрямую.
- Не переписывай весь архив задач и ADR.
- Если apply не удался, не делай prune и сообщи об ошибке.

Ожидаемый результат:
- в KB обновлены только действительно измененные canonical-секции;
- apply проходит без ручного retry/пересборки graph-блоков;
- локальная projection сокращена до minimal working set.
```

## Notes

- Это consumer-side prompt для внешнего workspace.
- MCP apply выполняется в Codex-сессии, а не внутри local script.
- `.codex/tmp/...md` является временным transport artifact для canonical update bundle.