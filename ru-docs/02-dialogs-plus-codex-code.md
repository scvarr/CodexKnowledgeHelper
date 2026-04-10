# Диалоги Плюс Существующий Код

> English version: [docs/02-dialogs-plus-codex-code.md](../docs/02-dialogs-plus-codex-code.md)

Используй этот runbook, когда контекст проекта распределен между LLM-диалогами и существующей кодовой базой.

## Цель

Собрать единую DB-authoritative project memory, где факты из кода приоритетнее, а диалоги дают rationale.

## Шаги

1. Извлеки актуальные факты из кода, тестов и docs.
2. Добавь релевантные диалоги как supporting source.
3. Собери полный `# FILE:` bundle.
4. Примени capture:

```text
kb_capture_project_bundle(project_id="proj-existing", bundle_text="<full # FILE bundle>")
```

5. Проверь deterministic readers:

```text
kb_project_status(project_id="proj-existing")
kb_get_project_overview(project_id="proj-existing")
kb_get_decisions(project_id="proj-existing")
kb_get_components(project_id="proj-existing")
kb_get_graph_projection(project_id="proj-existing")
```

6. При необходимости запусти readiness diagnostics:

```text
kb_project_readiness(project_id="proj-existing")
kb_shadow_diagnostics(project_id="proj-existing")
```

## Правило

Из внешних репозиториев нельзя напрямую редактировать `knowledge_base`.