# Onboarding Внешнего Проекта С Нуля

> English version: [docs/09-external-project-onboarding.md](../docs/09-external-project-onboarding.md)

Используй этот runbook, чтобы занести существующий внешний проект в DB-first KnowledgeHelper.

## Шаги

1. Проверь инфраструктуру:

```text
kb_list_projects(status="all")
lightrag_health()
```

2. Если проекта нет, создай его:

```text
kb_create_project(project_id="proj-my-game", title="My Game")
```

3. Собери полный `# FILE` bundle.
4. Выполни capture:

```text
kb_capture_project_bundle(project_id="proj-my-game", bundle_text="<full bundle>")
```

5. Проверь deterministic state:

```text
kb_project_status(project_id="proj-my-game")
kb_get_project_overview(project_id="proj-my-game")
kb_get_active_tasks(project_id="proj-my-game")
kb_get_next_steps(project_id="proj-my-game")
```

6. Проверь readiness:

```text
kb_project_readiness(project_id="proj-my-game")
kb_shadow_diagnostics(project_id="proj-my-game")
```

7. Проверь LightRAG graph sync path:

```text
lightrag_ingest_project(project_id="proj-my-game")
lightrag_sync_changed_project(project_id="proj-my-game")
```