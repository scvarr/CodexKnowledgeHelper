from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_constraints(settings: DBSettings, project_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f'SELECT constraint_id, title, body, status, metadata_json, created_at, updated_at FROM "{settings.schema}"."constraints" WHERE project_id = %s ORDER BY LOWER(status), constraint_id',
        (project_id,),
    )
