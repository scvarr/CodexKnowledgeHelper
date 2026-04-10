# Full Docker Deployment

> Russian version: [ru-docs/10-docker-deployment.md](../ru-docs/10-docker-deployment.md)

Root `docker-compose.yml` runs portable full stack:

- PostgreSQL
- bootstrap SQL runner
- KnowledgeHelper runtime container

## Start

```powershell
docker compose up -d --build
```

## Health Checks

```powershell
docker compose ps
docker compose logs postgres_rag --tail=100
docker compose logs knowledgehelper --tail=100
```

## Runtime Defaults

- PostgreSQL bind: `127.0.0.1:15432`
- Canonical DB: `project_memory`
- Graph runtime backend: `postgres` (in-process DB-native graph runtime)

## Bootstrap

```powershell
docker compose exec knowledgehelper python -m mcp_knowledgehelper.db_bootstrap
docker compose exec knowledgehelper python -m mcp_knowledgehelper.db_bootstrap --health-only
```
