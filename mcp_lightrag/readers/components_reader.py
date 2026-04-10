from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_components(settings: DBSettings, project_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f'SELECT * FROM "{settings.schema}"."components" WHERE project_id = %s ORDER BY component_id',
        (project_id,),
    )
