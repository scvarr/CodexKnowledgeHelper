from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import mcp_knowledgehelper

from .registry import mcp
from ..merge import create_merge_draft
from ..services.deterministic_read_service import (
    ProjectStatusResponse,
    build_bootstrap_projection_payload,
    get_active_tasks_payload,
    get_branch_bootstrap_payload,
    get_branch_notes_payload,
    get_branch_state_payload,
    get_branch_tasks_payload,
    get_components_payload,
    get_constraints_payload,
    get_decisions_payload,
    get_graph_projection_payload,
    get_hypotheses_payload,
    get_links_payload,
    get_next_steps_payload,
    get_project_overview_payload,
    get_project_state_payload,
    get_source_refs_payload,
    list_work_branches_payload,
    validate_projection_payload,
)
from ..services.lifecycle_service import get_repo_root
from ..services.projection_autosync_service import ensure_projection_fresh_on_read
from ..services.project_status_service import build_project_status_payload
from ..services.shadow_mode_service import build_project_readiness_payload, build_shadow_diagnostics_payload
from ..db.repositories import DBSettings


def _feature_flags() -> dict[str, bool]:
    from ..services.bundle_adapter import _BOOTSTRAP_ALLOWED_FILES, _BOOTSTRAP_SECTION_FAMILY
    from parse_kb_bundle import normalize_bundle_text

    return {
        "bootstrap_09_supported": _BOOTSTRAP_SECTION_FAMILY == "09_bootstrap_projection" and len(_BOOTSTRAP_ALLOWED_FILES) == 6,
        "bom_tolerant_bundle_parse": callable(normalize_bundle_text),
    }


def _git_head(repo_root: Path) -> str:
    head_file = repo_root / ".git" / "HEAD"
    try:
        head = head_file.read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            ref_file = repo_root / ".git" / ref
            if ref_file.exists():
                return ref_file.read_text(encoding="utf-8").strip()
            packed_refs = repo_root / ".git" / "packed-refs"
            if packed_refs.exists():
                for line in packed_refs.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or line.startswith("^"):
                        continue
                    if line.endswith(f" {ref}"):
                        return line.split(" ", 1)[0].strip()
            return ""
        return head
    except Exception:
        return ""


@mcp.tool()
def kb_runtime_fingerprint() -> dict[str, Any]:
    """Return runtime identity to verify which MCP process is serving requests."""
    repo_root = get_repo_root()
    return {
        "pid": os.getpid(),
        "python_executable": sys.executable,
        "python_version": sys.version.splitlines()[0],
        "module_file": str(Path(mcp_knowledgehelper.__file__).resolve()),
        "repo_root": str(repo_root),
        "cwd": str(Path.cwd()),
        "git_head": _git_head(repo_root),
        "features": _feature_flags(),
    }


@mcp.tool()
def kb_project_status(project_id: str, base_ref: str = "HEAD") -> ProjectStatusResponse:
    """Return canonical project and audit state for KnowledgeHelper memory workflows."""
    _ensure_projection_ready(project_id)
    return build_project_status_payload(get_repo_root(), project_id, base_ref)


@mcp.tool()
def kb_bootstrap_projection(project_id: str) -> dict[str, Any]:
    """Return the minimal KB-first bootstrap projection for an external Codex project rehydrate."""
    _ensure_projection_ready(project_id)
    return build_bootstrap_projection_payload(project_id)


@mcp.tool()
def kb_get_project_state(project_id: str) -> dict[str, Any]:
    """Return authoritative project execution state from PostgreSQL."""
    _ensure_projection_ready(project_id)
    return get_project_state_payload(project_id)


@mcp.tool()
def kb_get_constraints(project_id: str) -> list[dict[str, Any]]:
    """Return canonical project constraints from PostgreSQL."""
    return get_constraints_payload(project_id)


@mcp.tool()
def kb_get_project_overview(project_id: str) -> dict[str, Any]:
    """Return canonical project overview aggregated from DB truth."""
    _ensure_projection_ready(project_id)
    return get_project_overview_payload(project_id)


@mcp.tool()
def kb_get_active_tasks(project_id: str, limit: int = 10) -> list[dict[str, Any]]:
    """Return active/current/in-progress tasks from PostgreSQL."""
    return get_active_tasks_payload(project_id, limit=limit)


@mcp.tool()
def kb_get_decisions(project_id: str, status: str = "accepted") -> list[dict[str, Any]]:
    """Return canonical decisions; accepted is the default deterministic filter."""
    return get_decisions_payload(project_id, status=status)


