from __future__ import annotations

from pathlib import Path

from ..db.repositories import DBSettings
from ..project import ProjectGitError, collect_changed_project_documents, validate_project_id
from ..readers import get_project_record, list_audit_refs, list_project_section_states
from .deterministic_read_service import ChangedFilesResponse, ProjectStatusResponse, make_project_status_response


def build_project_status_payload(repo_root: Path, project_id: str, base_ref: str = "HEAD") -> ProjectStatusResponse:
    safe_project_id = validate_project_id(project_id)
    settings = DBSettings.from_env()
    project_dir = repo_root / "knowledge_base" / safe_project_id
    project_exists = get_project_record(settings, safe_project_id) is not None
    section_rows = list_project_section_states(settings, safe_project_id)
    latest_sources = [
        str(item.get("source_ref", ""))
        for item in list_audit_refs(settings, safe_project_id, update_only=False)[:5]
        if item.get("source_ref")
    ]
    latest_updates = [
        str(item.get("source_ref", ""))
        for item in list_audit_refs(settings, safe_project_id, update_only=True)[:5]
        if item.get("source_ref")
    ]

    if project_dir.is_dir():
        try:
            change_set = collect_changed_project_documents(repo_root, safe_project_id, base_ref=base_ref)
            changed = ChangedFilesResponse(
                existing_file_sources=change_set.existing_file_sources,
                deleted_file_sources=change_set.deleted_file_sources,
            )
        except ProjectGitError as exc:
            changed = ChangedFilesResponse(warning=str(exc))
    else:
        changed = ChangedFilesResponse()

    return make_project_status_response(
        repo_root=repo_root,
        project_id=safe_project_id,
        latest_source_audits=latest_sources,
        latest_update_audits=latest_updates,
        sections=[
            {
                "section_name": str(row.get("section_name", "")),
                "content_hash": str(row.get("content_hash", "")),
                "status": str(row.get("status", "")),
                "warnings": list(row.get("warnings_json", []) or []),
                "file_path": str(row.get("file_path", "")),
                "last_updated_at": _as_string(row.get("last_updated_at")),
                "last_projection_at": _as_string(row.get("last_projection_at")),
                "last_lightrag_sync_at": _as_string(row.get("last_lightrag_sync_at")),
            }
            for row in section_rows
        ],
        changed=changed,
        project_exists=project_exists,
    )


def _as_string(value: object) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
