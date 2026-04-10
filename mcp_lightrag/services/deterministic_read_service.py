from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..db.models import SectionStateRecord
from ..db.repositories import DBRepository, DBSettings
from ..project import validate_project_id
from ..readers import (
    get_branch_state,
    get_project_record,
    get_project_state,
    list_audit_refs,
    list_branch_notes,
    list_branch_tasks,
    list_components,
    list_constraints,
    list_decisions,
    list_graph_entities,
    list_graph_relations,
    list_hypotheses,
    list_links,
    list_project_section_states,
    list_source_refs,
    list_tasks,
    list_work_branches,
)
from .projection_render_service import detect_projection_drift


_ACTIVE_TASK_STATUSES = ("active", "current", "in_progress")
_BRANCH_STATUSES = {"all", "active", "paused", "ready_for_merge", "merged", "abandoned"}
_BRANCH_NOTE_KINDS = {"all", "summary", "progress", "risk", "decision_proposal", "test_result", "merge_note"}


def _settings() -> DBSettings:
    return DBSettings.from_env()


def _normalize_value(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_value(item) for item in value]
    return value


def _normalize_record(record: dict[str, Any] | None) -> dict[str, Any]:
    if record is None:
        return {}
    return {key: _normalize_value(value) for key, value in record.items()}


def _normalize_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_normalize_record(record) for record in records]


