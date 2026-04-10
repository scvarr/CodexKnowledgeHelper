from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Iterable

from .project import ProjectIngestError


PROJECTION_NAMESPACE = "__projection__"


@dataclass(frozen=True)
class ParsedGraphEntity:
    entity_name: str
    display_name: str
    entity_type: str
    description: str
    file_source: str


@dataclass(frozen=True)
class ParsedGraphRelation:
    source_entity: str
    target_entity: str
    relation_type: str
    description: str
    file_source: str


@dataclass(frozen=True)
class GraphProjectionBuildResult:
    root_entity: ParsedGraphEntity
    entities: list[ParsedGraphEntity]
    relations: list[ParsedGraphRelation]
    validation_errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RetrievalProjectionDocument:
    file_source: str
    text: str
    origin_file_sources: list[str]
    kind: str


_ENTITY_PATTERN = re.compile(r"^\s*[*-]\s*(?P<kind>[^:]+):\s*(?P<name>.+?)\s*$")
_RELATION_PATTERN = re.compile(r"^\s*(?P<source>.+?)\s*->\s*(?P<relation>.+?)\s*->\s*(?P<target>.+?)\s*$")
_STATUS_PATTERN = re.compile(r"(?:\bstatus\b|статус)\s*:\s*`?(?P<value>[a-zа-я_]+)`?", flags=re.IGNORECASE)
_PRIORITY_PATTERN = re.compile(r"(?:\bpriority\b|приоритет)\s*:\s*`?(?P<value>[a-zа-я0-9_]+)`?", flags=re.IGNORECASE)


def has_deterministic_inputs(repo_root: Path, project_id: str) -> bool:
    project_dir = repo_root / "knowledge_base" / project_id
    return _resolve_graph_paths(project_dir, "graph_entities") and _resolve_graph_paths(project_dir, "graph_relations")


def build_graph_projection(repo_root: Path, project_id: str) -> GraphProjectionBuildResult:
    project_dir = repo_root / "knowledge_base" / project_id
    entity_paths = _resolve_graph_paths(project_dir, "graph_entities")
    relation_paths = _resolve_graph_paths(project_dir, "graph_relations")
    if not entity_paths or not relation_paths:
        raise ProjectIngestError(f"deterministic ingest requires graph_entities and graph_relations for {project_id}")

    project_root = ParsedGraphEntity(
        entity_name=_namespaced_entity_name(project_id, "__root__"),
        display_name="__root__",
        entity_type="PROJECT",
        description=f"Project graph root for {project_id}.",
        file_source=f"{project_id}/graph_entities.md",
    )
    entities: list[ParsedGraphEntity] = [project_root]
    relations: list[ParsedGraphRelation] = []
    validation_errors: list[str] = []
    seen_display_names: dict[str, str] = {}
    seen_relation_keys: set[tuple[str, str, str]] = set()

    for path in entity_paths:
        file_source = f"{project_id}/{path.relative_to(project_dir).as_posix()}"
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = _ENTITY_PATTERN.match(line)
            if match is None:
                continue
            entity_type = match.group("kind").strip().upper().replace(" ", "_")
            display_name = match.group("name").strip()
            if not entity_type or not display_name:
                validation_errors.append(f"{file_source}:{line_no}: graph entity must include type and name")
                continue
            if display_name in seen_display_names:
                validation_errors.append(
                    f"{file_source}:{line_no}: duplicate graph entity '{display_name}' already defined in {seen_display_names[display_name]}"
                )
                continue
            seen_display_names[display_name] = f"{file_source}:{line_no}"
            entity = ParsedGraphEntity(
                entity_name=_namespaced_entity_name(project_id, display_name),
                display_name=display_name,
                entity_type=entity_type,
                description=f"{entity_type}: {display_name}",
                file_source=file_source,
            )
            entities.append(entity)
            relations.append(
                ParsedGraphRelation(
                    source_entity=project_root.entity_name,
                    target_entity=entity.entity_name,
                    relation_type="contains",
                    description=f"{project_id} contains {display_name}",
                    file_source=file_source,
                )
            )

    entity_lookup = {entity.display_name: entity for entity in entities}
    for path in relation_paths:
        file_source = f"{project_id}/{path.relative_to(project_dir).as_posix()}"
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            match = _RELATION_PATTERN.match(line.strip())
            if match is None:
                continue
            source_name = match.group("source").strip()
            relation_type = match.group("relation").strip()
            target_name = match.group("target").strip()
            if not source_name or not relation_type or not target_name:
                validation_errors.append(f"{file_source}:{line_no}: graph relation must include source, relation and target")
                continue
            if source_name == target_name:
                validation_errors.append(f"{file_source}:{line_no}: self relation is not allowed for '{source_name}'")
                continue
            source_entity = entity_lookup.get(source_name)
            target_entity = entity_lookup.get(target_name)
            if source_entity is None:
                validation_errors.append(f"{file_source}:{line_no}: relation source '{source_name}' is not declared in graph_entities")
                continue
            if target_entity is None:
                validation_errors.append(f"{file_source}:{line_no}: relation target '{target_name}' is not declared in graph_entities")
                continue
            relation_key = (source_entity.entity_name, relation_type.lower(), target_entity.entity_name)
            if relation_key in seen_relation_keys:
                validation_errors.append(
                    f"{file_source}:{line_no}: duplicate relation '{source_name} -> {relation_type} -> {target_name}'"
                )
                continue
            seen_relation_keys.add(relation_key)
            relations.append(
                ParsedGraphRelation(
                    source_entity=source_entity.entity_name,
                    target_entity=target_entity.entity_name,
                    relation_type=relation_type,
                    description=f"{source_name} {relation_type} {target_name}",
                    file_source=file_source,
                )
            )

    return GraphProjectionBuildResult(
        root_entity=project_root,
        entities=entities,
        relations=relations,
        validation_errors=validation_errors,
    )


