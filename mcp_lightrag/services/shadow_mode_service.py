from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from ..db.repositories import DBSettings
from ..project import ProjectIngestError, validate_project_id
from ..readers import get_project_record, list_project_section_states
from .projection_render_service import _load_projection_data, detect_projection_drift


_SHADOW_MODES = {"off", "report_only", "fail_on_mismatch"}
_CANONICAL_SECTIONS = ("00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links")
_LIGHTRAG_TRACKED_SECTIONS = {"graph_entities", "graph_relations"}
_LABEL_LINE_RE = re.compile(r"^(?P<label>[^:\n]+):\s*(?P<value>.+?)\s*$")
_RECORD_HEADING_RE = re.compile(r"^#{2,3}\s+(?P<title>.+?)\s*$")
_LOGICAL_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_HEADING_KEY_ALIASES = {
    "title": "title",
    "название": "title",
    "status": "status",
    "статус": "status",
    "goal": "current_focus",
    "current focus": "current_focus",
    "суть": "current_focus",
    "active task": "active_task",
    "активная задача": "active_task",
    "next step": "next_step",
    "следующий шаг": "next_step",
    "constraints": "constraints",
    "ограничения": "constraints",
}
_LABEL_KEY_ALIASES = {
    **_HEADING_KEY_ALIASES,
    "name": "name",
    "priority": "priority",
    "приоритет": "priority",
    "type": "type",
    "тип": "type",
    "source": "source",
    "источник": "source",
    "target": "target",
    "цель": "target",
    "description": "description",
    "описание": "description",
    "решение": "decision_text",
    "designation": "description",
    "назначение": "description",
}
_NARRATIVE_KEYS = {"description", "decision_text"}


def get_shadow_mode() -> str:
    mode = os.environ.get("KNOWLEDGEHELPER_SHADOW_MODE", "off").strip().lower() or "off"
    return mode if mode in _SHADOW_MODES else "off"


