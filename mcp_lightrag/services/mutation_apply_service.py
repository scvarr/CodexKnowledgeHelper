from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import inspect
from pathlib import Path
from typing import Any, Callable

from parse_lightrag_bundle import maybe_split_files, normalize_bundle_text, parse_bundle, sanitize_relative_path

from ..db.repositories import DBRepository, DBSettings
from ..db.transactions import apply_structured_mutation_bundle
from ..project import ProjectIngestError, validate_project_id
from .bundle_adapter import build_structured_bundle_from_parsed_files
from .projection_autosync_service import after_canonical_mutation


@dataclass(frozen=True)
class KnowledgeCaptureResult:
    project_id: str
    audit_path: Path
    written_files: list[Path]
    sync_response: dict[str, Any] | None
    warnings: list[str] = field(default_factory=list)
    mutation_result: dict[str, Any] | None = None
    auto_projection_refresh_executed: bool = False
    auto_projection_repair_actions: list[str] = field(default_factory=list)
    auto_projection_changed_files: list[str] = field(default_factory=list)
    auto_rehydrate_executed: bool = False
    auto_rehydrate_projection_path: str = ""
    auto_rehydrate_updated_ai_files: list[str] = field(default_factory=list)
    auto_rehydrate_error: str = ""


@dataclass(frozen=True)
class KnowledgeUpdateResult:
    project_id: str
    audit_path: Path
    written_files: list[Path]
    sync_response: dict[str, Any] | None
    warnings: list[str] = field(default_factory=list)
    mutation_result: dict[str, Any] | None = None
    auto_projection_refresh_executed: bool = False
    auto_projection_repair_actions: list[str] = field(default_factory=list)
    auto_projection_changed_files: list[str] = field(default_factory=list)
    auto_rehydrate_executed: bool = False
    auto_rehydrate_projection_path: str = ""
    auto_rehydrate_updated_ai_files: list[str] = field(default_factory=list)
    auto_rehydrate_error: str = ""


def validate_bundle_file_path(project_id: str, raw_name: str) -> Path:
    rel_path = sanitize_relative_path(raw_name)
    if rel_path.suffix.lower() != ".md":
        raise ValueError(f"Knowledge bundle can only write markdown files: {raw_name}")
    if rel_path.parts and rel_path.parts[0] in {project_id, "knowledge_base"}:
        raise ValueError(f"Use project-relative paths, not repository paths: {raw_name}")
    return rel_path


def next_audit_path(audit_dir: Path, timestamp: str) -> Path:
    candidate = audit_dir / f"{timestamp}.md"
    if not candidate.exists():
        return candidate
    for index in range(1, 1000):
        candidate = audit_dir / f"{timestamp}-{index:03d}.md"
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Cannot allocate audit filename in {audit_dir}")


def _timestamp(timestamp: str | None) -> str:
    return timestamp or datetime.now().strftime("%Y%m%d-%H%M%S")


def _sync_if_requested(
    project_id: str,
    sync: bool,
    written_files: list[Path],
    sync_func: Callable[[str], dict[str, Any]] | None,
) -> dict[str, Any] | None:
    if not sync:
        return None
    if sync_func is None:
        from .lightrag_sync_service import sync_written_project_files

        sync_func = sync_written_project_files
    try:
        signature = inspect.signature(sync_func)
    except (TypeError, ValueError):
        signature = None
    if signature is not None and "written_files" in signature.parameters:
        return sync_func(project_id, written_files=written_files)
    return sync_func(project_id)


def capture_project_bundle_text(
    *,
    repo_root: Path,
    project_id: str,
    bundle_text: str,
    overwrite: bool = False,
    sync: bool = True,
    timestamp: str | None = None,
    sync_func: Callable[[str], dict[str, Any]] | None = None,
) -> KnowledgeCaptureResult:
    safe_project_id = validate_project_id(project_id)
    parsed, parse_warnings = _parse_legacy_bundle(safe_project_id, bundle_text)
    settings = DBSettings.from_env()
    repository = DBRepository(settings)

    if _project_exists(repository, settings.schema, safe_project_id) and not overwrite:
        raise ProjectIngestError(f"project already exists in DB: {safe_project_id}")

    audit_path = _write_audit_copy(
        repo_root=repo_root,
        base_dir_name="source",
        project_id=safe_project_id,
        bundle_text=bundle_text,
        timestamp=timestamp,
    )
    adapter_result = build_structured_bundle_from_parsed_files(
        project_id=safe_project_id,
        parsed_files=parsed,
        audit_source_ref=_repo_relative(audit_path, repo_root),
        audit_kind="capture_bundle",
        audit_raw_text=bundle_text,
        source_metadata={"adapter": "file_blocks", "mode": "capture"},
    )
    if adapter_result.validation_errors:
        raise ProjectIngestError("; ".join(adapter_result.validation_errors))
    mutation_result = apply_structured_mutation_bundle(settings, adapter_result.bundle)
    if not mutation_result.applied:
        raise ProjectIngestError("; ".join(mutation_result.validation_errors) or "structured mutation bundle failed")

    autosync = after_canonical_mutation(
        repo_root=repo_root,
        settings=settings,
        project_id=safe_project_id,
        mutation_result=mutation_result,
        force_projection_refresh=True,
        allow_auto_rehydrate=True,
    )
    written_files = [Path(path) for path in autosync["projection_written_files"]]
    sync_response = _sync_if_requested(safe_project_id, sync, written_files, sync_func)
    return KnowledgeCaptureResult(
        project_id=safe_project_id,
        audit_path=audit_path,
        written_files=written_files,
        sync_response=sync_response,
        warnings=[*parse_warnings, *adapter_result.warnings, *mutation_result.warnings, *autosync["warnings"]],
        mutation_result=asdict(mutation_result),
        auto_projection_refresh_executed=bool(autosync["auto_projection_refresh_executed"]),
        auto_projection_repair_actions=[str(item) for item in autosync["auto_projection_repair_actions"]],
        auto_projection_changed_files=[str(item) for item in autosync["auto_projection_changed_files"]],
        auto_rehydrate_executed=bool(autosync["auto_rehydrate_executed"]),
        auto_rehydrate_projection_path=str(autosync["auto_rehydrate_projection_path"]),
        auto_rehydrate_updated_ai_files=[str(item) for item in autosync["auto_rehydrate_updated_ai_files"]],
        auto_rehydrate_error=str(autosync["auto_rehydrate_error"]),
    )


