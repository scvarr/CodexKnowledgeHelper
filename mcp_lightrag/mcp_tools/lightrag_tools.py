from __future__ import annotations

from typing import Any

from .registry import mcp
from ..services.lightrag_sync_service import get_graph_runtime_backend, graph_runtime_health, ingest_project, sync_changed_project


@mcp.tool()
def lightrag_health() -> dict[str, Any]:
    """Return graph runtime health and configuration status."""
    return graph_runtime_health()


@mcp.tool()
def lightrag_ingest_project(
    project_id: str,
    wait_for_completion: bool = True,
    track_timeout_seconds: float | None = None,
    poll_interval_seconds: float | None = None,
) -> dict[str, Any]:
    """Sync deterministic graph projection from PostgreSQL into LightRAG graph API."""
    return ingest_project(
        project_id,
        wait_for_completion=wait_for_completion,
        track_timeout_seconds=track_timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
    )


@mcp.tool()
def lightrag_sync_changed_project(
    project_id: str,
    base_ref: str = "HEAD",
    wait_for_completion: bool = True,
    pipeline_timeout_seconds: float | None = None,
    track_timeout_seconds: float | None = None,
    poll_interval_seconds: float | None = None,
) -> dict[str, Any]:
    """Sync stale deterministic graph sections from PostgreSQL into LightRAG graph API."""
    return sync_changed_project(
        project_id,
        base_ref=base_ref,
        wait_for_completion=wait_for_completion,
        pipeline_timeout_seconds=pipeline_timeout_seconds,
        track_timeout_seconds=track_timeout_seconds,
        poll_interval_seconds=poll_interval_seconds,
    )


@mcp.tool()
def lightrag_pipeline_status() -> dict[str, Any]:
    """Return runtime pipeline status for the graph backend."""
    return {
        "status": "not_applicable",
        "reason": "postgres_native_graph_has_no_pipeline",
        "runtime_backend": get_graph_runtime_backend(),
    }


@mcp.tool()
def lightrag_track_status(track_id: str) -> dict[str, Any]:
    """Return deterministic graph-only ingest track status."""
    del track_id
    return {
        "status": "not_applicable",
        "reason": "graph_only_sync_has_no_document_track",
    }
