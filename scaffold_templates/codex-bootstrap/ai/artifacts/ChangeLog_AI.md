# ChangeLog AI

## 2026-04-07

- Bootstrap переведён на KB-first модель на уровне правил, workflow, context-файлов, skills и шаблонов.
- Добавлен `scripts/bootstrap_workspace.py` с командами `init`, `rehydrate`, `sync`, `prune`.
- Локальная проекция проекта материализована для `proj-codex-bootstrap`.
- В sync для PostgreSQL project_memory / LightRAG должны уйти обновлённый scaffold и новый workflow `rehydrate -> work -> sync -> prune`.
