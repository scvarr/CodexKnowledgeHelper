from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..db.repositories import DBSettings
from ..project import validate_project_id
from .lightrag_projection_service import (
    build_db_graph_projection,
    get_default_section_names,
    get_stale_section_names,
    graph_section_names,
    has_db_projection_inputs,
    update_lightrag_sync_state,
)


DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
GRAPH_RUNTIME_BACKEND_ENV = "GRAPH_RUNTIME_BACKEND"
DEFAULT_GRAPH_RUNTIME_BACKEND = "postgres"
_GRAPH_SECTIONS = {"graph_entities", "graph_relations"}


class PostgresGraphRuntimeClient:
    def health(self) -> dict[str, Any]:
        return graph_runtime_health()

    def pipeline_status(self) -> dict[str, Any]:
        return {
            "status": "not_applicable",
            "reason": "postgres_native_graph_has_no_pipeline",
            "runtime_backend": get_graph_runtime_backend(),
        }

    def track_status(self, track_id: str) -> dict[str, Any]:
        del track_id
        return {
            "status": "not_applicable",
            "reason": "graph_only_sync_has_no_document_track",
        }


def get_client() -> PostgresGraphRuntimeClient:
    return PostgresGraphRuntimeClient()


def get_graph_runtime_backend() -> str:
    return os.environ.get(GRAPH_RUNTIME_BACKEND_ENV, DEFAULT_GRAPH_RUNTIME_BACKEND).strip().lower() or DEFAULT_GRAPH_RUNTIME_BACKEND


def graph_runtime_health() -> dict[str, Any]:
    settings = DBSettings.from_env()
    backend = get_graph_runtime_backend()
    return {
        "status": "healthy" if backend == "postgres" else "degraded",
        "runtime_backend": backend,
        "canonical_schema": settings.schema,
        "reason": "postgres_native_graph" if backend == "postgres" else "unsupported_graph_runtime_backend",
    }


def get_repo_root() -> Path:
    return Path(os.environ.get("KNOWLEDGEHELPER_ROOT", str(DEFAULT_REPO_ROOT))).resolve()


def get_pipeline_idle_timeout() -> float:
    return 0.0


def get_track_timeout() -> float:
    return 0.0


def get_poll_interval() -> float:
    return 0.0


def ingest_project(
    project_id: str,
    *,
    wait_for_completion: bool = True,
    track_timeout_seconds: float | None = None,
    poll_interval_seconds: float | None = None,
) -> dict[str, Any]:
    del wait_for_completion, track_timeout_seconds, poll_interval_seconds
    return sync_project_deterministic(
        project_id,
        base_ref="full_project",
        section_names=None,
    )


def sync_changed_project(
    project_id: str,
    *,
    base_ref: str = "HEAD",
    wait_for_completion: bool = True,
    pipeline_timeout_seconds: float | None = None,
    track_timeout_seconds: float | None = None,
    poll_interval_seconds: float | None = None,
) -> dict[str, Any]:
    del wait_for_completion, pipeline_timeout_seconds, track_timeout_seconds, poll_interval_seconds
    settings = DBSettings.from_env()
    safe_project_id = validate_project_id(project_id)
    stale_sections = get_stale_section_names(settings, safe_project_id)
    selected_graph_sections = sorted(graph_section_names(stale_sections))
    if not selected_graph_sections:
        return {
            "project_id": safe_project_id,
            "base_ref": base_ref,
            "status": "skipped",
            "reason": "no_graph_changes",
            "graph_sync": _skipped_graph_sync("no_graph_changes"),
            "warnings": [],
        }
    return sync_project_deterministic(
        safe_project_id,
        base_ref=base_ref,
        section_names=selected_graph_sections,
    )


def sync_written_project_files(
    project_id: str,
    *,
    written_files: list[Path],
    wait_for_completion: bool = True,
    pipeline_timeout_seconds: float | None = None,
    track_timeout_seconds: float | None = None,
    poll_interval_seconds: float | None = None,
) -> dict[str, Any]:
    del wait_for_completion, pipeline_timeout_seconds, track_timeout_seconds, poll_interval_seconds
    safe_project_id = validate_project_id(project_id)
    if not _written_files_include_graph_sections(written_files):
        return {
            "project_id": safe_project_id,
            "base_ref": "written_files",
            "status": "skipped",
            "reason": "no_graph_changes",
            "graph_sync": _skipped_graph_sync("no_graph_changes"),
            "warnings": [],
        }
    return sync_project_deterministic(
        safe_project_id,
        base_ref="written_files",
        section_names=sorted(_GRAPH_SECTIONS),
    )


