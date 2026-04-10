# Правила Работы

- KnowledgeHelper хранит long-term project memory в PostgreSQL.
- `knowledge_base/{project_id}` является generated projection и audit слоем.
- Локальный репозиторий хранит только рабочую проекцию текущего шага.
- Bootstrap materialize-ит локальную проекцию из KB и после meaningful step синхронизирует ее обратно через MCP update path.
- Перед началом работы смотреть `README_AI.md` и `ai/context/project_memory_manifest.md`.
- После rehydrate не пытаться materialize весь архив задач, ADR и диалогов.
- После meaningful step обновлять только active working set и делать sync в KB.
- После sync делать prune: локально оставлять только то, что нужно для следующего шага.
- `ai/tasks/items/ACTIVE.md` и `ai/adr/ACTIVE.md` считаются локальными stub-файлами на canonical KB-сущности.
- Branch workflow живет отдельно от canonical truth и не промотирует факты автоматически.
- При проблемах кодировки/line endings в файлах использовать `skills/safe-file-edit-windows/SKILL.md`.
- Если patch-контекст нестабилен, использовать full rewrite файла в UTF-8 without BOM вместо повторных patch-ретраев.
