"""Minimal orchestration for a KB-first bootstrap workspace."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
import sys
from typing import Any

from repo_map import build_repo_map, render_repo_map


CORE_FILES = {
    "AGENTS.md",
    "README_AI.md",
    "ai/context/project_memory_manifest.md",
    "ai/context/current_state.md",
    "ai/context/active_constraints.md",
    "ai/context/current_task.md",
    "ai/context/next_steps.md",
    "ai/artifacts/RepoMap.md",
    "ai/artifacts/ChangeLog_AI.md",
}

SYSTEM_ADRS = {
    "ADR-0001-bootstrap.md",
    "ADR-0002-kb-first-bootstrap.md",
}

REQUIRED_PROJECTION_FIELDS = (
    "project_id",
    "bootstrap_mode",
    "active_task",
    "active_constraints",
    "current_focus",
    "active_adr",
    "materialize",
    "last_sync",
    "source_of_truth",
)

REHYDRATE_COMPATIBLE_BOOTSTRAP_MODES = {"rehydrate", "rehydrated"}


@dataclass
class WorkspacePaths:
    root: Path
    manifest: Path
    current_state: Path
    active_constraints: Path
    current_task: Path
    next_steps: Path
    repo_map: Path
    changelog: Path
    task_items_dir: Path
    adr_dir: Path
    backlog: Path
    active: Path
    done: Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage a KB-first local bootstrap projection.")
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[1],
        type=Path,
        help="Workspace root. Defaults to the parent of scripts/.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Prepare a cold-start local projection.")
    init_parser.add_argument("--project-id", required=True, help="Project identifier in KB.")
    init_parser.add_argument("--project-name", default="TODO", help="Short project name.")
    init_parser.add_argument("--dry-run", action="store_true", help="Show actions without writing files.")

    rehydrate_parser = subparsers.add_parser("rehydrate", help="Materialize a local projection from KB.")
    rehydrate_parser.add_argument("--projection-file", type=Path, help="Path to BootstrapProjection JSON.")
    rehydrate_parser.add_argument("--projection-json", help="BootstrapProjection JSON string.")
    rehydrate_parser.add_argument("--dry-run", action="store_true", help="Show actions without writing files.")

    sync_parser = subparsers.add_parser(
        "sync",
        help="Build a canonical KB update bundle for the bootstrap projection.",
    )
    sync_parser.add_argument("--project-id", required=True, help="Project identifier in KB.")
    sync_parser.add_argument("--output", type=Path, default=None, help="Write bundle to this path instead of stdout.")
    sync_parser.add_argument(
        "--include-repo-map",
        action="store_true",
        help="Include the local RepoMap as an explicit bootstrap artifact.",
    )
    sync_parser.add_argument("--dry-run", action="store_true", help="Show actions without writing files.")

    prune_parser = subparsers.add_parser("prune", help="Drop non-active task and ADR files after sync.")
    prune_parser.add_argument("--keep-task", default="ACTIVE.md", help="Task item filename to preserve.")
    prune_parser.add_argument("--keep-adr", default="ACTIVE.md", help="ADR filename to preserve.")
    prune_parser.add_argument("--dry-run", action="store_true", help="Show actions without writing files.")

    drop_parser = subparsers.add_parser(
        "drop-project",
        help="Preview or execute project deletion via canonical lifecycle service.",
    )
    drop_parser.add_argument("--project-id", required=True, help="Project identifier in KB.")
    drop_parser.add_argument("--execute", action="store_true", help="Execute destructive deletion. Defaults to dry-run preview.")
    drop_parser.add_argument(
        "--delete-projection",
        dest="delete_projection",
        action="store_true",
        default=True,
        help="Delete generated projection directory (default).",
    )
    drop_parser.add_argument(
        "--keep-projection",
        dest="delete_projection",
        action="store_false",
        help="Keep generated projection directory on disk.",
    )
    drop_parser.add_argument(
        "--delete-lightrag",
        dest="delete_lightrag",
        action="store_true",
        default=True,
        help="Delete derived LightRAG runtime state (default).",
    )
    drop_parser.add_argument(
        "--keep-lightrag",
        dest="delete_lightrag",
        action="store_false",
        help="Keep derived LightRAG runtime state.",
    )

    validate_parser = subparsers.add_parser(
        "validate-bundle",
        help="Preflight-validate an update bundle before kb_apply_update_bundle.",
    )
    validate_parser.add_argument("--project-id", required=True, help="Project identifier in KB.")
    validate_source = validate_parser.add_mutually_exclusive_group(required=True)
    validate_source.add_argument("--bundle-file", type=Path, help="Path to a markdown bundle with # FILE blocks.")
    validate_source.add_argument("--bundle-text", help="Raw markdown bundle text with # FILE blocks.")

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    paths = _build_paths(root)

    if args.command == "init":
        return _handle_init(paths, args.project_id, args.project_name, args.dry_run)
    if args.command == "rehydrate":
        return _handle_rehydrate(paths, args.projection_file, args.projection_json, args.dry_run)
    if args.command == "sync":
        return _handle_sync(paths, args.project_id, args.output, args.include_repo_map, args.dry_run)
    if args.command == "prune":
        return _handle_prune(paths, args.keep_task, args.keep_adr, args.dry_run)
    if args.command == "drop-project":
        return _handle_drop_project(
            project_id=args.project_id,
            execute=args.execute,
            delete_projection=args.delete_projection,
            delete_lightrag=args.delete_lightrag,
        )
    if args.command == "validate-bundle":
        return _handle_validate_bundle(
            project_id=args.project_id,
            bundle_file=args.bundle_file,
            bundle_text=args.bundle_text,
        )
    print("[ERROR] Unknown command.")
    return 1


def _build_paths(root: Path) -> WorkspacePaths:
    return WorkspacePaths(
        root=root,
        manifest=root / "ai" / "context" / "project_memory_manifest.md",
        current_state=root / "ai" / "context" / "current_state.md",
        active_constraints=root / "ai" / "context" / "active_constraints.md",
        current_task=root / "ai" / "context" / "current_task.md",
        next_steps=root / "ai" / "context" / "next_steps.md",
        repo_map=root / "ai" / "artifacts" / "RepoMap.md",
        changelog=root / "ai" / "artifacts" / "ChangeLog_AI.md",
        task_items_dir=root / "ai" / "tasks" / "items",
        adr_dir=root / "ai" / "adr",
        backlog=root / "ai" / "tasks" / "backlog.md",
        active=root / "ai" / "tasks" / "active.md",
        done=root / "ai" / "tasks" / "done.md",
    )


def _handle_init(paths: WorkspacePaths, project_id: str, project_name: str, dry_run: bool) -> int:
    actions = [
        ("write", paths.manifest),
        ("ensure", paths.current_state),
        ("ensure", paths.active_constraints),
        ("ensure", paths.current_task),
        ("ensure", paths.next_steps),
        ("write", paths.repo_map),
    ]
    if dry_run:
        _print_actions("init", actions)
        return 0

    projection = {
        "project_id": project_id,
        "bootstrap_mode": "cold_start",
        "active_task": "",
        "active_constraints": [
            "Project not in KB yet. Capture the first canonical bundle after the first meaningful step.",
            "Treat the local workspace as an execution snapshot, not as the full project archive.",
        ],
        "current_focus": "Define the first active task and prepare the initial KB capture.",
        "active_adr": "",
        "materialize": {
            "core_files": [
                "AGENTS.md",
                "README_AI.md",
                "ai/context/project_memory_manifest.md",
                "ai/context/next_steps.md",
                "ai/artifacts/RepoMap.md",
            ],
            "task_refs": [],
            "adr_refs": [],
            "on_demand_context": [],
            "prune_recommended": True,
        },
        "last_sync": "not_captured",
        "source_of_truth": {
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
        "project_name": project_name,
    }
    _write_projection(paths, projection)
    print(f"[OK] Initialized cold-start projection for {project_id}: {paths.root}")
    return 0


def _handle_rehydrate(
    paths: WorkspacePaths,
    projection_file: Path | None,
    projection_json: str | None,
    dry_run: bool,
) -> int:
    projection = _load_projection_payload(projection_file, projection_json)
    actions = [
        ("write", paths.manifest),
        ("write", paths.current_state),
        ("write", paths.active_constraints),
        ("write", paths.current_task),
        ("ensure", paths.next_steps),
        ("write", paths.repo_map),
    ]
    if dry_run:
        _print_actions("rehydrate", actions)
        return 0

    _write_projection(paths, projection)
    print(f"[OK] Rehydrated local projection for {projection['project_id']}: {paths.root}")
    return 0


def _handle_sync(
    paths: WorkspacePaths,
    project_id: str,
    output: Path | None,
    include_repo_map: bool,
    dry_run: bool,
) -> int:
    manifest_project_id = _read_manifest_project_id(paths.manifest)
    if manifest_project_id and manifest_project_id != project_id:
        print(
            "[ERROR] ProjectId mismatch: "
            f"manifest has `{manifest_project_id}` but sync requested `{project_id}`."
        )
        print("[HINT] Rehydrate workspace for the target project before sync.")
        return 1

    bundle = _build_update_bundle(paths, project_id, include_repo_map=include_repo_map)
    target = output.resolve() if output else None

    if dry_run:
        print("[DRY-RUN] Canonical bundle will include:")
        for relative_path in _projection_bundle_paths(include_repo_map):
            print(f"  - {relative_path}")
        if target:
            print(f"[DRY-RUN] Output path: {target}")
        return 0

    if target:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(bundle, encoding="utf-8")
        print(f"[OK] Wrote bootstrap projection update bundle: {target}")
    else:
        print(bundle)
    _update_last_sync(paths.manifest)
    return 0


def _handle_prune(paths: WorkspacePaths, keep_task: str, keep_adr: str, dry_run: bool) -> int:
    task_candidates = [path for path in paths.task_items_dir.glob("*.md") if path.name != keep_task]
    adr_candidates = [
        path
        for path in paths.adr_dir.glob("ADR-*.md")
        if path.name not in SYSTEM_ADRS and path.name != keep_adr
    ]
    active_adr_stub = paths.adr_dir / "ACTIVE.md"
    if active_adr_stub.exists() and active_adr_stub.name != keep_adr:
        adr_candidates.append(active_adr_stub)
    actions = [("delete", path) for path in sorted({*task_candidates, *adr_candidates})]

    if dry_run:
        _print_actions("prune", actions or [("keep", paths.root)])
        return 0

    for _, path in actions:
        path.unlink(missing_ok=True)
    _rebuild_indices(paths)
    print("[OK] Pruned non-active local projection files.")
    return 0


def _handle_drop_project(
    *,
    project_id: str,
    execute: bool,
    delete_projection: bool,
    delete_lightrag: bool,
) -> int:
    try:
        result = _drop_project_payload(
            project_id=project_id,
            dry_run=not execute,
            delete_projection=delete_projection,
            delete_lightrag=delete_lightrag,
        )
    except Exception as exc:
        print(f"[ERROR] drop-project failed: {exc}")
        return 1

    if not isinstance(result, dict):
        print("[ERROR] drop-project returned invalid response type.")
        return 1

    planned_actions = result.get("planned_actions")
    report = result.get("report")
    if not isinstance(planned_actions, list) or not isinstance(report, dict):
        print("[ERROR] drop-project returned invalid response payload.")
        return 1

    project_report = report.get("project") if isinstance(report.get("project"), dict) else {}
    projection_report = report.get("projection") if isinstance(report.get("projection"), dict) else {}
    lightrag_report = report.get("lightrag") if isinstance(report.get("lightrag"), dict) else {}

    if not execute:
        print(f"[DRY-RUN] planned_actions: {len(planned_actions)}")
        for action in planned_actions:
            print(f"  - {action}")
        print(f"[DRY-RUN] project.exists: {bool(project_report.get('exists'))}")
        print(f"[DRY-RUN] projection.exists: {bool(projection_report.get('exists'))}")
        print(f"[DRY-RUN] lightrag.doc_ids: {len(lightrag_report.get('doc_ids') or [])}")
        print(f"[DRY-RUN] lightrag.entities: {len(lightrag_report.get('entity_names') or [])}")
        return 0

    applied = bool(result.get("applied"))
    print(f"[OK] drop-project applied: {applied}")
    print(f"[OK] deleted_projection_files_count: {int(result.get('deleted_projection_files_count') or 0)}")
    print(f"[OK] deleted_doc_ids: {len(result.get('deleted_doc_ids') or [])}")
    print(f"[OK] deleted_entities: {len(result.get('deleted_entities') or [])}")
    return 0 if applied else 1


def _drop_project_payload(
    *,
    project_id: str,
    dry_run: bool,
    delete_projection: bool,
    delete_lightrag: bool,
) -> dict[str, Any]:
    try:
        from mcp_lightrag.services.lifecycle_service import drop_project_payload
    except ModuleNotFoundError:
        repo_root = str(Path(__file__).resolve().parents[1])
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from mcp_lightrag.services.lifecycle_service import drop_project_payload

    return drop_project_payload(
        project_id=project_id,
        dry_run=dry_run,
        delete_projection=delete_projection,
        delete_lightrag=delete_lightrag,
    )


def _handle_validate_bundle(
    *,
    project_id: str,
    bundle_file: Path | None,
    bundle_text: str | None,
) -> int:
    try:
        text = _load_bundle_text(bundle_file=bundle_file, bundle_text=bundle_text)
    except Exception as exc:
        print(f"[ERROR] Cannot read bundle: {exc}")
        return 1

    parse_warnings: list[str] = []
    adapter_warnings: list[str] = []
    try:
        parsed, parse_warnings = _parse_legacy_bundle_for_validation(project_id=project_id, bundle_text=text)
        graph_validation_errors = _preflight_graph_relation_errors(parsed)
        settings, adapter_result, db_validation_fn = _build_validation_payload(project_id=project_id, parsed_files=parsed, bundle_text=text)
        adapter_warnings = adapter_result.warnings
        validation_errors = [*graph_validation_errors, *adapter_result.validation_errors]
        if validation_errors:
            print("[ERROR] Bundle preflight validation failed:")
            for item in validation_errors:
                print(f"  - {item}")
            return 1
        try:
            db_validation_errors = db_validation_fn(settings, adapter_result.bundle)
        except Exception as exc:
            db_validation_errors = []
            parse_warnings.append(f"DB validation skipped: {exc}")
    except Exception as exc:
        print(f"[ERROR] Bundle preflight validation failed: {exc}")
        return 1

    if db_validation_errors:
        if _only_project_missing_errors(db_validation_errors, project_id):
            parse_warnings.append(
                "DB validation reported missing project in current environment; "
                "adapter-level preflight passed and DB-level checks were skipped."
            )
        else:
            print("[ERROR] Bundle preflight validation failed:")
            for item in db_validation_errors:
                print(f"  - {item}")
            return 1

    print(f"[OK] Bundle preflight validation passed for project `{project_id}`.")
    if parse_warnings or adapter_warnings:
        print("[WARN] Validation warnings:")
        for item in [*parse_warnings, *adapter_warnings]:
            print(f"  - {item}")
    return 0


def _load_projection_payload(projection_file: Path | None, projection_json: str | None) -> dict[str, Any]:
    if projection_file is None and not projection_json:
        raise ValueError("Provide --projection-file or --projection-json for rehydrate.")
    if projection_file is not None and projection_json:
        raise ValueError("Use either --projection-file or --projection-json, not both.")
    if projection_file is not None:
        projection = json.loads(projection_file.read_text(encoding="utf-8"))
    else:
        projection = json.loads(projection_json or "{}")
    return validate_projection_payload(projection)


def _load_bundle_text(*, bundle_file: Path | None, bundle_text: str | None) -> str:
    if bundle_file is not None and bundle_text:
        raise ValueError("Use either --bundle-file or --bundle-text, not both.")
    if bundle_file is None and not bundle_text:
        raise ValueError("Provide --bundle-file or --bundle-text.")
    if bundle_file is not None:
        return bundle_file.read_text(encoding="utf-8")
    return str(bundle_text or "")


def _ensure_repo_root_on_syspath() -> None:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "mcp_lightrag").is_dir():
            candidate_str = str(candidate)
            if candidate_str not in sys.path:
                sys.path.insert(0, candidate_str)
            return


def _parse_legacy_bundle_for_validation(*, project_id: str, bundle_text: str) -> tuple[list[tuple[str, str]], list[str]]:
    try:
        from parse_lightrag_bundle import maybe_split_files, normalize_bundle_text, parse_bundle
        from mcp_lightrag.services.mutation_apply_service import validate_bundle_file_path
    except ModuleNotFoundError:
        _ensure_repo_root_on_syspath()
        from parse_lightrag_bundle import maybe_split_files, normalize_bundle_text, parse_bundle
        from mcp_lightrag.services.mutation_apply_service import validate_bundle_file_path

    normalized_bundle_text, parse_warnings = normalize_bundle_text(bundle_text)
    parsed = maybe_split_files(parse_bundle(normalized_bundle_text), split=True)
    normalized = [(validate_bundle_file_path(project_id, raw_name).as_posix(), content) for raw_name, content in parsed]
    return normalized, parse_warnings


def _build_validation_payload(*, project_id: str, parsed_files: list[tuple[str, str]], bundle_text: str) -> tuple[Any, Any, Any]:
    try:
        from mcp_lightrag.db.repositories import DBSettings
        from mcp_lightrag.db.transactions import validate_structured_mutation_bundle
        from mcp_lightrag.services.bundle_adapter import build_structured_bundle_from_parsed_files
    except ModuleNotFoundError:
        _ensure_repo_root_on_syspath()
        from mcp_lightrag.db.repositories import DBSettings
        from mcp_lightrag.db.transactions import validate_structured_mutation_bundle
        from mcp_lightrag.services.bundle_adapter import build_structured_bundle_from_parsed_files

    adapter_result = build_structured_bundle_from_parsed_files(
        project_id=project_id,
        parsed_files=parsed_files,
        audit_source_ref=f"preflight/{project_id}/bundle.md",
        audit_kind="preflight_bundle",
        audit_raw_text=bundle_text,
        source_metadata={"adapter": "file_blocks", "mode": "preflight"},
    )
    settings = DBSettings.from_env()
    return settings, adapter_result, validate_structured_mutation_bundle


def _preflight_graph_relation_errors(parsed_files: list[tuple[str, str]]) -> list[str]:
    errors: list[str] = []
    arrow_line_re = re.compile(r"^\s*[^#\n].+->.+->.+$", flags=re.MULTILINE)
    for raw_name, content in parsed_files:
        normalized = raw_name.replace("\\", "/")
        if not (normalized == "graph_relations.md" or normalized.startswith("graph_relations/")):
            continue
        has_structured_fields = all(marker in content for marker in ("Source:", "Relation:", "Target:"))
        if arrow_line_re.search(content) and not has_structured_fields:
            errors.append(
                f"{normalized}: graph_relations requires structured records with Source/Relation/Target fields; "
                "free-form `A -> rel -> B` lines are not allowed."
            )
    return errors


def _only_project_missing_errors(errors: list[str], project_id: str) -> bool:
    if not errors:
        return False
    marker = f"project '{project_id}' does not exist"
    return all(marker in item for item in errors)


def validate_projection_payload(
    projection: Any,
    *,
    require_rehydrate_mode: bool = False,
) -> dict[str, Any]:
    if not isinstance(projection, dict):
        raise ValueError("Projection payload must be a JSON object.")

    missing_fields = [field for field in REQUIRED_PROJECTION_FIELDS if field not in projection]
    if missing_fields:
        joined = ", ".join(missing_fields)
        raise ValueError(f"Projection payload is missing required fields: {joined}")

    bootstrap_mode = str(projection["bootstrap_mode"]).strip()
    if require_rehydrate_mode and bootstrap_mode not in REHYDRATE_COMPATIBLE_BOOTSTRAP_MODES:
        allowed = ", ".join(sorted(REHYDRATE_COMPATIBLE_BOOTSTRAP_MODES))
        raise ValueError(f"Projection payload has unsupported bootstrap_mode `{bootstrap_mode}`; expected one of: {allowed}")

    return projection


def _write_projection(paths: WorkspacePaths, projection: dict[str, Any]) -> None:
    project_name = projection.get("project_name") or projection.get("project_id", "TODO")
    project_id = projection["project_id"]
    bootstrap_mode = projection.get("bootstrap_mode", "rehydrate")
    active_task = projection.get("active_task", "")
    active_constraints = projection.get("active_constraints", [])
    current_focus = projection.get("current_focus", "")
    active_adr = projection.get("active_adr", "")
    materialize = projection.get("materialize", {})
    last_sync = projection.get("last_sync", "")
    source_of_truth = projection.get(
        "source_of_truth",
        {
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
    )

    paths.manifest.parent.mkdir(parents=True, exist_ok=True)
    paths.current_state.parent.mkdir(parents=True, exist_ok=True)
    paths.repo_map.parent.mkdir(parents=True, exist_ok=True)
    paths.task_items_dir.mkdir(parents=True, exist_ok=True)
    paths.adr_dir.mkdir(parents=True, exist_ok=True)

    paths.manifest.write_text(
        _render_manifest(
            project_name=project_name,
            project_id=project_id,
            bootstrap_mode=bootstrap_mode,
            active_task=active_task,
            active_constraints=active_constraints,
            current_focus=current_focus,
            active_adr=active_adr,
            materialize=materialize,
            last_sync=last_sync,
            source_of_truth=source_of_truth,
        ),
        encoding="utf-8",
    )
    paths.current_state.write_text(
        "# Current State\n\n"
        f"- Local projection prepared for `{project_id}`.\n"
        f"- Current focus: {current_focus or 'Fetch any missing KB context on demand.'}\n"
        "- Long-term memory remains in PostgreSQL project_memory.\n",
        encoding="utf-8",
    )
    constraints_lines = active_constraints or ["No explicit active constraints were returned by KB."]
    paths.active_constraints.write_text(
        "# Active Constraints\n\n" + "\n".join(f"- {line}" for line in constraints_lines) + "\n",
        encoding="utf-8",
    )
    paths.current_task.write_text(
        "# Current Task\n\n"
        f"- CanonicalRef: `{active_task or 'TODO'}`\n"
        f"- CurrentFocus: `{current_focus or 'TODO'}`\n"
        "- Scope: Only the next meaningful step.\n",
        encoding="utf-8",
    )
    if not paths.next_steps.exists():
        paths.next_steps.write_text(
            "# Next Steps\n\n"
            "- Confirm the active task.\n"
            "- Execute one meaningful step.\n"
            "- Sync the updated projection back to KB.\n",
            encoding="utf-8",
        )
    _write_repo_map(paths)
    _write_active_stub(paths.task_items_dir / "ACTIVE.md", "Task", active_task)
    _write_active_stub(paths.adr_dir / "ACTIVE.md", "ADR", active_adr)
    _ensure_projection_indices(paths)


def _write_active_stub(path: Path, kind: str, canonical_ref: str) -> None:
    if not canonical_ref:
        path.unlink(missing_ok=True)
        return
    path.write_text(
        f"# Active {kind}\n\n"
        f"- CanonicalRef: `{canonical_ref}`\n"
        "- LocalRole: `rehydrated stub`\n"
        "- Notes: Pull full content from KB only when needed.\n",
        encoding="utf-8",
    )


def _write_repo_map(paths: WorkspacePaths) -> None:
    paths.repo_map.write_text(render_repo_map(build_repo_map(paths.root)), encoding="utf-8")


def _render_manifest(
    *,
    project_name: str,
    project_id: str,
    bootstrap_mode: str,
    active_task: str,
    active_constraints: list[str],
    current_focus: str,
    active_adr: str,
    materialize: dict[str, Any],
    last_sync: str,
    source_of_truth: dict[str, str],
) -> str:
    materialize_files = materialize.get("core_files") or [
        "AGENTS.md",
        "README_AI.md",
        "ai/context/project_memory_manifest.md",
        "ai/context/next_steps.md",
        "ai/artifacts/RepoMap.md",
    ]
    lines = [
        "# Project Memory Manifest",
        "",
        f"- Project: `{project_name}`",
        f"- ProjectId: `{project_id}`",
        f"- BootstrapMode: `{bootstrap_mode}`",
        f"- ActiveTask: `{active_task or 'TODO'}`",
        "- ActiveConstraints:",
    ]
    lines.extend([f"  - `{item}`" for item in (active_constraints or ["TODO"])])
    lines.extend(
        [
            f"- CurrentFocus: `{current_focus or 'TODO'}`",
            f"- ActiveADR: `{active_adr or 'TODO'}`",
            "- Materialize:",
        ]
    )
    lines.extend([f"  - `{item}`" for item in materialize_files])
    lines.extend(
        [
            f"- LastSync: `{last_sync or 'unknown'}`",
            "- SourceOfTruth:",
            f"  - `long_term_memory: {source_of_truth.get('long_term_memory', 'PostgreSQL project_memory')}`",
            f"  - `local_workspace: {source_of_truth.get('local_workspace', 'execution snapshot')}`",
            "",
        ]
    )
    return "\n".join(lines)


def _projection_bundle_paths(include_repo_map: bool) -> list[str]:
    bundle_paths = [
        "09_bootstrap_projection/manifest.md",
        "09_bootstrap_projection/current_state.md",
        "09_bootstrap_projection/active_constraints.md",
        "09_bootstrap_projection/next_steps.md",
    ]
    if include_repo_map:
        bundle_paths.append("09_bootstrap_projection/repo_map.md")
    return bundle_paths


def _build_update_bundle(paths: WorkspacePaths, project_id: str, *, include_repo_map: bool) -> str:
    blocks: list[tuple[str, str]] = [
        ("09_bootstrap_projection/manifest.md", paths.manifest.read_text(encoding="utf-8")),
        ("09_bootstrap_projection/current_state.md", paths.current_state.read_text(encoding="utf-8")),
        ("09_bootstrap_projection/active_constraints.md", paths.active_constraints.read_text(encoding="utf-8")),
        ("09_bootstrap_projection/next_steps.md", paths.next_steps.read_text(encoding="utf-8")),
    ]

    task_ref = _read_canonical_ref(paths.current_task)
    if task_ref:
        blocks.append(
            (
                "09_bootstrap_projection/active_task.md",
                "# Active Task\n\n" f"- `{task_ref}`\n",
            )
        )

    adr_stub = paths.adr_dir / "ACTIVE.md"
    adr_ref = _read_canonical_ref(adr_stub) if adr_stub.exists() else ""
    if adr_ref:
        blocks.append(
            (
                "09_bootstrap_projection/active_adr.md",
                "# Active ADR\n\n" f"- `{adr_ref}`\n",
            )
        )

    if include_repo_map and paths.repo_map.exists():
        blocks.append(("09_bootstrap_projection/repo_map.md", paths.repo_map.read_text(encoding="utf-8")))

    parts = [f"<!-- project_id: {project_id} -->", ""]
    for relative_path, content in blocks:
        parts.append(f"# FILE: {relative_path}")
        parts.append("")
        parts.append(content.rstrip())
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def _read_canonical_ref(path: Path) -> str:
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("- CanonicalRef:"):
            value = stripped.split(":", 1)[1].strip()
            return value.strip("`")
    return ""


def _update_last_sync(manifest_path: Path) -> None:
    if not manifest_path.exists():
        return
    updated: list[str] = []
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("- LastSync:"):
            updated.append(f"- LastSync: `{date.today().isoformat()}`")
        else:
            updated.append(line)
    manifest_path.write_text("\n".join(updated) + "\n", encoding="utf-8")


def _ensure_projection_indices(paths: WorkspacePaths) -> None:
    defaults = {
        paths.backlog: "# Backlog\n\n- Local index is intentionally minimal in KB-first mode.\n",
        paths.done: "# Done\n\n- Historical task archive stays in KB by default.\n",
    }
    for path, content in defaults.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(content, encoding="utf-8")
    _write_active_index(paths)


def _rebuild_indices(paths: WorkspacePaths) -> None:
    _write_active_index(paths)
    paths.backlog.write_text("# Backlog\n\n- Historical backlog stays in KB.\n", encoding="utf-8")
    paths.done.write_text("# Done\n\n- Historical completed tasks stay in KB.\n", encoding="utf-8")


def _write_active_index(paths: WorkspacePaths) -> None:
    active_task_path = paths.task_items_dir / "ACTIVE.md"
    content = "# Active\n\n- [ACTIVE](items/ACTIVE.md)\n" if active_task_path.exists() else "# Active\n\n- TODO\n"
    paths.active.parent.mkdir(parents=True, exist_ok=True)
    paths.active.write_text(content, encoding="utf-8")


def _read_manifest_project_id(manifest_path: Path) -> str:
    if not manifest_path.exists():
        return ""
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("- ProjectId:"):
            return stripped.split(":", 1)[1].strip().strip("`")
    return ""


def _print_actions(command: str, actions: list[tuple[str, Path]]) -> None:
    print(f"[DRY-RUN] Command: {command}")
    for action, path in actions:
        print(f"  - {action} {path}")


if __name__ == "__main__":
    raise SystemExit(main())
