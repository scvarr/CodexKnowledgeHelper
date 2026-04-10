from __future__ import annotations

from typing import Any

from ..db.repositories import DBRepository, DBSettings


def get_project_record(settings: DBSettings, project_id: str) -> dict[str, Any] | None:
    repository = DBRepository(settings)
    return repository.fetch_one(
        f'SELECT project_id, slug, title, status, metadata_json, created_at, updated_at FROM "{settings.schema}"."projects" WHERE project_id = %s',
        (project_id,),
    )


def get_project_state(settings: DBSettings, project_id: str) -> dict[str, Any] | None:
    repository = DBRepository(settings)
    return repository.fetch_one(
        f'SELECT project_id, current_focus, active_task_id, next_step_text, warnings_json, snapshot_json, updated_at FROM "{settings.schema}"."project_execution_state" WHERE project_id = %s',
        (project_id,),
    )


def list_project_section_states(settings: DBSettings, project_id: str) -> list[dict[str, Any]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f"""
        SELECT
            s.project_id,
            s.section_name,
            s.content_hash,
            s.status,
            s.warnings_json,
            s.last_updated_at,
            s.last_projection_at,
            s.last_lightrag_sync_at,
            COALESCE(p.file_path, '') AS file_path
        FROM "{settings.schema}"."project_sections_state" s
        LEFT JOIN LATERAL (
            SELECT file_path
            FROM "{settings.schema}"."projection_snapshots" p
            WHERE p.project_id = s.project_id AND p.section_name = s.section_name
            ORDER BY p.rendered_at DESC
            LIMIT 1
        ) p ON TRUE
        WHERE s.project_id = %s
        ORDER BY s.section_name
        """,
        (project_id,),
    )