def sync_project_deterministic(
    project_id: str,
    *,
    base_ref: str,
    section_names: list[str] | None,
) -> dict[str, Any]:
    backend = get_graph_runtime_backend()
    safe_project_id = validate_project_id(project_id)
    settings = DBSettings.from_env()

    if backend != "postgres":
        return {
            "project_id": safe_project_id,
            "base_ref": base_ref,
            "status": "failed",
            "reason": "unsupported_graph_runtime_backend",
            "graph_sync": {
                "status": "failed",
                "reason": "unsupported_graph_runtime_backend",
                "backend": backend,
                "degraded": True,
                "warnings": [f"unsupported graph runtime backend: {backend}"],
            },
            "warnings": [f"unsupported graph runtime backend: {backend}"],
        }

    if not has_db_projection_inputs(settings, safe_project_id):
        return {
            "project_id": safe_project_id,
            "base_ref": base_ref,
            "status": "failed",
            "reason": "missing_project",
            "graph_sync": {
                "status": "failed",
                "reason": "missing_project",
                "backend": "postgres_native_graph",
                "degraded": True,
                "warnings": [f"project does not exist in DB: {safe_project_id}"],
            },
            "warnings": [f"project does not exist in DB: {safe_project_id}"],
        }

    selected_sections = section_names or get_default_section_names(settings, safe_project_id)
    selected_graph_sections = sorted(graph_section_names(selected_sections))
    if not selected_graph_sections:
        return {
            "project_id": safe_project_id,
            "base_ref": base_ref,
            "status": "skipped",
            "reason": "no_graph_changes",
            "graph_sync": _skipped_graph_sync("no_graph_changes"),
            "warnings": [],
        }

    graph_projection = build_db_graph_projection(settings, safe_project_id, section_names=selected_graph_sections)
    if graph_projection.validation_errors:
        update_lightrag_sync_state(
            settings,
            safe_project_id,
            section_names=selected_graph_sections,
            warnings=graph_projection.validation_errors,
            failed=True,
        )
        return {
            "project_id": safe_project_id,
            "base_ref": base_ref,
            "status": "degraded",
            "graph_sync": {
                "status": "failed",
                "reason": "validation_failed",
                "backend": "postgres_native_graph",
                "degraded": True,
                "deleted_entities": [],
                "created_entities_count": 0,
                "created_relations_count": 0,
                "warnings": list(graph_projection.validation_errors),
            },
            "warnings": list(graph_projection.validation_errors),
        }

    update_lightrag_sync_state(settings, safe_project_id, section_names=selected_graph_sections, warnings=[])
    return {
        "project_id": safe_project_id,
        "base_ref": base_ref,
        "status": "success",
        "reason": "postgres_native_graph",
        "graph_sync": {
            "status": "success",
            "reason": "postgres_native_graph",
            "backend": "postgres_native_graph",
            "degraded": False,
            "deleted_entities": [],
            "created_entities_count": len(graph_projection.entities),
            "created_relations_count": len(graph_projection.relations),
            "warnings": [],
        },
        "warnings": [],
    }


def _written_files_include_graph_sections(written_files: list[Path]) -> bool:
    for path in written_files:
        name = Path(path).name
        if name in {"graph_entities.md", "graph_relations.md"}:
            return True
    return False


def _skipped_graph_sync(reason: str) -> dict[str, Any]:
    return {
        "status": "skipped",
        "reason": reason,
        "backend": "postgres_native_graph",
        "degraded": False,
        "deleted_entities": [],
        "created_entities_count": 0,
        "created_relations_count": 0,
        "warnings": [],
    }


def delete_project_graph_entities(client: Any, project_id: str) -> list[str]:
    del client, project_id
    return []


def extract_project_graph_entity_names(graph_payload: object, *, project_id: str) -> list[str]:
    del graph_payload, project_id
    return []