def get_project_state_payload(project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = _settings()
    project = get_project_record(settings, safe_project_id)
    state = get_project_state(settings, safe_project_id)
    if project is None:
        return {
            "project_id": safe_project_id,
            "exists": False,
            "current_focus": "",
            "active_task_id": "",
            "next_step_text": "",
            "warnings": [],
            "snapshot": {},
        }
    payload = {
        "project_id": safe_project_id,
        "exists": True,
        "title": project.get("title", ""),
        "slug": project.get("slug", ""),
        "status": project.get("status", ""),
        "metadata": _normalize_value(project.get("metadata_json", {})),
        "current_focus": "",
        "active_task_id": "",
        "next_step_text": "",
        "warnings": [],
        "snapshot": {},
    }
    if state:
        payload.update(
            {
                "current_focus": state.get("current_focus", ""),
                "active_task_id": state.get("active_task_id", ""),
                "next_step_text": state.get("next_step_text", ""),
                "warnings": _normalize_value(state.get("warnings_json", [])),
                "snapshot": _normalize_value(state.get("snapshot_json", {})),
                "updated_at": _normalize_value(state.get("updated_at")),
            }
        )
    return payload


def get_constraints_payload(project_id: str) -> list[dict[str, Any]]:
    return _normalize_records(list_constraints(_settings(), validate_project_id(project_id)))


def get_project_overview_payload(project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = _settings()
    project = get_project_record(settings, safe_project_id)
    state = get_project_state(settings, safe_project_id)
    sections = list_project_section_states(settings, safe_project_id)
    if project is None:
        return {
            "project_id": safe_project_id,
            "exists": False,
            "title": "",
            "status": "",
            "current_focus": "",
            "active_task_id": "",
            "next_step_text": "",
            "sections": [],
        }
    return {
        "project_id": safe_project_id,
        "exists": True,
        "title": project.get("title", ""),
        "slug": project.get("slug", ""),
        "status": project.get("status", ""),
        "metadata": _normalize_value(project.get("metadata_json", {})),
        "current_focus": (state or {}).get("current_focus", ""),
        "active_task_id": (state or {}).get("active_task_id", ""),
        "next_step_text": (state or {}).get("next_step_text", ""),
        "sections": _normalize_records(sections),
    }


def get_active_tasks_payload(project_id: str, limit: int = 10) -> list[dict[str, Any]]:
    safe_project_id = validate_project_id(project_id)
    normalized_limit = max(limit, 1)
    return _normalize_records(list_tasks(_settings(), safe_project_id, statuses=_ACTIVE_TASK_STATUSES, limit=normalized_limit))


def get_decisions_payload(project_id: str, status: str = "accepted") -> list[dict[str, Any]]:
    normalized_status = status if status in {"accepted", "proposed", "all"} else "accepted"
    return _normalize_records(list_decisions(_settings(), validate_project_id(project_id), normalized_status))


def get_components_payload(project_id: str) -> list[dict[str, Any]]:
    return _normalize_records(list_components(_settings(), validate_project_id(project_id)))


def get_hypotheses_payload(project_id: str, status: str = "all") -> list[dict[str, Any]]:
    normalized_status = status if status else "all"
    return _normalize_records(list_hypotheses(_settings(), validate_project_id(project_id), normalized_status))


def get_links_payload(project_id: str) -> list[dict[str, Any]]:
    return _normalize_records(list_links(_settings(), validate_project_id(project_id)))


def get_next_steps_payload(project_id: str) -> dict[str, Any]:
    state = get_project_state_payload(project_id)
    return {
        "project_id": state["project_id"],
        "exists": state["exists"],
        "current_focus": state.get("current_focus", ""),
        "active_task_id": state.get("active_task_id", ""),
        "next_step_text": state.get("next_step_text", ""),
    }


def get_source_refs_payload(project_id: str, section: str = "") -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = _settings()
    return {
        "project_id": safe_project_id,
        "section": section,
        "import_artifacts": _normalize_records(list_source_refs(settings, safe_project_id, section)),
        "source_audits": _normalize_records(list_audit_refs(settings, safe_project_id, update_only=False)),
        "source_updates": _normalize_records(list_audit_refs(settings, safe_project_id, update_only=True)),
    }


def get_graph_projection_payload(project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = _settings()
    return {
        "project_id": safe_project_id,
        "entities": _normalize_records(list_graph_entities(settings, safe_project_id)),
        "relations": _normalize_records(list_graph_relations(settings, safe_project_id)),
    }


def validate_projection_payload(repo_root: Path, project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    result = detect_projection_drift(repo_root, _settings(), safe_project_id)
    return {
        "project_id": result.project_id,
        "status": result.status,
        "issues": result.issues,
        "section_states": [_section_state_to_payload(item) for item in result.section_states],
    }


def list_work_branches_payload(project_id: str, status: str = "all") -> list[dict[str, Any]]:
    safe_project_id = validate_project_id(project_id)
    normalized_status = status if status in _BRANCH_STATUSES else "all"
    return _normalize_records(list_work_branches(_settings(), safe_project_id, normalized_status))


def get_branch_state_payload(project_id: str, branch_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    record = get_branch_state(_settings(), safe_project_id, branch_id)
    if record is None:
        return {"project_id": safe_project_id, "branch_id": branch_id, "exists": False}
    payload = _normalize_record(record)
    payload.update({"project_id": safe_project_id, "branch_id": branch_id, "exists": True})
    return payload


def get_branch_notes_payload(project_id: str, branch_id: str, kind: str = "all") -> list[dict[str, Any]]:
    safe_project_id = validate_project_id(project_id)
    normalized_kind = kind if kind in _BRANCH_NOTE_KINDS else "all"
    return _normalize_records(list_branch_notes(_settings(), safe_project_id, branch_id, normalized_kind))


def get_branch_tasks_payload(project_id: str, branch_id: str) -> list[dict[str, Any]]:
    return _normalize_records(list_branch_tasks(_settings(), validate_project_id(project_id), branch_id))


def get_branch_bootstrap_payload(project_id: str, branch_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    return {
        "project_id": safe_project_id,
        "branch_id": branch_id,
        "canonical": {
            "project_overview": get_project_overview_payload(safe_project_id),
            "project_state": get_project_state_payload(safe_project_id),
            "constraints": get_constraints_payload(safe_project_id),
            "accepted_decisions": get_decisions_payload(safe_project_id, "accepted"),
            "active_tasks": get_active_tasks_payload(safe_project_id),
            "next_steps": get_next_steps_payload(safe_project_id),
        },
        "branch": {
            "state": get_branch_state_payload(safe_project_id, branch_id),
            "tasks": get_branch_tasks_payload(safe_project_id, branch_id),
            "notes": get_branch_notes_payload(safe_project_id, branch_id, "all"),
        },
    }


def build_bootstrap_projection_payload(project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = _settings()
    state = get_project_state_payload(safe_project_id)
    overview = get_project_overview_payload(safe_project_id)
    constraints = get_constraints_payload(safe_project_id)
    decisions = get_decisions_payload(safe_project_id, "accepted")
    payload = {
        "project_id": safe_project_id,
        "project_exists": overview.get("exists", False),
        "bootstrap_mode": "rehydrate",
        "active_task": state.get("active_task_id", ""),
        "active_constraints": [item.get("title") or item.get("body") or "" for item in constraints if item.get("title") or item.get("body")],
        "current_focus": state.get("current_focus", ""),
        "next_step": state.get("next_step_text", ""),
        "active_adr": decisions[0]["decision_id"] if decisions else "",
        "accepted_decisions": decisions,
        "materialize": {
            "core_files": [
                "AGENTS.md",
                "README_AI.md",
                "ai/context/project_memory_manifest.md",
                "ai/context/next_steps.md",
                "ai/artifacts/RepoMap.md",
            ],
            "prune_recommended": True,
        },
        "last_sync": _latest_sync_timestamp(safe_project_id),
        "source_of_truth": {
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
    }
    explicit = _load_explicit_bootstrap_projection_from_db(settings, safe_project_id)
    if not explicit:
        return payload
    merged = dict(payload)
    for key, value in explicit.items():
        if value in ("", [], {}, None):
            continue
        merged[key] = value
    merged["project_id"] = safe_project_id
    merged["project_exists"] = overview.get("exists", False)
    return merged


def _latest_sync_timestamp(project_id: str) -> str:
    settings = _settings()
    updates = list_audit_refs(settings, project_id, update_only=True)
    audits = list_audit_refs(settings, project_id, update_only=False)
    candidates = updates or audits
    if not candidates:
        return ""
    latest = candidates[0].get("created_at")
    return _normalize_value(latest) if latest is not None else ""


def _load_explicit_bootstrap_projection_from_db(settings: DBSettings, project_id: str) -> dict[str, Any]:
    repository = DBRepository(settings)
    rows = repository.fetch_all(
        f"""
        SELECT source_ref, payload_json, raw_text
        FROM "{settings.schema}"."import_artifacts"
        WHERE project_id = %s
          AND section_name = %s
          AND artifact_kind = %s
        ORDER BY artifact_id
        """,
        (project_id, "09_bootstrap_projection", "bootstrap_projection_file"),
    )
    if not rows:
        return {}

    by_file: dict[str, str] = {}
    for row in rows:
        payload = row.get("payload_json") or {}
        file_name = str(payload.get("bootstrap_file", "")).strip()
        if not file_name:
            source_ref = str(row.get("source_ref", "")).strip().replace("\\", "/")
            marker = "/09_bootstrap_projection/"
            if marker in source_ref:
                file_name = source_ref.split(marker, 1)[1].strip()
        if not file_name:
            continue
        by_file[file_name] = str(row.get("raw_text", "") or "")

    manifest_text = by_file.get("manifest.md", "")
    materialize_core_files = _read_projection_materialize(manifest_text)
    active_constraints = _read_projection_bullets(by_file.get("active_constraints.md", ""))
    active_task = _read_projection_reference(by_file.get("active_task.md", ""))
    active_adr = _read_projection_reference(by_file.get("active_adr.md", ""))

    return {
        "bootstrap_mode": _read_projection_scalar(manifest_text, "BootstrapMode") or "rehydrate",
        "active_task": active_task,
        "active_constraints": active_constraints,
        "current_focus": _read_projection_scalar(manifest_text, "CurrentFocus"),
        "active_adr": active_adr,
        "materialize": {
            "core_files": materialize_core_files,
            "prune_recommended": True,
        },
        "last_sync": _read_projection_scalar(manifest_text, "LastSync"),
        "source_of_truth": {
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
    }


def _read_projection_scalar(manifest_text: str, key: str) -> str:
    prefix = f"- {key}:"
    for line in manifest_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(prefix):
            continue
        value = stripped[len(prefix) :].strip()
        return value.strip("`")
    return ""


def _read_projection_materialize(manifest_text: str) -> list[str]:
    lines = manifest_text.splitlines()
    items: list[str] = []
    in_materialize = False
    for line in lines:
        stripped = line.strip()
        if stripped == "- Materialize:":
            in_materialize = True
            continue
        if in_materialize and line.startswith("- "):
            break
        if in_materialize and line.startswith("  - "):
            items.append(line[4:].strip().strip("`"))
    return items


def _read_projection_bullets(text: str) -> list[str]:
    bullets: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("- ", "* ")):
            bullets.append(stripped[2:].strip().strip("`"))
    return bullets


def _read_projection_reference(text: str) -> str:
    bullets = _read_projection_bullets(text)
    return bullets[0] if bullets else ""


class ChangedFilesResponse(BaseModel):
    existing_file_sources: list[str] = Field(default_factory=list)
    deleted_file_sources: list[str] = Field(default_factory=list)
    warning: str | None = None


class ProjectSectionStatusResponse(BaseModel):
    section_name: str
    content_hash: str = ""
    status: str = ""
    warnings: list[str] = Field(default_factory=list)
    file_path: str = ""
    last_updated_at: str = ""
    last_projection_at: str = ""
    last_lightrag_sync_at: str = ""


class ProjectStatusResponse(BaseModel):
    project_id: str
    canonical_dir: str
    canonical_exists: bool
    canonical_files_count: int
    latest_source_audits: list[str] = Field(default_factory=list)
    latest_update_audits: list[str] = Field(default_factory=list)
    sections: list[ProjectSectionStatusResponse] = Field(default_factory=list)
    changed: ChangedFilesResponse


def make_project_status_response(
    repo_root: Path,
    project_id: str,
    *,
    latest_source_audits: list[str],
    latest_update_audits: list[str],
    sections: list[dict[str, Any]],
    changed: ChangedFilesResponse,
    project_exists: bool,
) -> ProjectStatusResponse:
    safe_project_id = validate_project_id(project_id)
    return ProjectStatusResponse(
        project_id=safe_project_id,
        canonical_dir=(Path("knowledge_base") / safe_project_id).as_posix(),
        canonical_exists=project_exists,
        canonical_files_count=len(sections),
        latest_source_audits=latest_source_audits,
        latest_update_audits=latest_update_audits,
        sections=[ProjectSectionStatusResponse(**section) for section in sections],
        changed=changed,
    )


def _section_state_to_payload(item: SectionStateRecord) -> dict[str, Any]:
    return {
        "project_id": item.project_id,
        "section_name": item.section_name,
        "content_hash": item.content_hash,
        "status": item.status,
        "warnings": item.warnings,
        "file_path": item.file_path,
        "actual_hash": item.actual_hash,
        "last_updated_at": item.last_updated_at,
        "last_projection_at": item.last_projection_at,
        "last_lightrag_sync_at": item.last_lightrag_sync_at,
    }
