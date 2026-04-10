from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any

from .bundle_markdown import (
    _default_status_for_table,
    _extract_constraint_lines,
    _extract_logical_id,
    _extract_named_section,
    _extract_priority,
    _extract_record_title,
    _extract_status,
    _hash_text,
    _iter_section_records,
    _normalize_body,
    _section_family,
    _stable_record_id,
)
from ..db.models import MutationOperation, StructuredMutationBundle


_STATUS_LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Статус|Status)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_NEXT_STEP_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Следующий шаг|Next step)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_LINK_SOURCE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Источник|Source)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_LINK_TARGET_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Цель|Target)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_LINK_TYPE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Тип|Type)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_ENTITY_TYPE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Тип|Type)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_REL_SOURCE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Источник|Source)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_REL_TYPE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Связь|Relation|Type)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_REL_TARGET_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:Цель|Target)\s*:\s*(.+?)\s*$", flags=re.IGNORECASE | re.MULTILINE)
_BULLET_VALUE_TEMPLATE = r"^\s*(?:[-*]\s*)?(?:{names})\s*:\s*(.+?)\s*$"
_GENERIC_TOP_HEADING_RE = re.compile(r"^\s*#\s+(Project|Decisions|Hypotheses|Backlog|Components|Links)\s*$", flags=re.IGNORECASE)
_SECOND_LEVEL_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", flags=re.MULTILINE)


@dataclass(frozen=True)
class BundleAdapterResult:
    bundle: StructuredMutationBundle
    warnings: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)


_BOOTSTRAP_SECTION_FAMILY = "09_bootstrap_projection"
_BOOTSTRAP_ALLOWED_FILES = {
    "manifest.md",
    "current_state.md",
    "active_constraints.md",
    "next_steps.md",
    "active_task.md",
    "active_adr.md",
}


def build_structured_bundle_from_parsed_files(
    *,
    project_id: str,
    parsed_files: list[tuple[str, str]],
    audit_source_ref: str,
    audit_kind: str,
    audit_raw_text: str,
    source_metadata: dict[str, Any] | None = None,
) -> BundleAdapterResult:
    operations: list[MutationOperation] = []
    deferred_operations: list[MutationOperation] = []
    warnings: list[str] = []
    validation_errors: list[str] = []
    normalized_source_metadata = dict(source_metadata or {})

    for raw_name, content in parsed_files:
        file_source = f"{project_id}/{raw_name}"
        family = _section_family(file_source)

        if family == "00_project":
            project_operations = _build_project_operations(project_id, file_source, content)
            for operation in project_operations:
                if operation.op == "set_project_execution_state":
                    deferred_operations.append(operation)
                else:
                    operations.append(operation)
            continue
        if family == "03_decisions":
            operations.extend(_build_structured_record_ops(project_id, file_source, content, "decisions"))
            if "/" in raw_name:
                warnings.append(f"Split bundle layout detected and normalized into monolithic DB state: {raw_name}")
            continue
        if family == "04_hypotheses":
            operations.extend(_build_structured_record_ops(project_id, file_source, content, "hypotheses"))
            if "/" in raw_name:
                warnings.append(f"Split bundle layout detected and normalized into monolithic DB state: {raw_name}")
            continue
        if family == "05_backlog":
            operations.extend(_build_structured_record_ops(project_id, file_source, content, "backlog_items"))
            if "/" in raw_name:
                warnings.append(f"Split bundle layout detected and normalized into monolithic DB state: {raw_name}")
            continue
        if family == "06_components":
            operations.extend(_build_structured_record_ops(project_id, file_source, content, "components"))
            if "/" in raw_name:
                warnings.append(f"Split bundle layout detected and normalized into monolithic DB state: {raw_name}")
            continue
        if family == "07_links":
            operations.extend(_build_link_operations(project_id, file_source, content))
            continue
        if family == "graph_entities":
            operations.extend(_build_graph_entity_operations(project_id, file_source, content))
            continue
        if family == "graph_relations":
            operations.extend(_build_graph_relation_operations(project_id, file_source, content))
            continue

        if family == "08_source_map":
            warnings.append(f"Source map stored as unresolved artifact instead of structured source map: {raw_name}")
        elif family == _BOOTSTRAP_SECTION_FAMILY:
            operation, error = _build_bootstrap_projection_artifact_op(project_id, raw_name, file_source, content)
            if error:
                validation_errors.append(error)
            elif operation is not None:
                operations.append(operation)
            continue
        else:
            warnings.append(f"Unsupported section family routed to import_artifacts: {raw_name}")
        operations.append(
            MutationOperation(
                op="upsert_import_artifact",
                record={
                    "artifact_id": _stable_record_id(file_source, 1, prefix="bundle-artifact"),
                    "section_name": family,
                    "artifact_kind": "unresolved_section",
                    "raw_text": content,
                    "source_ref": file_source,
                    "status": "unresolved",
                    "payload_json": {
                        "raw_name": raw_name,
                        "reason": "source_map_section" if family == "08_source_map" else "unsupported_section_family",
                    },
                },
            )
        )

    operations.extend(deferred_operations)
    operations.append(
        MutationOperation(
            op="append_source_audit",
            record={
                "audit_id": _stable_audit_id(project_id, audit_kind, audit_source_ref, audit_raw_text),
                "source_kind": audit_kind,
                "source_ref": audit_source_ref,
                "source_hash": _hash_text(audit_raw_text),
                "raw_text": audit_raw_text,
                "metadata_json": normalized_source_metadata,
            },
        )
    )

    return BundleAdapterResult(
        bundle=StructuredMutationBundle(
            project_id=project_id,
            target_scope="canonical",
            operations=operations,
            source_metadata=normalized_source_metadata,
            idempotency_key=_stable_audit_id(project_id, audit_kind, audit_source_ref, audit_raw_text),
        ),
        warnings=warnings,
        validation_errors=validation_errors,
    )


