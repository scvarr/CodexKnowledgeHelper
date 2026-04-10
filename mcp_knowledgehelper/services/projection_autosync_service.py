from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from psycopg.types.json import Jsonb

from ..db.models import MutationApplyResult
from ..db.repositories import DBRepository, DBSettings
from ..project import validate_project_id
from ..readers import list_project_section_states
from .deterministic_read_service import build_bootstrap_projection_payload
from .projection_render_service import detect_projection_drift, render_project_projection


_BOOTSTRAP_SECTION = "09_bootstrap_projection"
_BOOTSTRAP_FILES = (
    "manifest.md",
    "current_state.md",
    "active_constraints.md",
    "next_steps.md",
    "active_task.md",
    "active_adr.md",
)
_CANONICAL_SECTIONS = {"00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links", "08_source_map"}


def after_canonical_mutation(
    *,
    repo_root: Path,
    settings: DBSettings,
    project_id: str,
    mutation_result: MutationApplyResult | None,
    force_projection_refresh: bool = True,
    allow_auto_rehydrate: bool = True,
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    if mutation_result is not None and (not mutation_result.applied or mutation_result.validation_errors):
        return _empty_result()

    repair = _ensure_bootstrap_projection_seed(settings, safe_project_id)
    projection_changed_files: list[str] = []
    projection_written_files: list[Path] = []
    projection_result_payload: dict[str, Any] = {}

    if force_projection_refresh:
        render_result = render_project_projection(repo_root, settings, safe_project_id)
        projection_changed_files = list(render_result.changed_files)
        projection_result_payload = render_result.as_dict()
        projection_written_files = [
            (repo_root / "knowledge_base" / safe_project_id / relative_path).resolve()
            for relative_path in render_result.changed_files
        ]

    affected_sections = set((mutation_result.affected_sections if mutation_result is not None else []) or [])
    if repair["changed"]:
        affected_sections.add(_BOOTSTRAP_SECTION)
    should_rehydrate = allow_auto_rehydrate and bool({"00_project", _BOOTSTRAP_SECTION} & affected_sections)
    auto_rehydrate = _auto_rehydrate_workspace(repo_root, safe_project_id, should_rehydrate)

    return {
        "auto_projection_refresh_executed": bool(force_projection_refresh),
        "auto_projection_repair_actions": repair["actions"],
        "auto_projection_changed_files": projection_changed_files,
        "projection_result": projection_result_payload,
        "projection_written_files": projection_written_files,
        "warnings": [*repair["warnings"], *auto_rehydrate["warnings"]],
        "auto_rehydrate_executed": auto_rehydrate["executed"],
        "auto_rehydrate_projection_path": auto_rehydrate["projection_path"],
        "auto_rehydrate_updated_ai_files": auto_rehydrate["updated_ai_files"],
        "auto_rehydrate_error": auto_rehydrate["error"],
    }


def ensure_projection_fresh_on_read(
    *,
    repo_root: Path,
    settings: DBSettings,
    project_id: str,
) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    if not _has_projection_suspicion(repo_root, settings, safe_project_id):
        return {"auto_projection_self_heal_executed": False, "auto_projection_self_heal_reason": "clean_state"}

    drift = detect_projection_drift(repo_root, settings, safe_project_id)
    if drift.status == "ok":
        return {"auto_projection_self_heal_executed": False, "auto_projection_self_heal_reason": "drift_not_detected"}

    render_result = render_project_projection(repo_root, settings, safe_project_id)
    return {
        "auto_projection_self_heal_executed": True,
        "auto_projection_self_heal_reason": "drift_detected",
        "auto_projection_changed_files": list(render_result.changed_files),
        "issues_before_repair": list(drift.issues),
    }


def _empty_result() -> dict[str, Any]:
    return {
        "auto_projection_refresh_executed": False,
        "auto_projection_repair_actions": [],
        "auto_projection_changed_files": [],
        "projection_result": {},
        "projection_written_files": [],
        "warnings": [],
        "auto_rehydrate_executed": False,
        "auto_rehydrate_projection_path": "",
        "auto_rehydrate_updated_ai_files": [],
        "auto_rehydrate_error": "",
    }


def _ensure_bootstrap_projection_seed(settings: DBSettings, project_id: str) -> dict[str, Any]:
    repository = DBRepository(settings)
    rows = repository.fetch_all(
        f"""
        SELECT artifact_id, artifact_kind, source_ref, raw_text, payload_json
        FROM "{settings.schema}"."import_artifacts"
        WHERE project_id = %s AND section_name = %s
        ORDER BY artifact_id
        """,
        (project_id, _BOOTSTRAP_SECTION),
    )
    existing_map = _existing_bootstrap_file_map(rows)
    generated_map = _build_bootstrap_projection_files(project_id)
    needs_repair = _needs_legacy_repair(rows)
    has_exact_seed = (
        set(existing_map.keys()) == set(generated_map.keys())
        and all(existing_map.get(name, "") == generated_map.get(name, "") for name in generated_map)
        and not needs_repair
    )
    if has_exact_seed:
        return {"changed": False, "actions": [], "warnings": []}

    actions: list[str] = []
    if needs_repair:
        actions.append("repair_legacy_bootstrap_projection_artifacts")
    actions.append("seed_bootstrap_projection_from_db_state")

    with repository.transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f'DELETE FROM "{settings.schema}"."import_artifacts" WHERE project_id = %s AND section_name = %s',
                (project_id, _BOOTSTRAP_SECTION),
            )
            for file_name in _BOOTSTRAP_FILES:
                artifact_id = f"bootstrap-projection-{file_name.replace('.md', '').replace('_', '-')}"
                source_ref = f"{project_id}/{_BOOTSTRAP_SECTION}/{file_name}"
                raw_text = generated_map[file_name]
                cur.execute(
                    f"""
                    INSERT INTO "{settings.schema}"."import_artifacts"(
                        project_id, artifact_id, section_name, artifact_kind, raw_text, payload_json, source_ref, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (project_id, artifact_id) DO UPDATE SET
                        section_name = EXCLUDED.section_name,
                        artifact_kind = EXCLUDED.artifact_kind,
                        raw_text = EXCLUDED.raw_text,
                        payload_json = EXCLUDED.payload_json,
                        source_ref = EXCLUDED.source_ref,
                        status = EXCLUDED.status
                    """,
                    (
                        project_id,
                        artifact_id,
                        _BOOTSTRAP_SECTION,
                        "bootstrap_projection_file",
                        raw_text,
                        Jsonb({"bootstrap_file": file_name, "raw_name": f"{_BOOTSTRAP_SECTION}/{file_name}"}),
                        source_ref,
                        "active",
                    ),
                )

    return {"changed": True, "actions": actions, "warnings": []}


