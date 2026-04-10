# KnowledgeHelper Docs

> Russian mirror: [ru-docs/README.md](../ru-docs/README.md)

This directory is the canonical documentation source for external Codex usage.

## Language Policy

- `docs/` (English) is the canonical source of truth.
- `ru-docs/` is a translated mirror.
- Update flow: edit `docs` first, then sync `ru-docs`.

## Runbooks

- Dialog-only project: [01-dialog-only-projects.md](01-dialog-only-projects.md)
- Dialogs plus existing code: [02-dialogs-plus-codex-code.md](02-dialogs-plus-codex-code.md)
- New project from scratch: [03-new-project-from-scratch.md](03-new-project-from-scratch.md)
- Update canonical memory: [04-update-knowledge-base.md](04-update-knowledge-base.md)
- Use from external workspace: [05-use-from-external-projects.md](05-use-from-external-projects.md)
- Skills setup: [06-skills-setup.md](06-skills-setup.md)
- Project lifecycle and recovery: [07-project-lifecycle.md](07-project-lifecycle.md)
- Branch workflow: [08-branch-workflow.md](08-branch-workflow.md)
- External project onboarding: [09-external-project-onboarding.md](09-external-project-onboarding.md)
- Docker deployment: [10-docker-deployment.md](10-docker-deployment.md)

## Additional Guides

- AI workflow: [AI_WORKFLOW.md](AI_WORKFLOW.md)
- External Codex quickstart: [EXTERNAL_CODEX_QUICKSTART.md](EXTERNAL_CODEX_QUICKSTART.md)
- Operating model: [PROJECT_OPERATING_MODEL.md](PROJECT_OPERATING_MODEL.md)

## Core Principles

- PostgreSQL (`project_memory`) is canonical project memory.
- `knowledge_base/{project_id}` is generated projection and audit layer.
- LightRAG is derived runtime state, synced deterministically from DB.
- External workspaces must write through MCP tools, not direct file edits in `knowledge_base`.