def _build_bootstrap_projection_artifact_op(
    project_id: str,
    raw_name: str,
    file_source: str,
    content: str,
) -> tuple[MutationOperation | None, str]:
    rel_parts = raw_name.split("/", 1)
    if len(rel_parts) != 2 or rel_parts[0] != _BOOTSTRAP_SECTION_FAMILY:
        return None, f"Unsupported bootstrap projection path: {raw_name}"
    file_name = rel_parts[1]
    if "/" in file_name or file_name not in _BOOTSTRAP_ALLOWED_FILES:
        allowed = ", ".join(sorted(_BOOTSTRAP_ALLOWED_FILES))
        return None, f"Unsupported bootstrap projection file '{raw_name}'. Allowed files: {allowed}"
    return (
        MutationOperation(
            op="upsert_import_artifact",
            record={
                "artifact_id": _stable_record_id(file_source, 1, prefix="bootstrap-projection"),
                "section_name": _BOOTSTRAP_SECTION_FAMILY,
                "artifact_kind": "bootstrap_projection_file",
                "raw_text": content,
                "source_ref": file_source,
                "status": "active",
                "payload_json": {
                    "raw_name": raw_name,
                    "bootstrap_file": file_name,
                },
            },
        ),
        "",
    )


def _build_project_operations(project_id: str, file_source: str, content: str) -> list[MutationOperation]:
    title = _extract_named_value(content, ("Название", "Title")) or _extract_non_generic_heading(content) or project_id
    status = _extract_named_value(content, ("Статус", "Status")) or _extract_status(content) or "active"
    current_focus = _extract_named_value(content, ("Суть", "Goal", "Цель", "Current Focus", "CurrentFocus"))
    active_task_id = _extract_named_value(content, ("Активная задача", "Active Task", "ActiveTask"))
    next_step_text = _extract_named_value(content, ("Следующий шаг", "Next Step", "NextStep")) or _extract_named_line(content, _NEXT_STEP_RE)

    operations = [
        MutationOperation(
            op="upsert_project",
            record={
                "title": title,
                "status": status,
                "metadata_json": {"source_ref": file_source, "content_hash": _hash_text(content)},
            },
        ),
        MutationOperation(
            op="set_project_execution_state",
            record={
                "current_focus": current_focus,
                "active_task_id": active_task_id,
                "next_step_text": next_step_text,
                "warnings_json": [],
                "snapshot_json": {"source_ref": file_source, "content_hash": _hash_text(content)},
            },
        ),
    ]

    for index, line in enumerate(_extract_constraint_lines(content), start=1):
        operations.append(
            MutationOperation(
                op="upsert_constraint",
                record={
                    "constraint_id": _stable_record_id(file_source, index, prefix="constraint"),
                    "title": _stable_record_id(file_source, index, prefix="constraint"),
                    "body": line,
                    "status": "active",
                    "metadata_json": {"source_ref": file_source, "content_hash": _hash_text(line)},
                },
            )
        )
    return operations