def build_retrieval_projection(repo_root: Path, project_id: str) -> list[RetrievalProjectionDocument]:
    project_dir = repo_root / "knowledge_base" / project_id
    if not project_dir.is_dir():
        raise ProjectIngestError(f"canonical project directory does not exist: {project_dir}")

    projection_docs: list[RetrievalProjectionDocument] = []
    for path in _iter_selected_projection_paths(project_dir):
        origin_file_source = f"{project_id}/{path.relative_to(project_dir).as_posix()}"
        projection_file_source = f"{project_id}/{PROJECTION_NAMESPACE}/{path.relative_to(project_dir).as_posix()}"
        kind = _projection_kind_for_path(path)
        body = path.read_text(encoding="utf-8")
        text = build_projection_document_text(
            project_id=project_id,
            projection_file_source=projection_file_source,
            body=body,
            origin_file_sources=[origin_file_source],
            kind=kind,
        )
        projection_docs.append(
            RetrievalProjectionDocument(
                file_source=projection_file_source,
                text=text,
                origin_file_sources=[origin_file_source],
                kind=kind,
            )
        )
    if not projection_docs:
        raise ProjectIngestError(f"deterministic ingest produced no retrieval projection docs for {project_id}")
    return projection_docs


def build_projection_document_text(
    *,
    project_id: str,
    projection_file_source: str,
    body: str,
    origin_file_sources: list[str],
    kind: str,
) -> str:
    origin_lines = "\n".join(f"- Origin: `{origin}`" for origin in origin_file_sources)
    return (
        f"<!-- project_id: {project_id} -->\n"
        f"<!-- file_source: {projection_file_source} -->\n"
        f"<!-- projection_kind: {kind} -->\n"
        f"<!-- origin_file_sources: {','.join(origin_file_sources)} -->\n\n"
        f"# Retrieval Projection\n\n"
        f"- Projection kind: `{kind}`\n"
        f"{origin_lines}\n\n"
        f"{body}"
    )


def canonicalize_projection_file_source(file_source: str) -> tuple[str, list[str]]:
    normalized = file_source.strip().replace("\\", "/")
    marker = f"/{PROJECTION_NAMESPACE}/"
    if marker not in normalized:
        return normalized, [normalized] if normalized else []
    canonical = normalized.replace(marker, "/", 1)
    return canonical, [canonical]


