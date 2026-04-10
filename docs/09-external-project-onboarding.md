# External Project Onboarding From Zero

> Russian version: [ru-docs/09-external-project-onboarding.md](../ru-docs/09-external-project-onboarding.md)

Use this runbook to onboard an existing external project into DB-first KnowledgeHelper.

## Steps

1. Check infrastructure:

```text
kb_list_projects(status="all")
lightrag_health()
```

2. Create project if missing:

```text
kb_create_project(project_id="proj-my-game", title="My Game")
```

3. Build full `# FILE` bundle.
4. Capture bundle:

```text
kb_capture_project_bundle(project_id="proj-my-game", bundle_text="<full bundle>")
```

5. Validate deterministic state:

```text
kb_project_status(project_id="proj-my-game")
kb_get_project_overview(project_id="proj-my-game")
kb_get_active_tasks(project_id="proj-my-game")
kb_get_next_steps(project_id="proj-my-game")
```

6. Validate readiness:

```text
kb_project_readiness(project_id="proj-my-game")
kb_shadow_diagnostics(project_id="proj-my-game")
```

7. Validate LightRAG graph sync path:

```text
lightrag_ingest_project(project_id="proj-my-game")
lightrag_sync_changed_project(project_id="proj-my-game")
```