def apply_knowledge_update_text(
    *,
    repo_root: Path,
    project_id: str,
    bundle_text: str,
    sync: bool = False,
    timestamp: str | None = None,
    sync_func: Callable[[str], dict[str, Any]] | None = None,
) -> KnowledgeUpdateResult:
    safe_project_id = validate_project_id(project_id)
    parsed, parse_warnings = _parse_legacy_bundle(safe_project_id, bundle_text)
    settings = DBSettings.from_env()
    repository = DBRepository(settings)
    if not _project_exists(repository, settings.schema, safe_project_id):
        raise ProjectIngestError(f"project does not exist in DB: {safe_project_id}")

    audit_path = _write_audit_copy(
        repo_root=repo_root,
        base_dir_name="source_updates",
        project_id=safe_project_id,
        bundle_text=bundle_text,
        timestamp=timestamp,
    )
    adapter_result = build_structured_bundle_from_parsed_files(
        project_id=safe_project_id,
        parsed_files=parsed,
        audit_source_ref=_repo_relative(audit_path, repo_root),
        audit_kind="update_bundle",
        audit_raw_text=bundle_text,
        source_metadata={"adapter": "file_blocks", "mode": "update"},
    )
    if adapter_result.validation_errors:
        raise ProjectIngestError("; ".join(adapter_result.validation_errors))
    mutation_result = apply_structured_mutation_bundle(settings, adapter_result.bundle)
    if not mutation_result.applied:
        raise ProjectIngestError("; ".join(mutation_result.validation_errors) or "structured mutation bundle failed")

    autosync = after_canonical_mutation(
        repo_root=repo_root,
        settings=settings,
        project_id=safe_project_id,
        mutation_result=mutation_result,
        force_projection_refresh=True,
        allow_auto_rehydrate=True,
    )
    written_files = [Path(path) for path in autosync["projection_written_files"]]
    sync_response = _sync_if_requested(safe_project_id, sync, written_files, sync_func)
    return KnowledgeUpdateResult(
        project_id=safe_project_id,
        audit_path=audit_path,
        written_files=written_files,
        sync_response=sync_response,
        warnings=[*parse_warnings, *adapter_result.warnings, *mutation_result.warnings, *autosync["warnings"]],
        mutation_result=asdict(mutation_result),
        auto_projection_refresh_executed=bool(autosync["auto_projection_refresh_executed"]),
        auto_projection_repair_actions=[str(item) for item in autosync["auto_projection_repair_actions"]],
        auto_projection_changed_files=[str(item) for item in autosync["auto_projection_changed_files"]],
        auto_rehydrate_executed=bool(autosync["auto_rehydrate_executed"]),
        auto_rehydrate_projection_path=str(autosync["auto_rehydrate_projection_path"]),
        auto_rehydrate_updated_ai_files=[str(path) for path in autosync["auto_rehydrate_updated_ai_files"]],
        auto_rehydrate_error=str(autosync["auto_rehydrate_error"]),
    )


def _parse_legacy_bundle(project_id: str, bundle_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    normalized_bundle_text, parse_warnings = normalize_bundle_text(bundle_text)
    parsed = maybe_split_files(parse_bundle(normalized_bundle_text), split=True)
    normalized = [(validate_bundle_file_path(project_id, raw_name).as_posix(), content) for raw_name, content in parsed]
    return normalized, parse_warnings


def _write_audit_copy(
    *,
    repo_root: Path,
    base_dir_name: str,
    project_id: str,
    bundle_text: str,
    timestamp: str | None,
) -> Path:
    audit_dir = repo_root / base_dir_name / project_id
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_path = next_audit_path(audit_dir, _timestamp(timestamp))
    audit_path.write_text(bundle_text, encoding="utf-8")
    return audit_path


def _project_exists(repository: DBRepository, schema: str, project_id: str) -> bool:
    row = repository.fetch_one(
        f'SELECT project_id FROM "{schema}"."projects" WHERE project_id = %s',
        (project_id,),
    )
    return row is not None


def _repo_relative(path: Path, repo_root: Path) -> str:
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()
