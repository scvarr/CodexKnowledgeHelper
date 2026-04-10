from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_decisions(settings: DBSettings, project_id: str, status: str = "accepted") -> list[dict[str, object]]:
    repository = DBRepository(settings)
    params: tuple[object, ...] = (project_id,)
    sql = f"""
        SELECT decision_id, title, status, decision_text, rationale, consequences, metadata_json, created_at, updated_at
        FROM "{settings.schema}"."decisions"
        WHERE project_id = %s
    """
    if status != "all":
        sql += " AND status = %s"
        params = (project_id, status)
    sql += " ORDER BY decision_id"
    return repository.fetch_all(sql, params)
