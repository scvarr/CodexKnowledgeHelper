from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..db.models import ProjectionValidationResult, SectionStateRecord
from ..db.repositories import DBRepository, DBSettings
from ..project import ProjectIngestError, validate_project_id


CANONICAL_PROJECTION_FILES: tuple[str, ...] = (
    "00_project.md",
    "03_decisions.md",
    "04_hypotheses.md",
    "05_backlog.md",
    "06_components.md",
    "07_links.md",
    "08_source_map.md",
    "graph_entities.md",
    "graph_relations.md",
)
_BOOTSTRAP_PROJECTION_SECTION = "09_bootstrap_projection"
_BOOTSTRAP_PROJECTION_FILES = (
    "manifest.md",
    "current_state.md",
    "active_constraints.md",
    "next_steps.md",
    "active_task.md",
    "active_adr.md",
)

_PROJECT_FILE_TO_SECTION = {
    "00_project.md": "00_project",
    "03_decisions.md": "03_decisions",
    "04_hypotheses.md": "04_hypotheses",
    "05_backlog.md": "05_backlog",
    "06_components.md": "06_components",
    "07_links.md": "07_links",
    "08_source_map.md": "08_source_map",
    "graph_entities.md": "graph_entities",
    "graph_relations.md": "graph_relations",
}
_STATUS_RANK = {"accepted": 0, "active": 1, "current": 2, "in_progress": 3, "proposed": 4, "completed": 5}
_BACKLOG_STATUS_RANK = {"active": 0, "current": 1, "in_progress": 2, "proposed": 3, "completed": 4}
_PRIORITY_RANK = {"critical": 0, "p0": 1, "high": 2, "p1": 3, "medium": 4, "p2": 5, "low": 6, "p3": 7}


@dataclass(frozen=True)
class ProjectionRenderResult:
    project_id: str
    output_dir: str
    rendered_files: list[str]
    content_hashes: dict[str, str]
    changed_files: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "output_dir": self.output_dir,
            "rendered_files": self.rendered_files,
            "content_hashes": self.content_hashes,
            "changed_files": self.changed_files,
        }


@dataclass(frozen=True)
class CanonicalProjectionData:
    project: dict[str, Any]
    execution_state: dict[str, Any]
    constraints: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    backlog_items: list[dict[str, Any]]
    components: list[dict[str, Any]]
    links: list[dict[str, Any]]
    graph_entities: list[dict[str, Any]]
    graph_relations: list[dict[str, Any]]
    source_map: dict[str, Any]
    bootstrap_projection_files: dict[str, str]


@dataclass(frozen=True)
class SourceMapEntry:
    section_name: str
    source_refs: list[str] = field(default_factory=list)
    unresolved_artifact_refs: list[str] = field(default_factory=list)


