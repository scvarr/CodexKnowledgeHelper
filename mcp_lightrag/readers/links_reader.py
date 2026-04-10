from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_links(settings: DBSettings, project_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f'SELECT link_id, link_type, source_ref, target_ref, metadata_json, created_at, updated_at FROM "{settings.schema}"."links" WHERE project_id = %s ORDER BY link_id',
        (project_id,),
    )