def build_shadow_diagnostics_payload(repo_root: Path, project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    settings = DBSettings.from_env()
    project = get_project_record(settings, safe_project_id)
    if project is None:
        return {
            "project_id": safe_project_id,
            "shadow_mode": get_shadow_mode(),
            "overall_status": "not_ready",
            "reader_parity": {"checked_sections": [], "matched_sections": [], "mismatched_sections": [], "mismatch_count": 0},
            "projection_drift": {"status": "missing_project", "issues": [f"project does not exist in DB: {safe_project_id}"], "mismatched_sections": []},
            "lightrag_sync_state": {"stale_sections": [], "synced_sections": [], "status": "missing_project", "warnings": []},
            "mismatched_sections": [],
            "warnings": [f"project does not exist in DB: {safe_project_id}"],
        }

    reader_parity = _build_reader_parity(repo_root, settings, safe_project_id)
    projection_drift = _build_projection_drift(repo_root, settings, safe_project_id)
    lightrag_sync_state = _build_lightrag_sync_state(settings, safe_project_id)
    warnings = _dedupe_warnings([*reader_parity["warnings"], *projection_drift["issues"], *lightrag_sync_state["warnings"]])
    mismatched_sections = sorted(
        {
            *[item["section_name"] for item in reader_parity["mismatched_sections"]],
            *projection_drift["mismatched_sections"],
        }
    )

    overall_status = "ready"
    if projection_drift["status"] != "ok":
        overall_status = "not_ready"
    elif reader_parity["mismatch_count"] or lightrag_sync_state["stale_sections"] or lightrag_sync_state.get("degraded_sections"):
        overall_status = "warning"

    return {
        "project_id": safe_project_id,
        "shadow_mode": get_shadow_mode(),
        "overall_status": overall_status,
        "reader_parity": {
            "checked_sections": reader_parity["checked_sections"],
            "matched_sections": reader_parity["matched_sections"],
            "mismatched_sections": reader_parity["mismatched_sections"],
            "mismatch_count": reader_parity["mismatch_count"],
        },
        "projection_drift": projection_drift,
        "lightrag_sync_state": lightrag_sync_state,
        "mismatched_sections": mismatched_sections,
        "warnings": warnings,
    }


def build_project_readiness_payload(repo_root: Path, project_id: str) -> dict[str, Any]:
    diagnostics = build_shadow_diagnostics_payload(repo_root, project_id)
    return {
        "project_id": diagnostics["project_id"],
        "shadow_mode": diagnostics["shadow_mode"],
        "overall_status": diagnostics["overall_status"],
        "reader_parity_ok": diagnostics["reader_parity"]["mismatch_count"] == 0,
        "projection_drift_status": diagnostics["projection_drift"]["status"],
        "stale_lightrag_sections": diagnostics["lightrag_sync_state"]["stale_sections"],
        "degraded_lightrag_sections": diagnostics["lightrag_sync_state"].get("degraded_sections", []),
        "mismatched_sections": diagnostics["mismatched_sections"],
        "warnings": diagnostics["warnings"],
    }


def _build_reader_parity(repo_root: Path, settings: DBSettings, project_id: str) -> dict[str, Any]:
    data = _load_projection_data(settings, project_id)
    legacy = _load_legacy_snapshot(repo_root, project_id)
    checked_sections: list[str] = []
    matched_sections: list[str] = []
    mismatched_sections: list[dict[str, Any]] = []
    warnings: list[str] = []

    db_snapshot = {
        "00_project": {
            "title": str(data.project.get("title") or data.project.get("project_id") or ""),
            "status": str(data.project.get("status") or ""),
            "current_focus": str(data.execution_state.get("current_focus") or ""),
            "active_task": str(data.execution_state.get("active_task_id") or ""),
            "next_step": str(data.execution_state.get("next_step_text") or ""),
            "constraints": sorted(
                [
                    str(row.get("body") or row.get("title") or row.get("constraint_id") or "")
                    for row in data.constraints
                    if row.get("body") or row.get("title") or row.get("constraint_id")
                ]
            ),
        },
        "03_decisions": sorted(
            [{"id": str(row.get("decision_id") or ""), "status": str(row.get("status") or "")} for row in data.decisions],
            key=lambda item: item["id"],
        ),
        "04_hypotheses": sorted(
            [{"id": str(row.get("hypothesis_id") or ""), "status": str(row.get("status") or "")} for row in data.hypotheses],
            key=lambda item: item["id"],
        ),
        "05_backlog": sorted(
            [
                {
                    "id": str(row.get("backlog_item_id") or ""),
                    "status": str(row.get("status") or ""),
                    "priority": str(row.get("priority") or ""),
                }
                for row in data.backlog_items
            ],
            key=lambda item: item["id"],
        ),
        "06_components": sorted(
            [
                {
                    "id": str(row.get("component_id") or ""),
                    "name": str(row.get("name") or ""),
                    "status": str(row.get("status") or ""),
                }
                for row in data.components
            ],
            key=lambda item: item["id"],
        ),
        "07_links": sorted(
            [
                {
                    "id": str(row.get("link_id") or ""),
                    "type": str(row.get("link_type") or ""),
                    "source": str(row.get("source_ref") or ""),
                    "target": str(row.get("target_ref") or ""),
                }
                for row in data.links
            ],
            key=lambda item: item["id"],
        ),
    }

    for section_name in _CANONICAL_SECTIONS:
        if section_name not in legacy:
            warnings.append(f"{section_name}: legacy section is missing from knowledge_base")
            continue
        checked_sections.append(section_name)
        db_section = db_snapshot[section_name]
        legacy_section = legacy[section_name]
        if section_name in {"03_decisions", "05_backlog", "06_components"}:
            db_section, _ = _normalize_record_section(section_name, db_section)
            legacy_section, filtered_noise = _normalize_record_section(section_name, legacy_section)
            if filtered_noise:
                warnings.append(f"{section_name}: legacy_parity_noise_filtered")
        if db_section == legacy_section:
            matched_sections.append(section_name)
            continue
        mismatched_sections.append(
            {
                "section_name": section_name,
                "db_summary": db_section,
                "legacy_summary": legacy_section,
                "issue": f"{section_name}: DB snapshot does not match legacy section summary",
            }
        )

    return {
        "checked_sections": checked_sections,
        "matched_sections": matched_sections,
        "mismatched_sections": mismatched_sections,
        "mismatch_count": len(mismatched_sections),
        "warnings": _dedupe_warnings(warnings),
    }


def _build_projection_drift(repo_root: Path, settings: DBSettings, project_id: str) -> dict[str, Any]:
    result = detect_projection_drift(repo_root, settings, project_id)
    mismatched_sections = sorted({item.section_name for item in result.section_states if item.status not in {"in_sync", "ok"}})
    return {
        "status": result.status,
        "issues": list(result.issues),
        "mismatched_sections": mismatched_sections,
    }


def _build_lightrag_sync_state(settings: DBSettings, project_id: str) -> dict[str, Any]:
    backend = os.environ.get("GRAPH_RUNTIME_BACKEND", "postgres").strip().lower() or "postgres"
    if backend == "postgres":
        return {
            "status": "not_applicable",
            "stale_sections": [],
            "degraded_sections": [],
            "synced_sections": [],
            "warnings": [],
        }

    rows = list_project_section_states(settings, project_id)
    stale_sections: list[str] = []
    degraded_sections: list[str] = []
    synced_sections: list[str] = []
    warnings: list[str] = []
    for row in rows:
        section_name = str(row.get("section_name") or "")
        if section_name not in _LIGHTRAG_TRACKED_SECTIONS:
            continue
        status = str(row.get("status") or "")
        row_warnings = [str(item) for item in (row.get("warnings_json") or [])]
        if status == "sync_degraded":
            degraded_sections.append(section_name)
            warnings.extend(row_warnings or [f"{section_name}: LightRAG graph sync is degraded"])
            continue
        last_updated_at = row.get("last_updated_at")
        last_lightrag_sync_at = row.get("last_lightrag_sync_at")
        if last_lightrag_sync_at is None or (last_updated_at is not None and last_lightrag_sync_at < last_updated_at):
            stale_sections.append(section_name)
            warnings.append(f"{section_name}: LightRAG sync is stale or missing")
        else:
            synced_sections.append(section_name)
    status = "ok"
    if degraded_sections:
        status = "degraded"
    elif stale_sections:
        status = "stale"
    return {
        "status": status,
        "stale_sections": stale_sections,
        "degraded_sections": degraded_sections,
        "synced_sections": synced_sections,
        "warnings": _dedupe_warnings(warnings),
    }


def _load_legacy_snapshot(repo_root: Path, project_id: str) -> dict[str, Any]:
    safe_project_id = validate_project_id(project_id)
    project_dir = repo_root / "knowledge_base" / safe_project_id
    if not project_dir.is_dir():
        raise ProjectIngestError(f"canonical project directory does not exist: {project_dir}")

    snapshot: dict[str, Any] = {}
    section_paths = {
        "00_project": _collect_section_paths(project_dir, "00_project"),
        "03_decisions": _collect_section_paths(project_dir, "03_decisions"),
        "04_hypotheses": _collect_section_paths(project_dir, "04_hypotheses"),
        "05_backlog": _collect_section_paths(project_dir, "05_backlog"),
        "06_components": _collect_section_paths(project_dir, "06_components"),
        "07_links": _collect_section_paths(project_dir, "07_links"),
    }

    if section_paths["00_project"]:
        snapshot["00_project"] = _parse_project_section(section_paths["00_project"][0].read_text(encoding="utf-8"))
    if section_paths["03_decisions"]:
        snapshot["03_decisions"] = _parse_record_sections(section_paths["03_decisions"], include_priority=False, include_name=False)
    if section_paths["04_hypotheses"]:
        snapshot["04_hypotheses"] = _parse_record_sections(section_paths["04_hypotheses"], include_priority=False, include_name=False)
    if section_paths["05_backlog"]:
        snapshot["05_backlog"] = _parse_record_sections(section_paths["05_backlog"], include_priority=True, include_name=False)
    if section_paths["06_components"]:
        snapshot["06_components"] = _parse_record_sections(section_paths["06_components"], include_priority=False, include_name=True)
    if section_paths["07_links"]:
        snapshot["07_links"] = _parse_links_section(section_paths["07_links"])
    return snapshot


def _collect_section_paths(project_dir: Path, stem: str) -> list[Path]:
    direct = project_dir / f"{stem}.md"
    nested = project_dir / stem
    results: list[Path] = []
    if direct.is_file():
        results.append(direct)
    if nested.is_dir():
        results.extend(sorted(path for path in nested.rglob("*.md") if path.is_file()))
    return results


def _parse_project_section(text: str) -> dict[str, Any]:
    sections = _parse_markdown_sections(text)
    constraints = []
    for line in sections.get("constraints", []):
        stripped = line.strip()
        if stripped.startswith(("* ", "- ")):
            constraints.append(stripped[2:].strip())
    return {
        "title": _first_scalar_line(sections, ("title",)),
        "status": _first_scalar_line(sections, ("status",)),
        "current_focus": _first_scalar_line(sections, ("current_focus",)),
        "active_task": _first_scalar_line(sections, ("active_task",)),
        "next_step": _first_scalar_line(sections, ("next_step",)),
        "constraints": sorted(constraints),
    }


def _parse_record_sections(paths: list[Path], *, include_priority: bool, include_name: bool) -> list[dict[str, Any]]:
    records: list[dict[str, str]] = []
    for path in paths:
        current: dict[str, str] | None = None
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            logical_id = _extract_record_logical_id(line)
            if logical_id:
                if current:
                    records.append(_finalize_record(current, include_priority=include_priority, include_name=include_name))
                current = {"id": logical_id, "status": "", "priority": "", "name": ""}
                continue
            if not current:
                continue
            label_match = _LABEL_LINE_RE.match(_strip_bullet_prefix(line))
            if not label_match:
                continue
            label = _normalize_label_key(label_match.group("label"))
            if not label or label in _NARRATIVE_KEYS:
                continue
            value = label_match.group("value").strip()
            if label in {"status", "priority", "name"}:
                current[label] = value
            elif label == "title" and include_name:
                current["name"] = value
        if current:
            records.append(_finalize_record(current, include_priority=include_priority, include_name=include_name))
    return sorted(records, key=lambda item: item["id"])


def _parse_links_section(paths: list[Path]) -> list[dict[str, Any]]:
    records: list[dict[str, str]] = []
    fallback_index = 0
    for path in paths:
        current: dict[str, str] | None = None
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or (line.startswith("#") and not _extract_record_logical_id(line)):
                continue
            logical_id = _extract_record_logical_id(line)
            if logical_id:
                if current:
                    records.append(_finalize_link_record(current))
                current = {"id": logical_id, "type": "", "source": "", "target": ""}
                continue
            label_match = _LABEL_LINE_RE.match(_strip_bullet_prefix(line))
            if current and label_match:
                label = _normalize_label_key(label_match.group("label"))
                if label in {"type", "source", "target"}:
                    current[label] = label_match.group("value").strip()
                continue
            if line.startswith("* "):
                fallback_index += 1
                records.append({"id": f"line-{fallback_index}", "type": "", "source": line[2:].strip(), "target": ""})
        if current:
            records.append(_finalize_link_record(current))
    return sorted(records, key=lambda item: item["id"])


def _parse_markdown_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current_key = ""
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if line.startswith("## "):
            current_key = _normalize_heading_key(line[3:].strip())
            sections.setdefault(current_key, [])
            continue
        if current_key:
            sections[current_key].append(line)
    return sections


def _normalize_heading_key(value: str) -> str:
    return _HEADING_KEY_ALIASES.get(value.strip().lower(), value.strip().lower())


def _normalize_label_key(value: str) -> str:
    return _LABEL_KEY_ALIASES.get(value.strip().lower(), value.strip().lower())


def _normalize_record_heading(value: str) -> str:
    normalized = value.strip()
    if normalized.startswith("[") and "]" in normalized:
        return normalized[1:].split("]", 1)[0].strip()
    if ":" in normalized:
        prefix = normalized.split(":", 1)[0].strip()
        if _LOGICAL_ID_RE.match(prefix):
            return prefix
    return normalized


def _extract_record_logical_id(line: str) -> str:
    match = _RECORD_HEADING_RE.match(line.strip())
    if not match:
        return ""
    heading = match.group("title").strip()
    normalized = _normalize_record_heading(heading)
    if not _LOGICAL_ID_RE.match(normalized):
        return ""
    if not any(symbol in normalized for symbol in ("-", "_", ".")) and not any(ch.isdigit() for ch in normalized):
        return ""
    return normalized


def _finalize_record(record: dict[str, str], *, include_priority: bool, include_name: bool) -> dict[str, str]:
    result = {
        "id": record.get("id", "").strip(),
        "status": record.get("status", "").strip(),
    }
    if include_priority:
        result["priority"] = record.get("priority", "").strip()
    if include_name:
        result["name"] = record.get("name", "").strip()
    return result


def _finalize_link_record(record: dict[str, str]) -> dict[str, str]:
    return {
        "id": record.get("id", "").strip(),
        "type": record.get("type", "").strip(),
        "source": record.get("source", "").strip(),
        "target": record.get("target", "").strip(),
    }


def _first_scalar_line(sections: dict[str, list[str]], keys: tuple[str, ...]) -> str:
    for key in keys:
        for line in sections.get(key, []):
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                return stripped
    return ""


def _dedupe_warnings(warnings: list[str]) -> list[str]:
    return sorted(dict.fromkeys(item for item in warnings if item))


def _strip_bullet_prefix(text: str) -> str:
    normalized = text.strip()
    if normalized.startswith(("- ", "* ")):
        return normalized[2:].strip()
    return normalized


def _normalize_record_section(section_name: str, records: Any) -> tuple[list[dict[str, str]], bool]:
    if not isinstance(records, list):
        return [], False
    normalized_map: dict[str, dict[str, str]] = {}
    filtered_noise = False
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            continue
        record_id = str(item.get("id", "")).strip()
        if not record_id:
            continue
        normalized = {"id": record_id}
        if section_name == "03_decisions":
            normalized["status"] = str(item.get("status", "")).strip()
        elif section_name == "05_backlog":
            normalized["status"] = str(item.get("status", "")).strip()
            normalized["priority"] = str(item.get("priority", "")).strip()
        elif section_name == "06_components":
            normalized["status"] = str(item.get("status", "")).strip()
            normalized["name"] = str(item.get("name", "")).strip()
        payload_keys = [key for key in normalized if key != "id"]
        has_payload = any(bool(normalized.get(key, "").strip()) for key in payload_keys)
        if section_name == "05_backlog" and record_id in {"Active", "Pending"} and not has_payload:
            filtered_noise = True
            continue
        existing = normalized_map.get(record_id)
        if existing is None:
            normalized_map[record_id] = {**normalized, "_order": str(index)}
            continue
        existing_has_payload = any(bool(existing.get(key, "").strip()) for key in payload_keys)
        if not has_payload:
            filtered_noise = True
            continue
        if not existing_has_payload:
            normalized_map[record_id] = {**normalized, "_order": str(index)}
            filtered_noise = True
            continue
        if section_name == "05_backlog" and record_id.upper().startswith("TASK-"):
            normalized_map[record_id] = {**normalized, "_order": str(index)}
            filtered_noise = True
            continue
        if _record_payload_score(normalized) > _record_payload_score(existing):
            normalized_map[record_id] = {**normalized, "_order": str(index)}
            filtered_noise = True
            continue
        filtered_noise = True

    values = []
    for item in normalized_map.values():
        clean = {k: v for k, v in item.items() if k != "_order"}
        values.append(clean)
    values.sort(key=lambda item: item.get("id", ""))
    return values, filtered_noise


def _record_payload_score(record: dict[str, str]) -> int:
    return sum(1 for key, value in record.items() if key != "id" and bool(str(value).strip()))
