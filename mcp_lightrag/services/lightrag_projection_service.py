from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..db.repositories import DBRepository, DBSettings
from ..project import ProjectIngestError, validate_project_id
from .projection_render_service import (
    CANONICAL_PROJECTION_FILES,
    _load_projection_data,
    _render_backlog_file,
    _render_components_file,
    _render_decisions_file,
    _render_hypotheses_file,
    _render_links_file,
    _render_project_file,
)


PROJECTION_NAMESPACE = "__projection__"
_FILE_TO_SECTION = {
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
_SECTION_TO_FILE = {value: key for key, value in _FILE_TO_SECTION.items()}
_RETRIEVAL_SECTIONS = ("00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links")
_GRAPH_SECTIONS = {"graph_entities", "graph_relations"}
_HIGH_PRIORITY = {"critical", "p0", "p1", "high"}
_ACTIVE_BACKLOG = {"active", "current", "in_progress"}


@dataclass(frozen=True)
class DBRetrievalProjectionDocument:
    file_source: str
    text: str
    origin_file_sources: list[str]
    kind: str
    section_name: str


@dataclass(frozen=True)
class DBGraphEntityProjection:
    entity_name: str
    display_name: str
    entity_type: str
    description: str
    file_source: str
    section_name: str


@dataclass(frozen=True)
class DBGraphRelationProjection:
    source_entity: str
    target_entity: str
    relation_type: str
    description: str
    file_source: str
    section_name: str


@dataclass(frozen=True)
class DBGraphProjectionBuildResult:
    entities: list[DBGraphEntityProjection]
    relations: list[DBGraphRelationProjection]
    validation_errors: list[str]


def projection_doc_file_source_prefix(project_id: str) -> str:
    return f"{project_id}/{PROJECTION_NAMESPACE}/"


def canonicalize_projection_file_source(file_source: str) -> tuple[str, list[str]]:
    normalized = file_source.strip().replace("\\", "/")
    marker = f"/{PROJECTION_NAMESPACE}/"
    if marker not in normalized:
        return normalized, [normalized] if normalized else []
    canonical = normalized.replace(marker, "/", 1)
    return canonical, [canonical]


def has_db_projection_inputs(settings: DBSettings, project_id: str) -> bool:
    repository = DBRepository(settings)
    row = repository.fetch_one(
        f'SELECT project_id FROM "{settings.schema}"."projects" WHERE project_id = %s',
        (validate_project_id(project_id),),
    )
    return row is not None


def get_default_section_names(settings: DBSettings, project_id: str) -> list[str]:
    safe_project_id = validate_project_id(project_id)
    repository = DBRepository(settings)
    rows = repository.fetch_all(
        f'SELECT section_name FROM "{settings.schema}"."project_sections_state" WHERE project_id = %s ORDER BY section_name',
        (safe_project_id,),
    )
    if rows:
        return [str(row["section_name"]) for row in rows]
    return [_FILE_TO_SECTION[file_name] for file_name in CANONICAL_PROJECTION_FILES]


def get_stale_section_names(settings: DBSettings, project_id: str) -> list[str]:
    safe_project_id = validate_project_id(project_id)
    repository = DBRepository(settings)
    rows = repository.fetch_all(
        f"""
        SELECT section_name
        FROM "{settings.schema}"."project_sections_state"
        WHERE project_id = %s
          AND (last_lightrag_sync_at IS NULL OR last_updated_at >= last_lightrag_sync_at)
        ORDER BY section_name
        """,
        (safe_project_id,),
    )
    if rows:
        return [str(row["section_name"]) for row in rows]
    return get_default_section_names(settings, safe_project_id)


def section_names_for_written_files(project_id: str, written_files: list[Path]) -> list[str]:
    safe_project_id = validate_project_id(project_id)
    sections: list[str] = []
    for path in written_files:
        name = Path(path).name
        if name not in _FILE_TO_SECTION:
            continue
        sections.append(_FILE_TO_SECTION[name])
    if sections:
        return sorted(set(sections))
    return get_default_section_names(DBSettings.from_env(), safe_project_id)


def build_db_retrieval_projection(
    settings: DBSettings,
    project_id: str,
    *,
    section_names: list[str] | None = None,
) -> list[DBRetrievalProjectionDocument]:
    safe_project_id = validate_project_id(project_id)
    data = _load_projection_data(settings, safe_project_id)
    selected = set(section_names or _RETRIEVAL_SECTIONS)
    docs: list[DBRetrievalProjectionDocument] = []

    if "00_project" in selected:
        docs.append(_build_doc(safe_project_id, "00_project", "project_context", _render_project_file(data)))
    if "03_decisions" in selected:
        decisions = [row for row in data.decisions if str(row.get("status") or "").lower() in {"accepted", "proposed", "active", "current", "in_progress"}]
        if decisions:
            docs.append(_build_doc(safe_project_id, "03_decisions", "decision", _render_decisions_file(decisions)))
    if "04_hypotheses" in selected:
        hypotheses = [row for row in data.hypotheses if str(row.get("status") or "").lower() != "rejected"]
        if hypotheses:
            docs.append(_build_doc(safe_project_id, "04_hypotheses", "hypothesis", _render_hypotheses_file(hypotheses)))
    if "05_backlog" in selected:
        backlog = [
            row
            for row in data.backlog_items
            if str(row.get("status") or "").lower() in _ACTIVE_BACKLOG
            or (
                str(row.get("status") or "").lower() == "proposed"
                and str(row.get("priority") or "").lower() in _HIGH_PRIORITY
            )
        ]
        if backlog:
            docs.append(_build_doc(safe_project_id, "05_backlog", "task", _render_backlog_file(backlog)))
    if "06_components" in selected and data.components:
        docs.append(_build_doc(safe_project_id, "06_components", "component", _render_components_file(data.components)))
    if "07_links" in selected and data.links:
        docs.append(_build_doc(safe_project_id, "07_links", "link", _render_links_file(data.links)))

    return docs


def build_db_graph_projection(
    settings: DBSettings,
    project_id: str,
    *,
    section_names: list[str] | None = None,
) -> DBGraphProjectionBuildResult:
    safe_project_id = validate_project_id(project_id)
    selected = set(section_names or _GRAPH_SECTIONS)
    data = _load_projection_data(settings, safe_project_id)
    if not selected.intersection(_GRAPH_SECTIONS):
        return DBGraphProjectionBuildResult(entities=[], relations=[], validation_errors=[])

    root = DBGraphEntityProjection(
        entity_name=_namespaced_entity_name(safe_project_id, "__root__"),
        display_name="__root__",
        entity_type="PROJECT",
        description=f"Project graph root for {safe_project_id}.",
        file_source=f"{safe_project_id}/graph_entities.md",
        section_name="graph_entities",
    )
    entities: list[DBGraphEntityProjection] = [root]
    relations: list[DBGraphRelationProjection] = []
    validation_errors: list[str] = []
    by_entity_id: dict[str, DBGraphEntityProjection] = {}
    seen_display_names: set[str] = set()

    for row in data.graph_entities:
        entity_id = str(row.get("entity_id") or "").strip()
        display_name = str(row.get("display_name") or entity_id).strip()
        if not entity_id or not display_name:
            validation_errors.append("graph_entities: entity_id/display_name must not be empty")
            continue
        if display_name in seen_display_names:
            validation_errors.append(f"graph_entities: duplicate display_name '{display_name}'")
            continue
        seen_display_names.add(display_name)
        entity = DBGraphEntityProjection(
            entity_name=_namespaced_entity_name(safe_project_id, display_name),
            display_name=display_name,
            entity_type=str(row.get("entity_type") or "UNKNOWN"),
            description=str(row.get("description") or f"{row.get('entity_type')}: {display_name}"),
            file_source=f"{safe_project_id}/graph_entities.md",
            section_name="graph_entities",
        )
        by_entity_id[entity_id] = entity
        entities.append(entity)
        relations.append(
            DBGraphRelationProjection(
                source_entity=root.entity_name,
                target_entity=entity.entity_name,
                relation_type="contains",
                description=f"{safe_project_id} contains {display_name}",
                file_source=f"{safe_project_id}/graph_entities.md",
                section_name="graph_entities",
            )
        )

    seen_relations: set[tuple[str, str, str]] = set()
    for row in data.graph_relations:
        source_id = str(row.get("source_entity_id") or "").strip()
        target_id = str(row.get("target_entity_id") or "").strip()
        relation_type = str(row.get("relation_type") or "").strip()
        source = by_entity_id.get(source_id)
        target = by_entity_id.get(target_id)
        if source is None:
            validation_errors.append(f"graph_relations: source '{source_id}' is not declared in graph_entities")
            continue
        if target is None:
            validation_errors.append(f"graph_relations: target '{target_id}' is not declared in graph_entities")
            continue
        key = (source.entity_name, relation_type.lower(), target.entity_name)
        if key in seen_relations:
            validation_errors.append(f"graph_relations: duplicate relation '{source_id} -> {relation_type} -> {target_id}'")
            continue
        seen_relations.add(key)
        relations.append(
            DBGraphRelationProjection(
                source_entity=source.entity_name,
                target_entity=target.entity_name,
                relation_type=relation_type or "related_to",
                description=str(row.get("description") or f"{source.display_name} {relation_type} {target.display_name}"),
                file_source=f"{safe_project_id}/graph_relations.md",
                section_name="graph_relations",
            )
        )

    return DBGraphProjectionBuildResult(entities=entities, relations=relations, validation_errors=validation_errors)


def update_lightrag_sync_state(
    settings: DBSettings,
    project_id: str,
    *,
    section_names: list[str],
    warnings: list[str] | None = None,
    failed: bool = False,
    degraded: bool = False,
) -> None:
    safe_project_id = validate_project_id(project_id)
    if not section_names:
        return
    repository = DBRepository(settings)
    status = "sync_validation_failed" if failed else ("sync_degraded" if degraded else None)
    normalized_warnings = warnings or []
    with repository.transaction() as conn:
        with conn.cursor() as cur:
            for section_name in sorted(set(section_names)):
                if status is None:
                    cur.execute(
                        f"""
                        UPDATE "{settings.schema}"."project_sections_state"
                        SET last_lightrag_sync_at = NOW(),
                            warnings_json = %s
                        WHERE project_id = %s AND section_name = %s
                        """,
                        (Jsonb(normalized_warnings), safe_project_id, section_name),
                    )
                else:
                    cur.execute(
                        f"""
                        UPDATE "{settings.schema}"."project_sections_state"
                        SET status = %s,
                            warnings_json = %s
                        WHERE project_id = %s AND section_name = %s
                        """,
                        (status, Jsonb(normalized_warnings), safe_project_id, section_name),
                    )


def section_names_to_projection_file_sources(project_id: str, section_names: list[str]) -> list[str]:
    safe_project_id = validate_project_id(project_id)
    return [
        f"{safe_project_id}/{PROJECTION_NAMESPACE}/{_SECTION_TO_FILE[section_name]}"
        for section_name in section_names
        if section_name in _SECTION_TO_FILE and section_name in _RETRIEVAL_SECTIONS
    ]


def graph_section_names(section_names: list[str]) -> set[str]:
    return {section_name for section_name in section_names if section_name in _GRAPH_SECTIONS}


def _build_doc(project_id: str, section_name: str, kind: str, body: str) -> DBRetrievalProjectionDocument:
    canonical_file = _SECTION_TO_FILE[section_name]
    projection_file_source = f"{project_id}/{PROJECTION_NAMESPACE}/{canonical_file}"
    origin = f"{project_id}/{canonical_file}"
    text = (
        f"<!-- project_id: {project_id} -->\n"
        f"<!-- file_source: {projection_file_source} -->\n"
        f"<!-- projection_kind: {kind} -->\n"
        f"<!-- origin_file_sources: {origin} -->\n\n"
        f"# Retrieval Projection\n\n"
        f"- Projection kind: `{kind}`\n"
        f"- Origin: `{origin}`\n\n"
        f"{body}"
    )
    return DBRetrievalProjectionDocument(
        file_source=projection_file_source,
        text=text,
        origin_file_sources=[origin],
        kind=kind,
        section_name=section_name,
    )


def _namespaced_entity_name(project_id: str, display_name: str) -> str:
    return f"{project_id}::{display_name}"
