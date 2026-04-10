from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_hypotheses(settings: DBSettings, project_id: str, status: str = "all") -> list[dict[str, object]]:
    repository = DBRepository(settings)
    params: tuple[object, ...] = (project_id,)
    sql = f"""
        SELECT hypothesis_id, title, status, body, metadata_json, created_at, updated_at
        FROM "{settings.schema}"."hypotheses"
        WHERE project_id = %s
    """
    if status != "all":
        sql += " AND status = %s"
        params = (project_id, status)
    sql += " ORDER BY hypothesis_id"
    return repository.fetch_all(sql, params)