def _build_bootstrap_projection_files(project_id: str) -> dict[str, str]:
    payload = build_bootstrap_projection_payload(project_id)
    project_id_value = str(payload.get("project_id", "")).strip() or project_id
    bootstrap_mode = str(payload.get("bootstrap_mode", "rehydrate") or "rehydrate")
    active_task = str(payload.get("active_task", "") or "")
    current_focus = str(payload.get("current_focus", "") or "")
    active_adr = str(payload.get("active_adr", "") or "")
    next_step = str(payload.get("next_step", "") or "")
    last_sync = str(payload.get("last_sync", "") or "")
    active_constraints = [str(item).strip() for item in (payload.get("active_constraints") or []) if str(item).strip()]

    materialize = payload.get("materialize") if isinstance(payload.get("materialize"), dict) else {}
    core_files = [str(item).strip() for item in (materialize.get("core_files") or []) if str(item).strip()]

    manifest_lines = [
        "# Project Memory Manifest",
        "",
        f"- ProjectId: `{project_id_value}`",
        f"- BootstrapMode: `{bootstrap_mode}`",
        f"- ActiveTask: `{active_task}`",
        "- ActiveConstraints:",
    ]
    for item in active_constraints:
        manifest_lines.append(f"  - `{item}`")
    manifest_lines.extend(
        [
            f"- CurrentFocus: `{current_focus}`",
            f"- ActiveADR: `{active_adr}`",
            "- Materialize:",
        ]
    )
    for item in core_files:
        manifest_lines.append(f"  - `{item}`")
    manifest_lines.append(f"- LastSync: `{last_sync}`")

    current_state_lines = [
        "# Current State",
        "",
        f"- Current focus: `{current_focus}`",
        f"- Next step: `{next_step}`",
    ]
    active_constraints_lines = ["# Active Constraints", ""]
    active_constraints_lines.extend(f"- {item}" for item in active_constraints)
    next_steps_lines = ["# Next Steps", "", f"- {next_step}" if next_step else "- Keep the active task moving."]
    active_task_lines = ["# Active Task", "", f"- `{active_task}`"]
    active_adr_lines = ["# Active ADR", "", f"- `{active_adr}`"]

    return {
        "manifest.md": _finalize_lines(manifest_lines),
        "current_state.md": _finalize_lines(current_state_lines),
        "active_constraints.md": _finalize_lines(active_constraints_lines),
        "next_steps.md": _finalize_lines(next_steps_lines),
        "active_task.md": _finalize_lines(active_task_lines),
        "active_adr.md": _finalize_lines(active_adr_lines),
    }


def _finalize_lines(lines: list[str]) -> str:
    return "\n".join(lines).rstrip() + "\n"


def _existing_bootstrap_file_map(rows: list[dict[str, Any]]) -> dict[str, str]:
    by_file: dict[str, str] = {}
    for row in rows:
        file_name = _bootstrap_file_name_from_row(row)
        if not file_name:
            continue
        by_file[file_name] = str(row.get("raw_text", "") or "")
    return by_file