def _build_structured_record_ops(project_id: str, file_source: str, content: str, table_name: str) -> list[MutationOperation]:
    operations: list[MutationOperation] = []
    op_name = {
        "decisions": "upsert_decision",
        "hypotheses": "upsert_hypothesis",
        "backlog_items": "upsert_backlog_item",
        "components": "upsert_component",
    }[table_name]
    id_field = {
        "decisions": "decision_id",
        "hypotheses": "hypothesis_id",
        "backlog_items": "backlog_item_id",
        "components": "component_id",
    }[table_name]
    enforce_logical_id = table_name in {"decisions", "backlog_items", "components"}

    for index, (record_source, record_content) in enumerate(_iter_section_records(file_source, content), start=1):
        logical_id = _extract_primary_logical_id(record_content)
        if not logical_id and enforce_logical_id:
            continue
        if not logical_id:
            logical_id = _stable_record_id(record_source, index)
        payload: dict[str, Any] = {
            id_field: logical_id,
            "status": _extract_status(record_content) or _default_status_for_table(table_name),
            "metadata_json": {"source_ref": record_source, "content_hash": _hash_text(record_content)},
        }
        title = _extract_structured_record_title(record_content, logical_id)
        body = _normalize_structured_record_body(record_content)
        if table_name == "decisions":
            payload.update({"title": title, "decision_text": body, "rationale": "", "consequences": ""})
        elif table_name == "hypotheses":
            payload.update({"title": title, "body": body})
        elif table_name == "backlog_items":
            payload.update({"title": title, "priority": _extract_priority(record_content) or "", "body": body})
        elif table_name == "components":
            payload.update({"name": title, "description": body})
        operations.append(MutationOperation(op=op_name, record=payload))
    return operations


def _build_link_operations(project_id: str, file_source: str, content: str) -> list[MutationOperation]:
    operations: list[MutationOperation] = []
    bullet_lines = [line.strip()[2:].strip() for line in content.splitlines() if line.strip().startswith(("- ", "* "))]
    uses_structured_link_records = bool(_SECOND_LEVEL_HEADING_RE.search(content)) or any(
        marker in content for marker in ("Source:", "Target:", "Type:", "Источник:", "Цель:", "Тип:")
    )
    if bullet_lines and not uses_structured_link_records:
        for index, line in enumerate(bullet_lines, start=1):
            operations.append(
                MutationOperation(
                    op="upsert_link",
                    record={
                        "link_id": _stable_record_id(file_source, index, prefix="link"),
                        "link_type": "related",
                        "source_ref": project_id,
                        "target_ref": line,
                        "metadata_json": {"source_ref": file_source, "content_hash": _hash_text(line)},
                    },
                )
            )
        return operations

    for index, (record_source, record_content) in enumerate(_iter_section_records(file_source, content), start=1):
        operations.append(
            MutationOperation(
                op="upsert_link",
                record={
                    "link_id": _extract_primary_logical_id(record_content) or _stable_record_id(record_source, index, prefix="link"),
                    "link_type": _extract_named_line(record_content, _LINK_TYPE_RE) or "related",
                    "source_ref": _extract_named_line(record_content, _LINK_SOURCE_RE) or project_id,
                    "target_ref": _extract_named_line(record_content, _LINK_TARGET_RE) or _normalize_body(record_content),
                    "metadata_json": {"source_ref": record_source, "content_hash": _hash_text(record_content)},
                },
            )
        )
    return operations


def _build_graph_entity_operations(project_id: str, file_source: str, content: str) -> list[MutationOperation]:
    operations: list[MutationOperation] = []
    for index, (record_source, record_content) in enumerate(_iter_section_records(file_source, content), start=1):
        entity_id = _extract_primary_logical_id(record_content) or _stable_record_id(record_source, index, prefix="entity")
        operations.append(
            MutationOperation(
                op="upsert_graph_entity",
                record={
                    "entity_id": entity_id,
                    "entity_type": _extract_named_line(record_content, _ENTITY_TYPE_RE) or "node",
                    "display_name": _extract_structured_record_title(record_content, entity_id),
                    "description": _normalize_structured_record_body(record_content),
                    "metadata_json": {"source_ref": record_source, "content_hash": _hash_text(record_content)},
                },
            )
        )
    return operations


