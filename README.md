# KnowledgeHelper

KnowledgeHelper operates in a DB-authoritative mode:

- PostgreSQL stores canonical project truth.
- `knowledge_base/{project_id}` stores a generated markdown projection for reading and audit.
- PostgreSQL is the graph runtime (`GRAPH_RUNTIME_BACKEND=postgres`); no external LightRAG service is required.
- Branch records store working-state context and do not promote facts into canonical truth automatically.

The MCP server exposes deterministic readers, lifecycle tools, branch tools, and graph runtime tools over stdio.

## Quick Start

```powershell
python -m pip install -r requirements.txt
python -m mcp_lightrag.server
```

Before first run, configure DB once:

```powershell
Copy-Item .env.example .env
```

`mcp_lightrag` now loads DB settings from environment variables and, if missing, from `.env` (current directory or repository root) and `~/.knowledgehelper.env`.

Docker full stack:

```powershell
docker compose up -d
docker compose exec knowledgehelper python -m mcp_lightrag.db_bootstrap
docker compose exec knowledgehelper python -m mcp_lightrag.server
```

## Operating Model

```text
bundle/update bundle -> DB mutation apply -> markdown projection -> LightRAG derived sync -> Codex MCP query
```

Rules:

- PostgreSQL is the source of truth.
- `knowledge_base/{project_id}` is generated projection output, not primary storage.
- `source/` and `source_updates/` keep audit copies of incoming bundle files.
- Legacy `# FILE` bundles remain a compatibility write transport, not the canonical storage model.
- Graph sync is deterministic and DB-native; exact-memory reads go through deterministic DB-backed tools.
- Canonical state and graph runtime both live in PostgreSQL (`project_memory`).
- Branch state is separate from canonical truth and merge outcomes.

## Recommended MCP Surface

Lifecycle:

- `kb_list_projects(...)`
- `kb_create_project(project_id, title, status="active")`
- `kb_import_project(project_id, bundle_text)`
- `kb_rebuild_project_projection(project_id, sync_lightrag=false)`
- `kb_reload_project(project_id, bundle_text, ..., dry_run=true, ...)`
- `kb_drop_project(project_id, dry_run=true, ...)`

Deterministic reads:

- `kb_project_status(project_id)`
- `kb_bootstrap_projection(project_id)`
- `kb_get_project_state(project_id)`
- `kb_get_project_overview(project_id)`
- `kb_get_constraints(project_id)`
- `kb_get_active_tasks(project_id)`
- `kb_get_decisions(project_id)`
- `kb_get_components(project_id)`
- `kb_get_hypotheses(project_id)`
- `kb_get_links(project_id)`
- `kb_get_next_steps(project_id)`
- `kb_get_source_refs(project_id)`
- `kb_get_graph_projection(project_id)`
- `kb_validate_projection(project_id)`

Readiness and cutover checks:

- `kb_project_readiness(project_id)`
- `kb_shadow_diagnostics(project_id)`

Branch work:

- `kb_create_branch(project_id, branch_id, git_branch_name, ...)`
- `kb_set_branch_status(project_id, branch_id, status)`
- `kb_list_work_branches(project_id, ...)`
- `kb_get_branch_state(project_id, branch_id)`
- `kb_get_branch_notes(project_id, branch_id, ...)`
- `kb_get_branch_tasks(project_id, branch_id)`
- `kb_get_branch_bootstrap(project_id, branch_id)`

LightRAG graph operations:

- `lightrag_health(...)`
- `lightrag_ingest_project(...)`
- `lightrag_sync_changed_project(...)`
- `lightrag_pipeline_status(...)`
- `lightrag_track_status(...)`

Breaking change:

- `lightrag_query`, `lightrag_query_context`, and `lightrag_query_compact` were removed from MCP surface.

## External Workspace Bootstrap

Standard external-workspace loop:

```text
rehydrate -> work -> sync -> prune
```

Canonical rehydrate path:

```text
kb_project_status(project_id)
kb_bootstrap_projection(project_id)
save projection to file
python scripts/rehydrate_from_projection.py --projection-file <path>
```

Example transport file:

```text
.codex/tmp/proj-my-game-bootstrap-projection.json
```

`kb_bootstrap_projection(project_id)` returns a minimal transport payload for rehydrate:

- `project_id`
- `bootstrap_mode`
- `active_task`
- `active_constraints`
- `current_focus`
- `active_adr`
- `materialize`
- `last_sync`
- `source_of_truth`

`rehydrate_from_projection.py` is a helper/materialization path only. It does not replace MCP and does not write canonical truth.

## Recovery Defaults

- Failed or test cleanup starts with `kb_drop_project(..., dry_run=true)`.
- Existing project reload/re-import goes through `kb_reload_project(..., bundle_text=...)`.
- Projection can be rebuilt or deleted without losing canonical DB truth.
- LightRAG can be resynced from DB-derived projection after rebuild or recovery.

## Documentation

- [docs/README.md](docs/README.md)
- [docs/04-update-knowledge-base.md](docs/04-update-knowledge-base.md)
- [docs/05-use-from-external-projects.md](docs/05-use-from-external-projects.md)
- [docs/09-external-project-onboarding.md](docs/09-external-project-onboarding.md)
- [docs/10-docker-deployment.md](docs/10-docker-deployment.md)
- [docs/07-project-lifecycle.md](docs/07-project-lifecycle.md)
- [docs/08-branch-workflow.md](docs/08-branch-workflow.md)

## Checks

```powershell
python -m compileall mcp_lightrag tests parse_lightrag_bundle.py apply_knowledge_update.py
python -m pytest tests/test_bootstrap_workspace.py tests/test_mcp_tool_refactor.py -q
```
