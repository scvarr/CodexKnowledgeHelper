from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_graph_entities(settings: DBSettings, project_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f'SELECT entity_id, entity_type, display_name, description, metadata_json, created_at, updated_at FROM "{settings.schema}"."graph_entities" WHERE project_id = %s ORDER BY entity_id',
        (project_id,),
    )


def list_graph_relations(settings: DBSettings, project_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f'SELECT relation_id, source_entity_id, relation_type, target_entity_id, description, metadata_json, created_at, updated_at FROM "{settings.schema}"."graph_relations" WHERE project_id = %s ORDER BY relation_id',
        (project_id,),
    )
