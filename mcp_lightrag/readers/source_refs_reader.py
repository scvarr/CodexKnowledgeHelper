from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_source_refs(settings: DBSettings, project_id: str, section_name: str = "") -> list[dict[str, object]]:
    repository = DBRepository(settings)
    if section_name:
        return repository.fetch_all(
            f"""
            SELECT section_name, source_ref, artifact_kind AS source_kind, payload_json AS metadata_json, created_at
            FROM "{settings.schema}"."import_artifacts"
            WHERE project_id = %s AND section_name = %s
            ORDER BY created_at DESC, artifact_id
            """,
            (project_id, section_name),
        )
    return repository.fetch_all(
        f"""
        SELECT section_name, source_ref, artifact_kind AS source_kind, payload_json AS metadata_json, created_at
        FROM "{settings.schema}"."import_artifacts"
        WHERE project_id = %s
        ORDER BY section_name, created_at DESC, artifact_id
        """,
        (project_id,),
    )


def list_audit_refs(settings: DBSettings, project_id: str, update_only: bool = False) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    if update_only:
        return repository.fetch_all(
            f"""
            SELECT source_ref, source_kind, metadata_json, created_at
            FROM "{settings.schema}"."source_updates"
            WHERE project_id = %s
            ORDER BY created_at DESC, update_id DESC
            """,
            (project_id,),
        )
    return repository.fetch_all(
        f"""
        SELECT source_ref, source_kind, metadata_json, created_at
        FROM "{settings.schema}"."source_audits"
        WHERE project_id = %s
        ORDER BY created_at DESC, audit_id DESC
        """,
        (project_id,),
    )
