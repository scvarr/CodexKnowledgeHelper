from __future__ import annotations

from typing import Any

from .registry import mcp
from ..services.lifecycle_service import (
    create_branch_payload,
    create_project_payload,
    drop_project_payload,
    import_project_payload,
    list_projects_payload,
    rebuild_project_projection_payload,
    reload_project_payload,
    set_branch_status_payload,
)


@mcp.tool()
def kb_list_projects(status: str = "all") -> dict[str, Any]:
    """List projects from DB-first KnowledgeHelper memory."""
    return list_projects_payload(status=status)


@mcp.tool()
def kb_create_project(project_id: str, title: str, status: str = "active") -> dict[str, Any]:
    """Create an empty DB-first project and render its derived projection."""
    return create_project_payload(project_id, title, status=status)


@mcp.tool()
def kb_import_project(project_id: str, bundle_text: str) -> dict[str, Any]:
    """Import a project from DB-first bundle transport."""
    return import_project_payload(project_id, bundle_text=bundle_text)


@mcp.tool()
def kb_rebuild_project_projection(project_id: str, sync_lightrag: bool = False) -> dict[str, Any]:
    """Re-render DB-derived markdown projection and optionally resync LightRAG."""
    return rebuild_project_projection_payload(project_id, sync_lightrag=sync_lightrag)


@mcp.tool()
def kb_reload_project(
    project_id: str,
    bundle_text: str,
    dry_run: bool = True,
    delete_projection: bool = True,
    delete_lightrag: bool = True,
) -> dict[str, Any]:
    """Preview or perform drop-and-reimport for a project."""
    return reload_project_payload(
        project_id,
        bundle_text=bundle_text,
        dry_run=dry_run,
        delete_projection=delete_projection,
        delete_lightrag=delete_lightrag,
    )


@mcp.tool()
def kb_drop_project(
    project_id: str,
    dry_run: bool = True,
    delete_projection: bool = True,
    delete_lightrag: bool = True,
) -> dict[str, Any]:
    """Preview or perform project deletion from DB, projection, and LightRAG."""
    return drop_project_payload(
        project_id,
        dry_run=dry_run,
        delete_projection=delete_projection,
        delete_lightrag=delete_lightrag,
    )


@mcp.tool()
def kb_create_branch(
    project_id: str,
    branch_id: str,
    git_branch_name: str,
    linked_task_id: str = "",
    title: str = "",
    goal: str = "",
) -> dict[str, Any]:
    """Create a branch-layer record for DB-first project work."""
    return create_branch_payload(
        project_id,
        branch_id,
        git_branch_name,
        linked_task_id=linked_task_id,
        title=title,
        goal=goal,
    )


@mcp.tool()
def kb_set_branch_status(project_id: str, branch_id: str, status: str) -> dict[str, Any]:
    """Advance branch status through deterministic lifecycle transitions."""
    return set_branch_status_payload(project_id, branch_id, status)
