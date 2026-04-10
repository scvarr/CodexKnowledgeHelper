# РџРѕР»РЅС‹Р№ Docker Deployment

> English version: [docs/10-docker-deployment.md](../docs/10-docker-deployment.md)

РљРѕСЂРЅРµРІРѕР№ `docker-compose.yml` РїРѕРґРЅРёРјР°РµС‚ РїРµСЂРµРЅРѕСЃРёРјС‹Р№ full stack:

- PostgreSQL
- bootstrap SQL runner
- KnowledgeHelper runtime container

## РЎС‚Р°СЂС‚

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