# Полный Docker Deployment

> English version: [docs/10-docker-deployment.md](../docs/10-docker-deployment.md)

Корневой `docker-compose.yml` поднимает переносимый full stack:

- PostgreSQL
- bootstrap SQL runner
- KnowledgeHelper runtime container

## Старт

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
docker compose exec knowledgehelper python -m mcp_lightrag.db_bootstrap
docker compose exec knowledgehelper python -m mcp_lightrag.db_bootstrap --health-only
```