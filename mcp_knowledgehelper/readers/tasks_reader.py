from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_tasks(
    settings: DBSettings,
    project_id: str,
    *,
    statuses: tuple[str, ...] | None = None,
    limit: int | None = None,
) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    params: list[object] = [project_id]
    sql = f"""
        SELECT backlog_item_id, title, status, priority, body, metadata_json, created_at, updated_at
        FROM "{settings.schema}"."backlog_items"
        WHERE project_id = %s
    """
    if statuses:
        sql += " AND status = ANY(%s)"
        params.append(list(statuses))
    sql += " ORDER BY backlog_item_id"
    if limit is not None and limit > 0:
        sql += " LIMIT %s"
        params.append(limit)
    return repository.fetch_all(sql, tuple(params))