def extract_project_graph_entity_names(graph_payload: object, *, project_id: str) -> list[str]:
    prefix = f"{project_id}::"
    collected: set[str] = set()

    def visit(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                lowered = str(key).lower()
                if lowered in {"label", "name", "entity_name", "id", "source", "target"} and isinstance(item, str):
                    candidate = item.strip()
                    if candidate.startswith(prefix):
                        collected.add(candidate)
                else:
                    visit(item)
            return
        if isinstance(value, list):
            for item in value:
                visit(item)

    visit(graph_payload)
    return sorted(collected)


def projection_doc_file_source_prefix(project_id: str) -> str:
    return f"{project_id}/{PROJECTION_NAMESPACE}/"


def _resolve_graph_paths(project_dir: Path, stem: str) -> list[Path]:
    direct = project_dir / f"{stem}.md"
    nested = project_dir / stem
    if direct.is_file():
        return [direct]
    if nested.is_dir():
        return sorted(path for path in nested.rglob("*.md") if path.is_file())
    return []


def _iter_selected_projection_paths(project_dir: Path) -> Iterable[Path]:
    selected: list[Path] = []
    selected.extend(_collect_candidate_markdown_paths(project_dir, "00_project"))
    selected.extend(_filter_decision_paths(_collect_candidate_markdown_paths(project_dir, "03_decisions")))
    selected.extend(_collect_candidate_markdown_paths(project_dir, "04_hypotheses"))
    selected.extend(_filter_backlog_paths(_collect_candidate_markdown_paths(project_dir, "05_backlog")))
    selected.extend(_collect_candidate_markdown_paths(project_dir, "06_components"))
    selected.extend(_collect_candidate_markdown_paths(project_dir, "07_links"))

    seen: set[Path] = set()
    for path in selected:
        if path in seen:
            continue
        seen.add(path)
        yield path


def _collect_candidate_markdown_paths(project_dir: Path, stem: str) -> list[Path]:
    direct = project_dir / f"{stem}.md"
    nested = project_dir / stem
    results: list[Path] = []
    if direct.is_file():
        results.append(direct)
    if nested.is_dir():
        results.extend(sorted(path for path in nested.rglob("*.md") if path.is_file()))
    return results


def _filter_decision_paths(paths: list[Path]) -> list[Path]:
    filtered: list[Path] = []
    for path in paths:
        content = path.read_text(encoding="utf-8")
        status = _extract_status(content)
        if status in {"accepted", "proposed", "active", "current", "in_progress", ""}:
            filtered.append(path)
    return filtered


def _filter_backlog_paths(paths: list[Path]) -> list[Path]:
    filtered: list[Path] = []
    for path in paths:
        content = path.read_text(encoding="utf-8")
        status = _extract_status(content)
        priority = _extract_priority(content)
        if status in {"active", "current", "in_progress"}:
            filtered.append(path)
            continue
        if status == "proposed" and priority in {"high", "p0", "p1", "critical"}:
            filtered.append(path)
    return filtered


def _extract_status(text: str) -> str:
    match = _STATUS_PATTERN.search(text)
    if match is None:
        return ""
    return match.group("value").strip().lower()


def _extract_priority(text: str) -> str:
    match = _PRIORITY_PATTERN.search(text)
    if match is None:
        return ""
    return match.group("value").strip().lower()


def _projection_kind_for_path(path: Path) -> str:
    normalized = path.as_posix()
    if "/03_decisions/" in normalized or normalized.endswith("/03_decisions.md"):
        return "decision"
    if "/04_hypotheses/" in normalized or normalized.endswith("/04_hypotheses.md"):
        return "hypothesis"
    if "/05_backlog/" in normalized or normalized.endswith("/05_backlog.md"):
        return "task"
    if "/06_components/" in normalized or normalized.endswith("/06_components.md"):
        return "component"
    if normalized.endswith("/07_links.md") or "/07_links/" in normalized:
        return "link"
    return "project_context"


def _namespaced_entity_name(project_id: str, display_name: str) -> str:
    return f"{project_id}::{display_name}"
