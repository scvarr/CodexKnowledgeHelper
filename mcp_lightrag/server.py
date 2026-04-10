from __future__ import annotations

from .mcp_tools import lightrag_tools as _lightrag_tools_module
from .mcp_tools import read_tools as _read_tools_module
from .mcp_tools import (
    kb_apply_update_bundle,
    kb_bootstrap_projection,
    kb_capture_project_bundle,
    kb_create_branch,
    kb_create_project,
    kb_create_merge_draft,
    kb_drop_project,
    kb_get_active_tasks,
    kb_get_branch_bootstrap,
    kb_get_branch_notes,
    kb_get_branch_state,
    kb_get_branch_tasks,
    kb_get_components,
    kb_get_constraints,
    kb_get_decisions,
    kb_get_graph_projection,
    kb_get_hypotheses,
    kb_get_links,
    kb_get_next_steps,
    kb_get_project_overview,
    kb_get_project_state,
    kb_runtime_fingerprint,
    kb_get_source_refs,
    kb_import_project,
    kb_list_projects,
    kb_list_work_branches,
    kb_project_readiness,
    kb_project_status,
    kb_rebuild_project_projection,
    kb_reload_project,
    kb_set_branch_status,
    kb_shadow_diagnostics,
    kb_validate_projection,
    lightrag_health,
    lightrag_ingest_project,
    lightrag_pipeline_status,
    lightrag_sync_changed_project,
    lightrag_track_status,
)
from .mcp_tools.registry import mcp
from .project import ProjectGitError, collect_changed_project_documents, collect_project_documents
from .services.lightrag_sync_service import get_client, get_repo_root
from .services.project_status_service import build_project_status_payload as _build_project_status_payload

__all__ = [
    "kb_apply_update_bundle",
    "kb_bootstrap_projection",
    "kb_capture_project_bundle",
    "kb_create_branch",
    "kb_create_project",
    "kb_create_merge_draft",
    "kb_drop_project",
    "kb_get_active_tasks",
    "kb_get_branch_bootstrap",
    "kb_get_branch_notes",
    "kb_get_branch_state",
    "kb_get_branch_tasks",
    "kb_get_components",
    "kb_get_constraints",
    "kb_get_decisions",
    "kb_get_graph_projection",
    "kb_get_hypotheses",
    "kb_get_links",
    "kb_get_next_steps",
    "kb_get_project_overview",
    "kb_get_project_state",
    "kb_runtime_fingerprint",
    "kb_get_source_refs",
    "kb_import_project",
    "kb_list_projects",
    "kb_list_work_branches",
    "kb_project_readiness",
    "kb_project_status",
    "kb_rebuild_project_projection",
    "kb_reload_project",
    "kb_set_branch_status",
    "kb_shadow_diagnostics",
    "kb_validate_projection",
    "lightrag_health",
    "lightrag_ingest_project",
    "lightrag_pipeline_status",
    "lightrag_sync_changed_project",
    "lightrag_track_status",
    "main",
]


def kb_project_status(project_id: str, base_ref: str = "HEAD"):
    _read_tools_module.get_repo_root = get_repo_root
    _read_tools_module.build_project_status_payload = build_project_status_payload
    return _read_tools_module.kb_project_status(project_id, base_ref=base_ref)


def build_project_status_payload(repo_root, project_id: str, base_ref: str = "HEAD"):
    import mcp_lightrag.services.project_status_service as _project_status_service

    _project_status_service.collect_changed_project_documents = collect_changed_project_documents
    _project_status_service.ProjectGitError = ProjectGitError
    return _build_project_status_payload(repo_root, project_id, base_ref=base_ref)


def lightrag_health():
    _lightrag_tools_module.get_client = get_client
    return _lightrag_tools_module.lightrag_health()


def lightrag_ingest_project(*args, **kwargs):
    import mcp_lightrag.services.lightrag_sync_service as _sync_service

    _sync_service.get_client = get_client
    _sync_service.get_repo_root = get_repo_root
    return _lightrag_tools_module.lightrag_ingest_project(*args, **kwargs)


def lightrag_sync_changed_project(*args, **kwargs):
    import mcp_lightrag.services.lightrag_sync_service as _sync_service

    _sync_service.get_client = get_client
    _sync_service.get_repo_root = get_repo_root
    return _lightrag_tools_module.lightrag_sync_changed_project(*args, **kwargs)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