def _build_graph_relation_operations(project_id: str, file_source: str, content: str) -> list[MutationOperation]:
    operations: list[MutationOperation] = []
    for index, (record_source, record_content) in enumerate(_iter_section_records(file_source, content), start=1):
        relation_id = _extract_primary_logical_id(record_content) or _stable_record_id(record_source, index, prefix="relation")
        operations.append(
            MutationOperation(
                op="upsert_graph_relation",
                record={
                    "relation_id": relation_id,
                    "source_entity_id": _extract_named_line(record_content, _REL_SOURCE_RE),
                    "relation_type": _extract_named_line(record_content, _REL_TYPE_RE) or "related_to",
                    "target_entity_id": _extract_named_line(record_content, _REL_TARGET_RE),
                    "description": _normalize_structured_record_body(record_content),
                    "metadata_json": {"source_ref": record_source, "content_hash": _hash_text(record_content)},
                },
            )
        )
    return operations


def _extract_named_line(text: str, pattern: re.Pattern[str]) -> str:
    match = pattern.search(text)
    return match.group(1).strip() if match else ""


def _extract_named_value(text: str, names: tuple[str, ...]) -> str:
    section_value = _extract_named_section(text, names)
    if section_value:
        return section_value
    names_pattern = "|".join(re.escape(name) for name in names)
    pattern = re.compile(_BULLET_VALUE_TEMPLATE.format(names=names_pattern), flags=re.IGNORECASE | re.MULTILINE)
    return _extract_named_line(text, pattern)


def _extract_non_generic_heading(text: str) -> str:
    heading = _extract_record_title(text)
    if not heading:
        return ""
    return "" if _GENERIC_TOP_HEADING_RE.match(f"# {heading}") else heading


def _extract_primary_logical_id(text: str) -> str:
    logical_id = _extract_logical_id(text)
    if logical_id and _looks_like_logical_id(logical_id):
        return logical_id
    heading = _extract_second_level_heading(text)
    if not heading:
        return ""
    bracket_match = re.match(r"^\[(?P<logical_id>[A-Za-z0-9._-]+)\]", heading)
    if bracket_match:
        candidate = bracket_match.group("logical_id")
        return candidate if _looks_like_logical_id(candidate) else ""
    inline_match = re.match(r"^(?P<logical_id>[A-Za-z0-9._-]+)\b", heading)
    if not inline_match:
        return ""
    candidate = inline_match.group("logical_id")
    return candidate if _looks_like_logical_id(candidate) else ""


def _extract_structured_record_title(text: str, logical_id: str) -> str:
    named_title = _extract_named_value(text, ("Title", "Название", "Name", "Имя"))
    if named_title:
        return named_title
    heading = _extract_second_level_heading(text)
    if heading:
        normalized_heading = re.sub(r"^\[(?P<logical_id>[A-Za-z0-9._-]+)\]\s*", "", heading).strip()
        if logical_id and normalized_heading.lower().startswith(logical_id.lower()):
            normalized_heading = normalized_heading[len(logical_id) :].lstrip(" :-")
        if normalized_heading and normalized_heading != logical_id:
            return normalized_heading
    return _extract_non_generic_heading(text) or logical_id


def _normalize_structured_record_body(text: str) -> str:
    normalized: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not normalized and (not stripped or _GENERIC_TOP_HEADING_RE.match(stripped)):
            continue
        if re.match(r"^\s*(?:[-*]\s*)?(?:Title|Название|Name|Имя|Status|Статус|Priority|Приоритет)\s*:", line, flags=re.IGNORECASE):
            continue
        normalized.append(line)
    body = "\n".join(normalized).strip()
    return body or _normalize_body(text)


def _extract_second_level_heading(text: str) -> str:
    match = _SECOND_LEVEL_HEADING_RE.search(text)
    return match.group(1).strip() if match else ""


def _stable_audit_id(project_id: str, audit_kind: str, audit_source_ref: str, audit_raw_text: str) -> str:
    digest = hashlib.sha1(f"{project_id}|{audit_kind}|{audit_source_ref}|{audit_raw_text}".encode("utf-8")).hexdigest()[:16]
    return f"audit-{digest}"


def _looks_like_logical_id(value: str) -> bool:
    normalized = value.strip()
    if not re.match(r"^[A-Za-z0-9._-]+$", normalized):
        return False
    return any(ch.isdigit() for ch in normalized) or any(marker in normalized for marker in ("-", "_", "."))
