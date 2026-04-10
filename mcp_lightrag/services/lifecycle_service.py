from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

from ..db.models import MutationOperation, StructuredMutationBundle
from ..db.repositories import DBRepository, DBSettings
from ..db.transactions import apply_structured_mutation_bundle
from ..project import ProjectIngestError, validate_project_id
from .lightrag_projection_service import projection_doc_file_source_prefix
from .lightrag_sync_service import get_graph_runtime_backend, sync_written_project_files
from .mutation_apply_service import capture_project_bundle_text
from .projection_autosync_service import after_canonical_mutation
from .projection_render_service import render_project_projection


_PROJECT_STATUSES = {"all", "active", "archived"}
_BRANCH_TRANSITIONS = {
    "active": {"paused", "ready_for_merge", "abandoned"},
    "paused": {"active", "ready_for_merge", "abandoned"},
    "ready_for_merge": {"abandoned"},
    "abandoned": set(),
    "merged": set(),
}


def list_projects_payload(status: str = "all") -> dict[str, Any]:
    settings = DBSettings.from_env()
    repository = DBRepository(settings)
    normalized_status = status if status in _PROJECT_STATUSES else "all"
    rows = repository.fetch_all(
        f'SELECT project_id, slug, title, status, metadata_json, created_at, updated_at FROM "{settings.schema}"."projects" ORDER BY project_id'
    )
    projects: list[dict[str, Any]] = []
    for row in rows:
        metadata = dict(row.get("metadata_json") or {})
        if normalized_status == "active" and str(row.get("status") or "") != "active":
            continue
        if normalized_status == "archived" and str(row.get("status") or "") != "archived":
            continue
        projects.append(
            {
                "project_id": str(row.get("project_id") or ""),
                "slug": str(row.get("slug") or ""),
                "title": str(row.get("title") or ""),
                "status": str(row.get("status") or ""),
                "metadata": metadata,
                "created_at": _as_string(row.get("created_at")),
                "updated_at": _as_string(row.get("updated_at")),
            }
        )
    return {"status_filter": normalized_status, "projects": projects, "count": len(projects)}


def create_project_payload(project_id: str, title: str, status: str = "active") -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    repo_root = _repo_root()
    settings = DBSettings.from_env()
    bundle = StructuredMutationBundle(
        project_id=safe_project_id,
        target_scope="canonical",
        operations=[
            MutationOperation(op="upsert_project", record={"title": title, "status": status}),
            MutationOperation(op="set_project_execution_state", record={"current_focus": "", "active_task_id": "", "next_step_text": ""}),
        ],
    )
    mutation_result = apply_structured_mutation_bundle(settings, bundle)
    if not mutation_result.applied:
        return {
            "project_id": safe_project_id,
            "applied": False,
            "warnings": mutation_result.validation_errors,
            "mutation_result": {"applied": False, "validation_errors": mutation_result.validation_errors},
        }
    autosync = after_canonical_mutation(
        repo_root=repo_root,
        settings=settings,
        project_id=safe_project_id,
        mutation_result=mutation_result,
        force_projection_refresh=True,
        allow_auto_rehydrate=True,
    )
    return {
        "project_id": safe_project_id,
        "applied": True,
        "warnings": [*mutation_result.warnings, *autosync["warnings"]],
        "mutation_result": {
            "applied": mutation_result.applied,
            "affected_tables": mutation_result.affected_tables,
            "affected_sections": mutation_result.affected_sections,
        },
        "projection_result": autosync["projection_result"],
        "auto_projection_refresh_executed": autosync["auto_projection_refresh_executed"],
        "auto_projection_repair_actions": autosync["auto_projection_repair_actions"],
        "auto_projection_changed_files": autosync["auto_projection_changed_files"],
        "auto_rehydrate_executed": autosync["auto_rehydrate_executed"],
        "auto_rehydrate_projection_path": autosync["auto_rehydrate_projection_path"],
        "auto_rehydrate_updated_ai_files": autosync["auto_rehydrate_updated_ai_files"],
        "auto_rehydrate_error": autosync["auto_rehydrate_error"],
    }