def _bootstrap_file_name_from_row(row: dict[str, Any]) -> str:
    payload = row.get("payload_json") if isinstance(row.get("payload_json"), dict) else {}
    file_name = str(payload.get("bootstrap_file", "")).strip()
    if file_name:
        return file_name
    source_ref = str(row.get("source_ref", "")).strip().replace("\\", "/")
    marker = f"/{_BOOTSTRAP_SECTION}/"
    if marker in source_ref:
        candidate = source_ref.split(marker, 1)[1].strip()
        if candidate in _BOOTSTRAP_FILES:
            return candidate
    return ""


def _needs_legacy_repair(rows: list[dict[str, Any]]) -> bool:
    for row in rows:
        artifact_kind = str(row.get("artifact_kind", "")).strip()
        if artifact_kind == "bootstrap_projection_file":
            continue
        if artifact_kind == "unresolved_section":
            payload = row.get("payload_json") if isinstance(row.get("payload_json"), dict) else {}
            if str(payload.get("reason", "")).strip() == "unsupported_section_family":
                return True
    return False


def _has_projection_suspicion(repo_root: Path, settings: DBSettings, project_id: str) -> bool:
    rows = list_project_section_states(settings, project_id)
    if not rows:
        return True
    section_names = {str(row.get("section_name") or "") for row in rows}
    required_sections = set(_CANONICAL_SECTIONS) | {_BOOTSTRAP_SECTION}
    if not required_sections.issubset(section_names):
        return True
    for row in rows:
        section_name = str(row.get("section_name") or "")
        status = str(row.get("status") or "").strip().lower()
        if section_name in required_sections and status in {"dirty", "drifted", "missing_projection"}:
            return True
        if section_name in required_sections and _file_mtime_exceeds_projection_time(repo_root, row):
            return True
    return False


def _file_mtime_exceeds_projection_time(repo_root: Path, row: dict[str, Any]) -> bool:
    file_path_raw = str(row.get("file_path") or "").strip()
    last_projection_at = row.get("last_projection_at")
    if not file_path_raw or not last_projection_at:
        return False
    file_path = Path(file_path_raw)
    if not file_path.is_absolute():
        file_path = (repo_root / file_path_raw).resolve()
    if not file_path.exists():
        return True
    try:
        projection_dt = _to_datetime(last_projection_at)
    except Exception:
        return False
    file_mtime = datetime.fromtimestamp(file_path.stat().st_mtime, tz=timezone.utc)
    return file_mtime > projection_dt


def _to_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        raise ValueError("empty datetime value")
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _should_auto_rehydrate(affected_sections: set[str]) -> bool:
    return bool({"00_project", _BOOTSTRAP_SECTION} & affected_sections)


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_ai_files(repo_root: Path) -> dict[str, str]:
    ai_root = repo_root / "ai"
    if not ai_root.exists():
        return {}
    snapshot: dict[str, str] = {}
    for path in sorted(ai_root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(repo_root).as_posix()
        snapshot[relative] = _hash_file(path)
    return snapshot


def _diff_ai_files(before: dict[str, str], after: dict[str, str]) -> list[str]:
    changed: list[str] = []
    keys = set(before) | set(after)
    for key in sorted(keys):
        if before.get(key) != after.get(key):
            changed.append(key)
    return changed


def _auto_rehydrate_workspace(repo_root: Path, project_id: str, enabled: bool) -> dict[str, Any]:
    if not enabled:
        return {
            "executed": False,
            "projection_path": "",
            "updated_ai_files": [],
            "error": "",
            "warnings": [],
        }

    script_path = (repo_root / "scripts" / "rehydrate_from_projection.py").resolve()
    if not script_path.exists():
        return {
            "executed": False,
            "projection_path": "",
            "updated_ai_files": [],
            "error": "",
            "warnings": [f"Auto-rehydrate skipped: missing script {script_path}"],
        }

    projection_payload = build_bootstrap_projection_payload(project_id)
    projection_path = (repo_root / ".codex" / "tmp" / f"{project_id}-bootstrap-projection.json").resolve()
    projection_path.parent.mkdir(parents=True, exist_ok=True)
    projection_path.write_text(json.dumps(projection_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    before = _snapshot_ai_files(repo_root)
    completed = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--projection-file",
            str(projection_path),
            "--root",
            str(repo_root),
        ],
        cwd=str(repo_root),
        text=True,
        capture_output=True,
    )
    if completed.returncode != 0:
        output = (completed.stderr or completed.stdout or "").strip()
        return {
            "executed": False,
            "projection_path": str(projection_path),
            "updated_ai_files": [],
            "error": output or "Auto-rehydrate failed.",
            "warnings": [],
        }
    after = _snapshot_ai_files(repo_root)
    return {
        "executed": True,
        "projection_path": str(projection_path),
        "updated_ai_files": _diff_ai_files(before, after),
        "error": "",
        "warnings": [],
    }
