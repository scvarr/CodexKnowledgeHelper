from __future__ import annotations

from ..db.repositories import DBRepository, DBSettings


def list_work_branches(settings: DBSettings, project_id: str, status: str = "all") -> list[dict[str, object]]:
    repository = DBRepository(settings)
    params: tuple[object, ...] = (project_id,)
    sql = f"""
        SELECT branch_id, git_branch_name, base_ref, status, title, goal, owner, linked_task_id, metadata_json, created_at, updated_at
        FROM "{settings.schema}"."work_branches"
        WHERE project_id = %s
    """
    if status != "all":
        sql += " AND status = %s"
        params = (project_id, status)
    sql += " ORDER BY updated_at DESC, branch_id"
    return repository.fetch_all(sql, params)


def get_branch_state(settings: DBSettings, project_id: str, branch_id: str) -> dict[str, object] | None:
    repository = DBRepository(settings)
    return repository.fetch_one(
        f"""
        SELECT
            b.branch_id,
            b.git_branch_name,
            b.base_ref,
            b.status,
            b.title,
            b.goal,
            b.owner,
            b.linked_task_id,
            b.metadata_json,
            b.created_at,
            b.updated_at,
            COALESCE(e.current_focus, '') AS current_focus,
            COALESCE(e.active_task_id, '') AS active_task_id,
            COALESCE(e.next_step_text, '') AS next_step_text
        FROM "{settings.schema}"."work_branches" b
        LEFT JOIN "{settings.schema}"."branch_execution_state" e
            ON e.project_id = b.project_id AND e.branch_id = b.branch_id
        WHERE b.project_id = %s AND b.branch_id = %s
        """,
        (project_id, branch_id),
    )


def list_branch_notes(
    settings: DBSettings,
    project_id: str,
    branch_id: str,
    kind: str = "all",
) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    params: tuple[object, ...] = (project_id, branch_id)
    sql = f"""
        SELECT branch_note_id, branch_id, kind, content, metadata_json, created_at
        FROM "{settings.schema}"."branch_notes"
        WHERE project_id = %s AND branch_id = %s
    """
    if kind != "all":
        sql += " AND kind = %s"
        params = (project_id, branch_id, kind)
    sql += " ORDER BY created_at DESC, branch_note_id"
    return repository.fetch_all(sql, params)


def list_branch_tasks(settings: DBSettings, project_id: str, branch_id: str) -> list[dict[str, object]]:
    repository = DBRepository(settings)
    return repository.fetch_all(
        f"""
        SELECT
            l.branch_task_link_id,
            l.branch_id,
            l.task_id,
            l.relation_type,
            l.created_at,
            COALESCE(t.title, '') AS title,
            COALESCE(t.status, '') AS status,
            COALESCE(t.priority, '') AS priority,
            COALESCE(t.body, '') AS body,
            COALESCE(t.metadata_json, '{{}}'::jsonb) AS metadata_json
        FROM "{settings.schema}"."branch_task_links" l
        LEFT JOIN "{settings.schema}"."backlog_items" t
            ON t.project_id = l.project_id AND t.backlog_item_id = l.task_id
        WHERE l.project_id = %s AND l.branch_id = %s
        ORDER BY l.created_at DESC, l.branch_task_link_id
        """,
        (project_id, branch_id),
    )