def render_project_projection(repo_root: Path, settings: DBSettings, project_id: str) -> ProjectionRenderResult:
    safe_project_id = validate_project_id(project_id)
    preview = render_project_projection_preview(settings, safe_project_id)
    repository = DBRepository(settings)
    output_dir = repo_root / "knowledge_base" / safe_project_id
    output_dir.mkdir(parents=True, exist_ok=True)

    rendered_files: list[str] = []
    changed_files: list[str] = []
    content_hashes: dict[str, str] = {}
    rendered_at = datetime.now(timezone.utc)

    with repository.transaction() as conn:
        with conn.cursor() as cur:
            for file_name, content in preview.items():
                path = output_dir / file_name
                previous = path.read_text(encoding="utf-8") if path.exists() else None
                if previous != content:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                    changed_files.append(file_name)
                rendered_files.append(file_name)
                content_hash = _hash_text(content)
                content_hashes[file_name] = content_hash
                section_name = _PROJECT_FILE_TO_SECTION.get(file_name) or (
                    _BOOTSTRAP_PROJECTION_SECTION if file_name.startswith(f"{_BOOTSTRAP_PROJECTION_SECTION}/") else file_name
                )

                cur.execute(
                    f"""
                    INSERT INTO "{settings.schema}"."project_sections_state"(
                        project_id, section_name, content_hash, status, warnings_json, last_updated_at, last_projection_at
                    )
                    VALUES (%s, %s, %s, %s, %s, NOW(), %s)
                    ON CONFLICT (project_id, section_name) DO UPDATE SET
                        content_hash = EXCLUDED.content_hash,
                        status = EXCLUDED.status,
                        warnings_json = EXCLUDED.warnings_json,
                        last_projection_at = EXCLUDED.last_projection_at
                    """,
                    (safe_project_id, section_name, content_hash, "projected", Jsonb([]), rendered_at),
                )
                cur.execute(
                    f"""
                    INSERT INTO "{settings.schema}"."projection_snapshots"(
                        project_id, section_name, content_hash, file_path, metadata_json, rendered_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        safe_project_id,
                        section_name,
                        content_hash,
                        f"knowledge_base/{safe_project_id}/{file_name}",
                        Jsonb({"generated": True}),
                        rendered_at,
                    ),
                )

    return ProjectionRenderResult(
        project_id=safe_project_id,
        output_dir=str(output_dir),
        rendered_files=rendered_files,
        content_hashes=content_hashes,
        changed_files=changed_files,
    )


def render_project_projection_preview(settings: DBSettings, project_id: str) -> dict[str, str]:
    safe_project_id = validate_project_id(project_id)
    data = _load_projection_data(settings, safe_project_id)
    preview = {
        "00_project.md": _render_project_file(data),
        "03_decisions.md": _render_decisions_file(data.decisions),
        "04_hypotheses.md": _render_hypotheses_file(data.hypotheses),
        "05_backlog.md": _render_backlog_file(data.backlog_items),
        "06_components.md": _render_components_file(data.components),
        "07_links.md": _render_links_file(data.links),
        "08_source_map.md": _render_source_map_file(data.source_map),
        "graph_entities.md": _render_graph_entities_file(data.graph_entities),
        "graph_relations.md": _render_graph_relations_file(data.graph_relations),
    }
    preview.update(data.bootstrap_projection_files)
    return preview


def detect_projection_drift(repo_root: Path, settings: DBSettings, project_id: str) -> ProjectionValidationResult:
    safe_project_id = validate_project_id(project_id)
    preview = render_project_projection_preview(settings, safe_project_id)
    output_dir = repo_root / "knowledge_base" / safe_project_id
    issues: list[str] = []
    section_states: list[SectionStateRecord] = []
    expected_files = tuple(sorted(preview.keys()))

    for file_name in expected_files:
        expected = preview[file_name]
        expected_hash = _hash_text(expected)
        path = output_dir / file_name
        actual_text = path.read_text(encoding="utf-8") if path.exists() else ""
        actual_hash = _hash_text(actual_text) if path.exists() else ""
        if not path.exists():
            status = "missing_projection"
            issues.append(f"{file_name}: missing projection file")
        elif actual_text != expected:
            status = "drifted"
            issues.append(f"{file_name}: expected {expected_hash}, actual {actual_hash}")
        else:
            status = "in_sync"
        section_states.append(
            SectionStateRecord(
                project_id=safe_project_id,
                section_name=_PROJECT_FILE_TO_SECTION.get(file_name) or (
                    _BOOTSTRAP_PROJECTION_SECTION if file_name.startswith(f"{_BOOTSTRAP_PROJECTION_SECTION}/") else file_name
                ),
                content_hash=expected_hash,
                status=status,
                warnings=[],
                file_path=str(path),
                actual_hash=actual_hash,
            )
        )

    if output_dir.is_dir():
        expected_names = set(expected_files)
        for path in sorted(output_dir.rglob("*.md")):
            rel_name = path.relative_to(output_dir).as_posix()
            if rel_name in expected_names:
                continue
            issues.append(f"{rel_name}: extra_file")
            section_states.append(
                SectionStateRecord(
                    project_id=safe_project_id,
                    section_name=rel_name,
                    content_hash="",
                    status="extra_file",
                    warnings=[],
                    file_path=str(path),
                    actual_hash=_hash_text(path.read_text(encoding="utf-8")),
                )
            )

    status = "ok" if not issues else "drift_detected"
    return ProjectionValidationResult(project_id=safe_project_id, status=status, issues=issues, section_states=section_states)


def _load_projection_data(settings: DBSettings, project_id: str) -> CanonicalProjectionData:
    repository = DBRepository(settings)
    project = repository.fetch_one(
        f'SELECT project_id, slug, title, status, metadata_json FROM "{settings.schema}"."projects" WHERE project_id = %s',
        (project_id,),
    )
    if project is None:
        raise ProjectIngestError(f"project does not exist in DB: {project_id}")
    execution_state = repository.fetch_one(
        f'SELECT project_id, current_focus, active_task_id, next_step_text, warnings_json, snapshot_json FROM "{settings.schema}"."project_execution_state" WHERE project_id = %s',
        (project_id,),
    ) or {
        "project_id": project_id,
        "current_focus": "",
        "active_task_id": "",
        "next_step_text": "",
        "warnings_json": [],
        "snapshot_json": {},
    }
    constraints = repository.fetch_all(
        f'SELECT constraint_id, title, body, status, metadata_json FROM "{settings.schema}"."constraints" WHERE project_id = %s ORDER BY LOWER(status), constraint_id',
        (project_id,),
    )
    decisions = repository.fetch_all(
        f'SELECT decision_id, title, status, decision_text, rationale, consequences, metadata_json FROM "{settings.schema}"."decisions" WHERE project_id = %s',
        (project_id,),
    )
    hypotheses = repository.fetch_all(
        f'SELECT hypothesis_id, title, status, body, metadata_json FROM "{settings.schema}"."hypotheses" WHERE project_id = %s',
        (project_id,),
    )
    backlog_items = repository.fetch_all(
        f'SELECT backlog_item_id, title, status, priority, body, metadata_json FROM "{settings.schema}"."backlog_items" WHERE project_id = %s',
        (project_id,),
    )
    components = repository.fetch_all(
        f'SELECT component_id, name, status, description, metadata_json FROM "{settings.schema}"."components" WHERE project_id = %s',
        (project_id,),
    )
    links = repository.fetch_all(
        f'SELECT link_id, link_type, source_ref, target_ref, metadata_json FROM "{settings.schema}"."links" WHERE project_id = %s',
        (project_id,),
    )
    graph_entities = repository.fetch_all(
        f'SELECT entity_id, entity_type, display_name, description, metadata_json FROM "{settings.schema}"."graph_entities" WHERE project_id = %s',
        (project_id,),
    )
    graph_relations = repository.fetch_all(
        f'SELECT relation_id, source_entity_id, relation_type, target_entity_id, description, metadata_json FROM "{settings.schema}"."graph_relations" WHERE project_id = %s',
        (project_id,),
    )
    import_artifacts = repository.fetch_all(
        f'SELECT section_name, source_ref, artifact_kind, payload_json, raw_text FROM "{settings.schema}"."import_artifacts" WHERE project_id = %s ORDER BY section_name, artifact_id',
        (project_id,),
    )
    return CanonicalProjectionData(
        project=project,
        execution_state=execution_state,
        constraints=sorted(constraints, key=lambda row: (_status_sort_value(row["status"]), row["constraint_id"])),
        decisions=sorted(decisions, key=lambda row: (_decision_sort_key(row), row["decision_id"])),
        hypotheses=sorted(hypotheses, key=lambda row: (_status_sort_value(row["status"]), row["hypothesis_id"])),
        backlog_items=sorted(backlog_items, key=_backlog_sort_key),
        components=sorted(components, key=lambda row: (_status_sort_value(row["status"]), row["component_id"])),
        links=sorted(links, key=lambda row: (_lower(row["link_type"]), row["link_id"])),
        graph_entities=sorted(graph_entities, key=lambda row: (_lower(row["entity_type"]), _lower(row["display_name"]))),
        graph_relations=sorted(
            graph_relations,
            key=lambda row: (_lower(row["source_entity_id"]), _lower(row["relation_type"]), _lower(row["target_entity_id"])),
        ),
        source_map=_build_source_map(constraints, decisions, hypotheses, backlog_items, components, links, graph_entities, graph_relations, import_artifacts),
        bootstrap_projection_files=_build_bootstrap_projection_files(import_artifacts),
    )


def _render_project_file(data: CanonicalProjectionData) -> str:
    lines = [
        "# Проект",
        "",
        "## Название",
        "",
        data.project["title"] or data.project["project_id"],
        "",
        "## Статус",
        "",
        data.project["status"] or "active",
    ]
    current_focus = data.execution_state.get("current_focus") or ""
    if current_focus:
        lines.extend(["", "## Суть", "", current_focus])
    active_task = data.execution_state.get("active_task_id") or ""
    if active_task:
        lines.extend(["", "## Активная задача", "", active_task])
    next_step = data.execution_state.get("next_step_text") or ""
    if next_step:
        lines.extend(["", "## Следующий шаг", "", next_step])
    if data.constraints:
        lines.extend(["", "## Ограничения", ""])
        for row in data.constraints:
            text = row["body"] or row["title"] or row["constraint_id"]
            lines.append(f"* {text}")
    return _finalize_text(lines)


def _render_decisions_file(decisions: list[dict[str, Any]]) -> str:
    lines = ["# Решения"]
    for row in decisions:
        lines.extend(
            [
                "",
                f"## {row['decision_id']}",
                "",
                f"Статус: {row['status'] or 'accepted'}",
            ]
        )
        if row["title"]:
            lines.extend(["", f"Название: {row['title']}"])
        if row["decision_text"]:
            lines.extend(["", "Решение:", row["decision_text"]])
        if row["rationale"]:
            lines.extend(["", "Обоснование:", row["rationale"]])
        if row["consequences"]:
            lines.extend(["", "Последствия:", row["consequences"]])
    return _finalize_text(lines)


def _render_hypotheses_file(hypotheses: list[dict[str, Any]]) -> str:
    lines = ["# Гипотезы"]
    for row in hypotheses:
        lines.extend(["", f"## {row['hypothesis_id']}", "", f"Статус: {row['status'] or 'proposed'}"])
        if row["title"]:
            lines.extend(["", f"Название: {row['title']}"])
        if row["body"]:
            lines.extend(["", "Описание:", row["body"]])
    return _finalize_text(lines)


def _render_backlog_file(backlog_items: list[dict[str, Any]]) -> str:
    lines = ["# Backlog"]
    for row in backlog_items:
        lines.extend(["", f"## {row['backlog_item_id']}"])
        if row["title"]:
            lines.extend(["", f"Название: {row['title']}"])
        lines.extend(["", f"Статус: {row['status'] or 'proposed'}"])
        if row["priority"]:
            lines.extend(["", f"Приоритет: {row['priority']}"])
        if row["body"]:
            lines.extend(["", "Описание:", row["body"]])
    return _finalize_text(lines)


def _render_components_file(components: list[dict[str, Any]]) -> str:
    lines = ["# Компоненты"]
    for row in components:
        lines.extend(["", f"## {row['component_id']}"])
        if row["name"]:
            lines.extend(["", f"Название: {row['name']}"])
        lines.extend(["", f"Статус: {row['status'] or 'active'}"])
        if row["description"]:
            lines.extend(["", "Назначение:", row["description"]])
    return _finalize_text(lines)


def _render_links_file(links: list[dict[str, Any]]) -> str:
    lines = ["# Связи"]
    for row in links:
        lines.extend(
            [
                "",
                f"## {row['link_id']}",
                "",
                f"Тип: {row['link_type'] or 'related'}",
                "",
                f"Источник: {row['source_ref'] or ''}",
                "",
                f"Цель: {row['target_ref'] or ''}",
            ]
        )
    return _finalize_text(lines)


def _render_source_map_file(source_map: dict[str, Any]) -> str:
    lines = ["# Source Map", "", "## Generated Projection", ""]
    entries: list[SourceMapEntry] = source_map["entries"]
    if not entries:
        lines.extend(["- Источники не найдены.", "", "- Неразрешённые артефакты не найдены."])
        return _finalize_text(lines)

    for entry in entries:
        lines.extend(["### " + entry.section_name, ""])
        if entry.source_refs:
            lines.append("Источники:")
            lines.extend(f"* {source_ref}" for source_ref in entry.source_refs)
            lines.append("")
        if entry.unresolved_artifact_refs:
            lines.append("Неразрешённые артефакты:")
            lines.extend(f"* {source_ref}" for source_ref in entry.unresolved_artifact_refs)
            lines.append("")
        if not entry.source_refs and not entry.unresolved_artifact_refs:
            lines.append("* Нет данных.")
            lines.append("")
    return _finalize_text(lines)


def _render_graph_entities_file(graph_entities: list[dict[str, Any]]) -> str:
    lines = ["# Graph Entities"]
    for row in graph_entities:
        lines.extend(["", f"## {row['entity_id']}", "", f"Тип: {row['entity_type'] or ''}"])
        if row["display_name"]:
            lines.extend(["", f"Название: {row['display_name']}"])
        if row["description"]:
            lines.extend(["", "Описание:", row["description"]])
    return _finalize_text(lines)


def _render_graph_relations_file(graph_relations: list[dict[str, Any]]) -> str:
    lines = ["# Graph Relations"]
    for row in graph_relations:
        lines.extend(
            [
                "",
                f"## {row['relation_id']}",
                "",
                f"Источник: {row['source_entity_id'] or ''}",
                "",
                f"Связь: {row['relation_type'] or ''}",
                "",
                f"Цель: {row['target_entity_id'] or ''}",
            ]
        )
        if row["description"]:
            lines.extend(["", "Описание:", row["description"]])
    return _finalize_text(lines)


def _build_source_map(*table_rows: list[dict[str, Any]]) -> dict[str, Any]:
    section_refs: dict[str, set[str]] = {}
    section_artifacts: dict[str, set[str]] = {}
    section_names = [
        "00_project",
        "03_decisions",
        "04_hypotheses",
        "05_backlog",
        "06_components",
        "07_links",
        "08_source_map",
        "graph_entities",
        "graph_relations",
        _BOOTSTRAP_PROJECTION_SECTION,
    ]
    for section_name in section_names:
        section_refs.setdefault(section_name, set())
        section_artifacts.setdefault(section_name, set())

    for rows in table_rows[:-1]:
        for row in rows:
            metadata = row.get("metadata_json") or {}
            source_ref = metadata.get("source_ref")
            if not source_ref:
                continue
            section_name = _infer_section_name_from_source_ref(source_ref)
            section_refs.setdefault(section_name, set()).add(str(source_ref))

    for row in table_rows[-1]:
        section_name = row.get("section_name") or "08_source_map"
        source_ref = row.get("source_ref") or row.get("artifact_kind") or "unknown"
        section_artifacts.setdefault(section_name, set()).add(str(source_ref))

    entries = [
        SourceMapEntry(
            section_name=section_name,
            source_refs=sorted(section_refs.get(section_name, set())),
            unresolved_artifact_refs=sorted(section_artifacts.get(section_name, set())),
        )
        for section_name in section_names
    ]
    return {"entries": entries}


def _infer_section_name_from_source_ref(source_ref: str) -> str:
    normalized = source_ref.replace("\\", "/")
    for section_name in _PROJECT_FILE_TO_SECTION.values():
        if f"/{section_name}/" in normalized or normalized.endswith(f"/{section_name}.md"):
            return section_name
    return "08_source_map"


def _build_bootstrap_projection_files(import_artifacts: list[dict[str, Any]]) -> dict[str, str]:
    files: dict[str, str] = {}
    for row in import_artifacts:
        if row.get("section_name") != _BOOTSTRAP_PROJECTION_SECTION:
            continue
        payload = row.get("payload_json") or {}
        file_name = str(payload.get("bootstrap_file", "")).strip()
        if not file_name:
            source_ref = str(row.get("source_ref", "")).strip().replace("\\", "/")
            marker = f"/{_BOOTSTRAP_PROJECTION_SECTION}/"
            if marker in source_ref:
                file_name = source_ref.split(marker, 1)[1].strip()
        if file_name not in _BOOTSTRAP_PROJECTION_FILES:
            continue
        files[f"{_BOOTSTRAP_PROJECTION_SECTION}/{file_name}"] = str(row.get("raw_text", "") or "").rstrip() + "\n"
    return files


def _decision_sort_key(row: dict[str, Any]) -> int:
    status = _lower(row["status"])
    if status == "accepted":
        return 0
    if status == "proposed":
        return 1
    if status == "rejected":
        return 2
    return 3


def _backlog_sort_key(row: dict[str, Any]) -> tuple[int, int, str]:
    return (
        _BACKLOG_STATUS_RANK.get(_lower(row["status"]), 9),
        _PRIORITY_RANK.get(_lower(row["priority"]), 99),
        row["backlog_item_id"],
    )


def _status_sort_value(status: str) -> tuple[int, str]:
    lowered = _lower(status)
    return (_STATUS_RANK.get(lowered, 99), lowered)


def _lower(value: Any) -> str:
    return str(value or "").strip().lower()


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _finalize_text(lines: list[str]) -> str:
    return "\n".join(lines).strip() + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render DB-first markdown projection from project_memory.")
    parser.add_argument("--project-id", required=True, help="Project id to render.")
    parser.add_argument("--repo-root", default=".", help="Repository root containing knowledge_base/.")
    parser.add_argument("--drift-only", action="store_true", help="Only detect projection drift.")
    parser.add_argument("--preview", action="store_true", help="Only print rendered content preview.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = DBSettings.from_env()
    repo_root = Path(args.repo_root).resolve()
    if args.preview:
        result = render_project_projection_preview(settings, args.project_id)
    elif args.drift_only:
        drift = detect_projection_drift(repo_root, settings, args.project_id)
        result = {
            "project_id": drift.project_id,
            "status": drift.status,
            "issues": drift.issues,
            "section_states": [section.__dict__ for section in drift.section_states],
        }
    else:
        result = render_project_projection(repo_root, settings, args.project_id).as_dict()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