def import_project_payload(
    project_id: str,
    bundle_text: str,
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    repo_root = _repo_root()
    if not bundle_text.strip():
        raise ProjectIngestError("bundle_text is required for DB-first import")
    result = capture_project_bundle_text(
        repo_root=repo_root,
        project_id=safe_project_id,
        bundle_text=bundle_text,
        overwrite=False,
        sync=False,
    )
    return {
        "project_id": safe_project_id,
        "applied": True,
        "warnings": result.warnings,
        "import_result": {
            "project_id": result.project_id,
            "audit_path": str(result.audit_path),
            "written_files": [str(path) for path in result.written_files],
            "mutation_result": result.mutation_result,
            "auto_projection_refresh_executed": result.auto_projection_refresh_executed,
            "auto_projection_repair_actions": result.auto_projection_repair_actions,
            "auto_projection_changed_files": result.auto_projection_changed_files,
            "auto_rehydrate_executed": result.auto_rehydrate_executed,
            "auto_rehydrate_projection_path": result.auto_rehydrate_projection_path,
            "auto_rehydrate_updated_ai_files": result.auto_rehydrate_updated_ai_files,
            "auto_rehydrate_error": result.auto_rehydrate_error,
        },
        "auto_projection_refresh_executed": result.auto_projection_refresh_executed,
        "auto_projection_repair_actions": result.auto_projection_repair_actions,
        "auto_projection_changed_files": result.auto_projection_changed_files,
        "auto_rehydrate_executed": result.auto_rehydrate_executed,
        "auto_rehydrate_projection_path": result.auto_rehydrate_projection_path,
        "auto_rehydrate_updated_ai_files": result.auto_rehydrate_updated_ai_files,
        "auto_rehydrate_error": result.auto_rehydrate_error,
    }


def rebuild_project_projection_payload(project_id: str, sync_lightrag: bool = False) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    repo_root = _repo_root()
    settings = DBSettings.from_env()
    autosync = after_canonical_mutation(
        repo_root=repo_root,
        settings=settings,
        project_id=safe_project_id,
        mutation_result=None,
        force_projection_refresh=True,
        allow_auto_rehydrate=True,
    )
    projection = autosync["projection_result"] if autosync["projection_result"] else render_project_projection(repo_root, settings, safe_project_id).as_dict()
    sync_response = None
    if sync_lightrag:
        written_files = [Path(path) for path in autosync["projection_written_files"]]
        if not written_files:
            rendered_files = projection.get("rendered_files", [])
            written_files = [(repo_root / "knowledge_base" / safe_project_id / file_name).resolve() for file_name in rendered_files]
        sync_response = sync_written_project_files(safe_project_id, written_files=written_files, wait_for_completion=False)
    return {
        "project_id": safe_project_id,
        "applied": True,
        "warnings": autosync["warnings"],
        "projection_result": projection,
        "sync_response": sync_response,
        "auto_projection_refresh_executed": autosync["auto_projection_refresh_executed"],
        "auto_projection_repair_actions": autosync["auto_projection_repair_actions"],
        "auto_projection_changed_files": autosync["auto_projection_changed_files"],
        "auto_rehydrate_executed": autosync["auto_rehydrate_executed"],
        "auto_rehydrate_projection_path": autosync["auto_rehydrate_projection_path"],
        "auto_rehydrate_updated_ai_files": autosync["auto_rehydrate_updated_ai_files"],
        "auto_rehydrate_error": autosync["auto_rehydrate_error"],
    }


def drop_project_payload(
    project_id: str,
    *,
    dry_run: bool = True,
    delete_projection: bool = True,
    delete_lightrag: bool = True,
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = DBSettings.from_env()
    repo_root = _repo_root()
    report = _build_drop_report(repo_root, settings, safe_project_id, delete_projection=delete_projection, delete_lightrag=delete_lightrag)
    if dry_run:
        return {
            "project_id": safe_project_id,
            "dry_run": True,
            "applied": False,
            "warnings": [],
            "planned_actions": report["planned_actions"],
            "report": report,
        }

    deleted_projection_files_count = 0

    if delete_projection and report["projection"]["exists"]:
        deleted_projection_files_count = report["projection"]["files_count"]
        shutil.rmtree(report["projection"]["path"], ignore_errors=True)

    repository = DBRepository(settings)
    with repository.transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(f'DELETE FROM "{settings.schema}"."projects" WHERE project_id = %s', (safe_project_id,))

    return {
        "project_id": safe_project_id,
        "dry_run": False,
        "applied": True,
        "warnings": [],
        "planned_actions": report["planned_actions"],
        "deleted_projection_files_count": deleted_projection_files_count,
        "deleted_doc_ids": [],
        "deleted_entities": [],
        "lightrag_action": "not_applicable",
        "report": report,
    }


def reload_project_payload(
    project_id: str,
    *,
    bundle_text: str,
    dry_run: bool = True,
    delete_projection: bool = True,
    delete_lightrag: bool = True,
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    _validate_reload_source(bundle_text)
    drop_result = drop_project_payload(
        safe_project_id,
        dry_run=dry_run,
        delete_projection=delete_projection,
        delete_lightrag=delete_lightrag,
    )
    if dry_run:
        return {
            "project_id": safe_project_id,
            "dry_run": True,
            "applied": False,
            "warnings": [],
            "planned_actions": [*drop_result["planned_actions"], "import:bundle_text"],
            "drop_report": drop_result["report"],
        }
    import_result = import_project_payload(safe_project_id, bundle_text=bundle_text)
    return {
        "project_id": safe_project_id,
        "dry_run": False,
        "applied": bool(import_result.get("applied")),
        "warnings": list(drop_result.get("warnings", [])) + list(import_result.get("warnings", [])),
        "planned_actions": [*drop_result["planned_actions"], "import:bundle_text"],
        "drop_result": drop_result,
        "import_result": import_result,
        "auto_projection_refresh_executed": bool(import_result.get("auto_projection_refresh_executed", False)),
        "auto_projection_repair_actions": list(import_result.get("auto_projection_repair_actions", [])),
        "auto_projection_changed_files": list(import_result.get("auto_projection_changed_files", [])),
        "auto_rehydrate_executed": bool(import_result.get("auto_rehydrate_executed", False)),
        "auto_rehydrate_projection_path": str(import_result.get("auto_rehydrate_projection_path", "")),
        "auto_rehydrate_updated_ai_files": list(import_result.get("auto_rehydrate_updated_ai_files", [])),
        "auto_rehydrate_error": str(import_result.get("auto_rehydrate_error", "")),
    }


def create_branch_payload(
    project_id: str,
    branch_id: str,
    git_branch_name: str,
    linked_task_id: str = "",
    title: str = "",
    goal: str = "",
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    branch_bundle = StructuredMutationBundle(
        project_id=safe_project_id,
        target_scope="branch",
        operations=_build_branch_create_operations(branch_id, git_branch_name, linked_task_id, title, goal),
    )
    result = apply_structured_mutation_bundle(DBSettings.from_env(), branch_bundle)
    return {
        "project_id": safe_project_id,
        "branch_id": branch_id,
        "applied": result.applied,
        "warnings": result.warnings + result.validation_errors,
        "mutation_result": {
            "applied": result.applied,
            "affected_tables": result.affected_tables,
            "validation_errors": result.validation_errors,
        },
    }


def set_branch_status_payload(project_id: str, branch_id: str, status: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    normalized_status = status.strip()
    settings = DBSettings.from_env()
    repository = DBRepository(settings)
    branch = repository.fetch_one(
        f'SELECT branch_id, status FROM "{settings.schema}"."work_branches" WHERE project_id = %s AND branch_id = %s',
        (safe_project_id, branch_id),
    )
    if branch is None:
        return {
            "project_id": safe_project_id,
            "branch_id": branch_id,
            "applied": False,
            "warnings": [f"branch does not exist: {branch_id}"],
        }
    current_status = str(branch.get("status") or "")
    if normalized_status == current_status:
        return {"project_id": safe_project_id, "branch_id": branch_id, "applied": True, "warnings": [], "status": current_status}
    allowed = _BRANCH_TRANSITIONS.get(current_status, set())
    if normalized_status not in allowed:
        return {
            "project_id": safe_project_id,
            "branch_id": branch_id,
            "applied": False,
            "warnings": [f"invalid branch transition: {current_status} -> {normalized_status}"],
            "status": current_status,
        }
    with repository.transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                UPDATE "{settings.schema}"."work_branches"
                SET status = %s,
                    updated_at = NOW()
                WHERE project_id = %s AND branch_id = %s
                """,
                (normalized_status, safe_project_id, branch_id),
            )
    return {
        "project_id": safe_project_id,
        "branch_id": branch_id,
        "applied": True,
        "warnings": [],
        "status": normalized_status,
    }


def _build_drop_report(repo_root: Path, settings: DBSettings, project_id: str, *, delete_projection: bool, delete_lightrag: bool) -> dict[str, Any]:
    repository = DBRepository(settings)
    project = repository.fetch_one(
        f'SELECT project_id, title, status, metadata_json FROM "{settings.schema}"."projects" WHERE project_id = %s',
        (project_id,),
    )
    branch_count_row = repository.fetch_one(
        f'SELECT COUNT(*) AS branch_count FROM "{settings.schema}"."work_branches" WHERE project_id = %s',
        (project_id,),
    ) or {"branch_count": 0}
    projection_dir = repo_root / "knowledge_base" / project_id
    projection_files = sorted(path for path in projection_dir.rglob("*.md")) if projection_dir.is_dir() else []
    doc_ids: list[str] = []
    entity_names: list[str] = []
    planned_actions = [f"delete_db_project:{project_id}"]
    if delete_projection and projection_dir.exists():
        planned_actions.append(f"delete_projection_dir:{projection_dir.as_posix()}")
    if delete_lightrag:
        planned_actions.append("delete_lightrag:not_applicable_postgres_native_graph")
    return {
        "project": {
            "exists": project is not None,
            "title": str((project or {}).get("title") or ""),
            "status": str((project or {}).get("status") or ""),
            "branch_count": int(branch_count_row["branch_count"]),
        },
        "projection": {
            "exists": projection_dir.is_dir(),
            "path": projection_dir,
            "files_count": len(projection_files),
        },
        "lightrag": {
            "status": "not_applicable",
            "runtime_backend": get_graph_runtime_backend(),
            "projection_doc_prefix": projection_doc_file_source_prefix(project_id),
            "doc_ids": doc_ids,
            "entity_names": entity_names,
        },
        "planned_actions": planned_actions,
    }


def _build_branch_create_operations(branch_id: str, git_branch_name: str, linked_task_id: str, title: str, goal: str) -> list[MutationOperation]:
    operations = [
        MutationOperation(
            op="upsert_work_branch",
            record={
                "branch_id": branch_id,
                "git_branch_name": git_branch_name,
                "linked_task_id": linked_task_id or "",
                "title": title,
                "goal": goal,
                "status": "active",
            },
        )
    ]
    if linked_task_id:
        operations.append(
            MutationOperation(
                op="upsert_branch_task_link",
                record={
                    "branch_task_link_id": f"{branch_id}--{linked_task_id}--implements",
                    "branch_id": branch_id,
                    "task_id": linked_task_id,
                    "relation_type": "implements",
                },
            )
        )
    return operations


def _validate_reload_source(bundle_text: str) -> None:
    if not bundle_text.strip():
        raise ProjectIngestError("bundle_text is required for DB-first reload")


def _repo_root() -> Path:
    from .lightrag_sync_service import get_repo_root

    return get_repo_root()


def _as_string(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