@mcp.tool()
def kb_get_components(project_id: str) -> list[dict[str, Any]]:
    """Return canonical components from PostgreSQL."""
    return get_components_payload(project_id)


@mcp.tool()
def kb_get_hypotheses(project_id: str, status: str = "all") -> list[dict[str, Any]]:
    """Return hypotheses from PostgreSQL."""
    return get_hypotheses_payload(project_id, status=status)


@mcp.tool()
def kb_get_links(project_id: str) -> list[dict[str, Any]]:
    """Return canonical links from PostgreSQL."""
    return get_links_payload(project_id)


@mcp.tool()
def kb_get_next_steps(project_id: str) -> dict[str, Any]:
    """Return next-step and active-task context from PostgreSQL."""
    _ensure_projection_ready(project_id)
    return get_next_steps_payload(project_id)


@mcp.tool()
def kb_get_source_refs(project_id: str, section: str = "") -> dict[str, Any]:
    """Return DB-backed source references and audit refs for a project."""
    _ensure_projection_ready(project_id)
    return get_source_refs_payload(project_id, section=section)


@mcp.tool()
def kb_get_graph_projection(project_id: str) -> dict[str, Any]:
    """Return DB-backed graph entities and relations."""
    return get_graph_projection_payload(project_id)


@mcp.tool()
def kb_validate_projection(project_id: str) -> dict[str, Any]:
    """Compare generated markdown projection with DB truth."""
    _ensure_projection_ready(project_id)
    return validate_projection_payload(get_repo_root(), project_id)


@mcp.tool()
def kb_shadow_diagnostics(project_id: str) -> dict[str, Any]:
    """Return canonical parity, projection drift, and readiness diagnostics for shadow mode."""
    _ensure_projection_ready(project_id)
    return build_shadow_diagnostics_payload(get_repo_root(), project_id)


@mcp.tool()
def kb_project_readiness(project_id: str) -> dict[str, Any]:
    """Return a compact readiness verdict for DB-authoritative cutover diagnostics."""
    _ensure_projection_ready(project_id)
    return build_project_readiness_payload(get_repo_root(), project_id)


@mcp.tool()
def kb_list_work_branches(project_id: str, status: str = "all") -> list[dict[str, Any]]:
    """Return work branches for a project."""
    return list_work_branches_payload(project_id, status=status)


@mcp.tool()
def kb_get_branch_state(project_id: str, branch_id: str) -> dict[str, Any]:
    """Return branch state plus branch execution state."""
    return get_branch_state_payload(project_id, branch_id)


@mcp.tool()
def kb_get_branch_notes(project_id: str, branch_id: str, kind: str = "all") -> list[dict[str, Any]]:
    """Return branch notes for a project branch."""
    return get_branch_notes_payload(project_id, branch_id, kind=kind)


@mcp.tool()
def kb_get_branch_tasks(project_id: str, branch_id: str) -> list[dict[str, Any]]:
    """Return branch-task links joined with canonical backlog items."""
    return get_branch_tasks_payload(project_id, branch_id)


@mcp.tool()
def kb_get_branch_bootstrap(project_id: str, branch_id: str) -> dict[str, Any]:
    """Return canonical context plus branch context without promoting branch facts into canonical state."""
    return get_branch_bootstrap_payload(project_id, branch_id)


def _ensure_projection_ready(project_id: str) -> None:
    try:
        ensure_projection_fresh_on_read(
            repo_root=get_repo_root(),
            settings=DBSettings.from_env(),
            project_id=project_id,
        )
    except Exception:
        return


@mcp.tool()
def kb_create_merge_draft(
    project_id: str,
    sources_json: str,
    code_summary: str = "",
) -> dict[str, Any]:
    """Create an audit/draft area for merging dialog bundles and optional code summary into canonical KB."""
    result = create_merge_draft(
        repo_root=get_repo_root(),
        project_id=project_id,
        sources_json=sources_json,
        code_summary=code_summary,
    )
    return {
        "project_id": result.project_id,
        "merge_id": result.merge_id,
        "merge_dir": str(result.merge_dir),
        "sources_dir": str(result.sources_dir),
        "drafts_dir": str(result.drafts_dir),
        "sources": [
            {
                "name": source.name,
                "kind": source.kind,
                "raw_path": str(source.raw_path),
                "draft_dir": str(source.draft_dir) if source.draft_dir is not None else "",
                "parsed_files": [str(path) for path in source.parsed_files],
            }
            for source in result.sources
        ],
        "project_status": kb_project_status(result.project_id),
    }
