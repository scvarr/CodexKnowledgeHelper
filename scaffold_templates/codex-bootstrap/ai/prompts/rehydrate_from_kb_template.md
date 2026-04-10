# Rehydrate From KB Template

Используй этот prompt во внешнем Codex-проекте, когда нужно поднять локальную рабочую projection из KnowledgeHelper.

## Prompt

```text
Нужно rehydrate локальную DB-first projection для проекта <project_id>.

Сделай строго следующие шаги:
1. Вызови `kb_project_status(project_id="<project_id>")`.
2. Убедись, что проект существует в KB.
3. При необходимости вызови `kb_project_readiness(project_id="<project_id>")` и кратко покажи статус readiness.
4. Вызови `kb_bootstrap_projection(project_id="<project_id>")`.
5. Сохрани возвращенный JSON без изменений в файл `.codex/tmp/<project_id>-bootstrap-projection.json`.
6. Запусти:
   python scripts/rehydrate_from_projection.py --projection-file .codex/tmp/<project_id>-bootstrap-projection.json

Требования:
- Не делай sync/apply.
- Не редактируй `knowledge_base` напрямую.
- Не materialize исторический архив задач, ADR и диалогов.
- Если `kb_project_status` показывает, что проекта нет в KB, остановись и сообщи, что нужен cold start через `kb_create_project` и/или `kb_capture_project_bundle`.

Ожидаемый результат:
- локально materialize-ены только минимальные bootstrap-файлы;
- активная задача и активный ADR созданы как stub-файлы, если они есть в projection;
- ответ содержит краткое подтверждение, какой projection file был сохранен, какой rehydrate command был выполнен и какой readiness status был получен, если он запрашивался.
```

## Notes

- Это consumer-side prompt для внешнего workspace.
- MCP call выполняется в Codex-сессии, а не внутри helper script.
- `.codex/tmp/...json` является временным transport artifact.
