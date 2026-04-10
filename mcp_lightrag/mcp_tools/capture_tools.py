from __future__ import annotations

from typing import Any

from .registry import mcp
from ..services.lightrag_sync_service import get_repo_root, sync_written_project_files
from ..services.mutation_apply_service import apply_knowledge_update_text, capture_project_bundle_text


@mcp.tool()
def kb_capture_project_bundle(
    project_id: str,
    bundle_text: str,
    overwrite: bool = False,
    sync: bool = True,
) -> dict[str, Any]:
    """Create a canonical project from a full KnowledgeHelper bundle and optionally sync it to LightRAG."""
    result = capture_project_bundle_text(
        repo_root=get_repo_root(),
        project_id=project_id,
        bundle_text=bundle_text,
        overwrite=overwrite,
        sync=sync,
        sync_func=sync_written_project_files,
    )
    return {
        "project_id": result.project_id,
        "audit_path": str(result.audit_path),
        "written_files": [str(path) for path in result.written_files],
        "written_files_count": len(result.written_files),
        "warnings": result.warnings,
        "mutation_result": result.mutation_result,
        "sync_response": result.sync_response,
        "auto_projection_refresh_executed": result.auto_projection_refresh_executed,
        "auto_projection_repair_actions": result.auto_projection_repair_actions,
        "auto_projection_changed_files": result.auto_projection_changed_files,
        "auto_rehydrate_executed": result.auto_rehydrate_executed,
        "auto_rehydrate_projection_path": result.auto_rehydrate_projection_path,
        "auto_rehydrate_updated_ai_files": result.auto_rehydrate_updated_ai_files,
        "auto_rehydrate_error": result.auto_rehydrate_error,
    }


@mcp.tool()
def kb_apply_update_bundle(
    project_id: str,
    bundle_text: str,
    sync: bool = True,
) -> dict[str, Any]:
    """Apply changed canonical FILE blocks and optionally sync changed files to LightRAG."""
    result = apply_knowledge_update_text(
        repo_root=get_repo_root(),
        project_id=project_id,
        bundle_text=bundle_text,
        sync=sync,
        sync_func=sync_written_project_files,
    )
    mutation_applied = bool((result.mutation_result or {}).get("applied", False))
    status_reason = "mutation_applied"
    if not mutation_applied:
        status_reason = "mutation_not_applied"
    elif result.sync_response is None:
        status_reason = "mutation_applied_sync_skipped"
    return {
        "project_id": result.project_id,
        "audit_path": str(result.audit_path),
        "mutation_applied": mutation_applied,
        "status_reason": status_reason,
        "written_files": [str(path) for path in result.written_files],
        "written_files_count": len(result.written_files),
        "warnings": result.warnings,
        "mutation_result": result.mutation_result,
        "sync_response": result.sync_response,
        "auto_projection_refresh_executed": result.auto_projection_refresh_executed,
        "auto_projection_repair_actions": result.auto_projection_repair_actions,
        "auto_projection_changed_files": result.auto_projection_changed_files,
        "auto_rehydrate_executed": result.auto_rehydrate_executed,
        "auto_rehydrate_projection_path": result.auto_rehydrate_projection_path,
        "auto_rehydrate_updated_ai_files": result.auto_rehydrate_updated_ai_files,
        "auto_rehydrate_error": result.auto_rehydrate_error,
    }
