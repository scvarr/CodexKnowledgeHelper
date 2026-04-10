# External Codex Quickstart

Single entry point for external Codex projects using KnowledgeHelper as long-term project memory.

## Loop

```text
rehydrate -> work -> sync -> validate -> apply -> prune
```

## 1. Rehydrate From KB

Use prompt template:

- `ai/prompts/rehydrate_from_kb_template.md`

Short flow:

```text
kb_project_status(project_id="proj-my-game")
kb_project_readiness(project_id="proj-my-game")
kb_bootstrap_projection(project_id="proj-my-game")
save projection to .codex/tmp/proj-my-game-bootstrap-projection.json
python scripts/rehydrate_from_projection.py --projection-file .codex/tmp/proj-my-game-bootstrap-projection.json
```

## 2. Work

- work only inside current focus;
- fetch missing context from deterministic readers / LightRAG when needed;
- keep local `/ai` as a minimal working snapshot.

## 3. Sync After Meaningful Step

Use prompt template:

- `ai/prompts/sync_after_meaningful_step_template.md`

Short flow:

```text
python scripts/bootstrap_workspace.py sync --project-id "proj-my-game" --output .codex/tmp/proj-my-game-bootstrap-update.md
python scripts/bootstrap_workspace.py validate-bundle --project-id "proj-my-game" --bundle-file .codex/tmp/proj-my-game-bootstrap-update.md
kb_apply_update_bundle(project_id="proj-my-game", bundle_text="<contents of .codex/tmp/proj-my-game-bootstrap-update.md>")
python scripts/bootstrap_workspace.py prune
```

### Graph-by-exception

- By default, do not include `graph_entities*` and `graph_relations*` in update bundles.
- Include graph files only when semantic graph structure changed.
- Graph relations must use structured fields (`Source`, `Relation`, `Target`), not free-form `A -> rel -> B` lines.

## 4. Boundaries

- `kb_bootstrap_projection` and `kb_apply_update_bundle` are called from Codex/MCP.
- `rehydrate_from_projection.py` only materializes local projection.
- `bootstrap_workspace.py sync` only builds canonical bundle.
- `bootstrap_workspace.py validate-bundle` runs preflight checks before MCP apply.
- `bootstrap_workspace.py prune` only shrinks the local snapshot.
- Do not write directly into `knowledge_base` from external projects.

## 5. Drop Test Project (Safe First)

```text
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core"
python scripts/bootstrap_workspace.py drop-project --project-id "proj-autonomous-core" --execute
```