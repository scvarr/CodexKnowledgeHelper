from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from ..project import ProjectIngestError, validate_project_id
from .models import MutationApplyResult, MutationOperation, StructuredMutationBundle
from .repositories import DBRepository, DBSettings


_ALLOWED_SCOPES = {"canonical", "branch", "merge_outcome"}
_CANONICAL_OPS = {
    "upsert_project",
    "set_project_execution_state",
    "upsert_constraint",
    "upsert_decision",
    "upsert_hypothesis",
    "upsert_backlog_item",
    "upsert_component",
    "upsert_link",
    "upsert_graph_entity",
    "upsert_graph_relation",
    "upsert_import_artifact",
    "append_source_audit",
}
_BRANCH_OPS = {
    "upsert_work_branch",
    "set_branch_execution_state",
    "upsert_branch_task_link",
    "append_branch_note",
}
_MERGE_OPS = {
    "promote_branch_merge",
    "complete_backlog_item",
    "promote_decision_from_branch_note",
    "update_component_after_merge",
    "update_project_execution_state_after_merge",
    "set_work_branch_status",
}
_BRANCH_NOTE_KINDS = {"summary", "progress", "risk", "decision_proposal", "test_result", "merge_note"}
_BRANCH_REL_TYPES = {"implements", "investigates", "blocks", "partial_for"}
_MERGE_BRANCH_STATUSES = {"merged", "abandoned"}
_TABLE_TO_SECTION = {
    "projects": "00_project",
    "project_execution_state": "00_project",
    "constraints": "00_project",
    "decisions": "03_decisions",
    "hypotheses": "04_hypotheses",
    "backlog_items": "05_backlog",
    "components": "06_components",
    "links": "07_links",
    "source_audits": "08_source_map",
    "import_artifacts": "08_source_map",
    "graph_entities": "graph_entities",
    "graph_relations": "graph_relations",
}
_SECTION_TO_FILE = {
    "00_project": "00_project.md",
    "03_decisions": "03_decisions.md",
    "04_hypotheses": "04_hypotheses.md",
    "05_backlog": "05_backlog.md",
    "06_components": "06_components.md",
    "07_links": "07_links.md",
    "08_source_map": "08_source_map.md",
    "graph_entities": "graph_entities.md",
    "graph_relations": "graph_relations.md",
}
_BOOTSTRAP_PROJECTION_SECTION = "09_bootstrap_projection"


def validate_structured_mutation_bundle(settings: DBSettings, bundle: StructuredMutationBundle) -> list[str]:
    errors: list[str] = []
    try:
        project_id = validate_project_id(bundle.project_id)
    except ProjectIngestError as exc:
        return [str(exc)]

    if bundle.target_scope not in _ALLOWED_SCOPES:
        errors.append(f"Unsupported target_scope: {bundle.target_scope}")
        return errors
    if not bundle.operations:
        errors.append("operations must not be empty")
        return errors

    repository = DBRepository(settings)
    project_exists = _project_exists(repository, settings.schema, project_id)
    branch_cache: dict[str, dict[str, Any] | None] = {}
    backlog_cache: dict[str, bool] = {}
    graph_cache: dict[str, bool] = {}
    branch_note_cache: dict[str, dict[str, Any] | None] = {}

    for index, operation in enumerate(bundle.operations, start=1):
        prefix = f"operations[{index}]"
        errors.extend(
            _validate_operation(
                repository=repository,
                schema=settings.schema,
                project_id=project_id,
                project_exists=project_exists,
                target_scope=bundle.target_scope,
                operation=operation,
                prefix=prefix,
                branch_cache=branch_cache,
                backlog_cache=backlog_cache,
                graph_cache=graph_cache,
                branch_note_cache=branch_note_cache,
            )
        )
        project_exists = _advance_validation_state(
            project_exists=project_exists,
            project_id=project_id,
            operation=operation,
            branch_cache=branch_cache,
            backlog_cache=backlog_cache,
            graph_cache=graph_cache,
            branch_note_cache=branch_note_cache,
        )
    return errors


def apply_structured_mutation_bundle(settings: DBSettings, bundle: StructuredMutationBundle) -> MutationApplyResult:
    validation_errors = validate_structured_mutation_bundle(settings, bundle)
    if validation_errors:
        return MutationApplyResult(
            project_id=bundle.project_id,
            target_scope=bundle.target_scope,
            applied=False,
            validation_errors=validation_errors,
        )

    project_id = validate_project_id(bundle.project_id)
    repository = DBRepository(settings)
    created_counts: defaultdict[str, int] = defaultdict(int)
    updated_counts: defaultdict[str, int] = defaultdict(int)
    affected_tables: list[str] = []
    warnings: list[str] = []

    with repository.transaction() as conn:
        with conn.cursor() as cur:
            for operation in bundle.operations:
                outcome = _apply_operation(
                    cur=cur,
                    schema=settings.schema,
                    project_id=project_id,
                    target_scope=bundle.target_scope,
                    operation=operation,
                    source_metadata=bundle.source_metadata,
                )
                if outcome["table"] not in affected_tables:
                    affected_tables.append(outcome["table"])
                created_counts[outcome["table"]] += outcome["created"]
                updated_counts[outcome["table"]] += outcome["updated"]
                warnings.extend(outcome["warnings"])

            artifact_sections = _artifact_sections_from_operations(bundle.operations)
            _touch_affected_sections(cur, settings.schema, project_id, affected_tables, artifact_sections)

    artifact_sections = _artifact_sections_from_operations(bundle.operations)
    affected_sections = _affected_sections_for_tables(affected_tables, artifact_sections)
    bootstrap_projection_targets = _bootstrap_projection_targets_from_operations(bundle.operations)
    projection_targets = _projection_targets_for_sections(affected_sections, bootstrap_projection_targets)
    projection_sync_targets = list(projection_targets)
    if bundle.target_scope == "branch":
        affected_sections = []
        projection_targets = []
        projection_sync_targets = []

    return MutationApplyResult(
        project_id=project_id,
        target_scope=bundle.target_scope,
        applied=True,
        affected_tables=affected_tables,
        affected_sections=affected_sections,
        projection_targets=projection_targets,
        projection_sync_targets=projection_sync_targets,
        created_counts=dict(created_counts),
        updated_counts=dict(updated_counts),
        warnings=warnings,
        validation_errors=[],
    )


def _validate_operation(
    *,
    repository: DBRepository,
    schema: str,
    project_id: str,
    project_exists: bool,
    target_scope: str,
    operation: MutationOperation,
    prefix: str,
    branch_cache: dict[str, dict[str, Any] | None],
    backlog_cache: dict[str, bool],
    graph_cache: dict[str, bool],
    branch_note_cache: dict[str, dict[str, Any] | None],
) -> list[str]:
    errors: list[str] = []
    record = operation.record or {}
    op = operation.op

    if target_scope == "canonical" and op not in _CANONICAL_OPS:
        return [f"{prefix}: operation '{op}' is not allowed for canonical scope"]
    if target_scope == "branch" and op not in _BRANCH_OPS:
        return [f"{prefix}: operation '{op}' is not allowed for branch scope"]
    if target_scope == "merge_outcome" and op not in _MERGE_OPS:
        return [f"{prefix}: operation '{op}' is not allowed for merge_outcome scope"]

    if op in _CANONICAL_OPS | _MERGE_OPS and not project_exists and op != "upsert_project":
        errors.append(f"{prefix}: project '{project_id}' does not exist")

    def require_fields(*names: str) -> None:
        for name in names:
            if not str(record.get(name, "")).strip():
                errors.append(f"{prefix}: missing required field '{name}'")

    if op == "upsert_project":
        require_fields("title")
    elif op == "set_project_execution_state":
        if not project_exists:
            errors.append(f"{prefix}: project '{project_id}' does not exist")
        active_task_id = str(record.get("active_task_id", "")).strip()
        if active_task_id and not _backlog_item_exists(repository, schema, project_id, active_task_id, backlog_cache):
            errors.append(f"{prefix}: active task '{active_task_id}' does not exist in project '{project_id}'")
    elif op == "upsert_constraint":
        require_fields("constraint_id")
    elif op == "upsert_decision":
        require_fields("decision_id")
    elif op == "upsert_hypothesis":
        require_fields("hypothesis_id")
    elif op == "upsert_backlog_item":
        require_fields("backlog_item_id")
    elif op == "upsert_component":
        require_fields("component_id")
    elif op == "upsert_link":
        require_fields("link_id")
    elif op == "upsert_graph_entity":
        require_fields("entity_id")
    elif op == "upsert_graph_relation":
        require_fields("relation_id", "source_entity_id", "target_entity_id")
        for entity_id_field in ("source_entity_id", "target_entity_id"):
            entity_id = str(record.get(entity_id_field, "")).strip()
            if entity_id and not _graph_entity_exists(repository, schema, project_id, entity_id, graph_cache):
                errors.append(f"{prefix}: graph entity '{entity_id}' does not exist in project '{project_id}'")
    elif op == "upsert_import_artifact":
        require_fields("artifact_id", "section_name", "artifact_kind", "raw_text", "source_ref")
    elif op == "append_source_audit":
        require_fields("audit_id", "source_kind", "source_ref")
    elif op == "upsert_work_branch":
        require_fields("branch_id", "git_branch_name")
        linked_task_id = str(record.get("linked_task_id", "")).strip()
        if linked_task_id and not _backlog_item_exists(repository, schema, project_id, linked_task_id, backlog_cache):
            errors.append(f"{prefix}: linked task '{linked_task_id}' does not exist in project '{project_id}'")
    elif op == "set_branch_execution_state":
        require_fields("branch_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        active_task_id = str(record.get("active_task_id", "")).strip()
        if active_task_id and not _backlog_item_exists(repository, schema, project_id, active_task_id, backlog_cache):
            errors.append(f"{prefix}: active task '{active_task_id}' does not exist in project '{project_id}'")
    elif op == "upsert_branch_task_link":
        require_fields("branch_task_link_id", "branch_id", "task_id", "relation_type")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        if str(record.get("relation_type", "")) not in _BRANCH_REL_TYPES:
            errors.append(f"{prefix}: unsupported relation_type '{record.get('relation_type', '')}'")
        task_id = str(record.get("task_id", "")).strip()
        if task_id and not _backlog_item_exists(repository, schema, project_id, task_id, backlog_cache):
            errors.append(f"{prefix}: task '{task_id}' does not exist in project '{project_id}'")
    elif op == "append_branch_note":
        require_fields("branch_note_id", "branch_id", "kind", "content")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        if str(record.get("kind", "")) not in _BRANCH_NOTE_KINDS:
            errors.append(f"{prefix}: unsupported branch note kind '{record.get('kind', '')}'")
    elif op == "promote_branch_merge":
        require_fields("branch_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        elif branch["status"] == "abandoned":
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' is abandoned")
    elif op == "complete_backlog_item":
        require_fields("branch_id", "backlog_item_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        elif branch["status"] == "abandoned":
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' is abandoned")
        backlog_item_id = str(record.get("backlog_item_id", "")).strip()
        if backlog_item_id and not _backlog_item_exists(repository, schema, project_id, backlog_item_id, backlog_cache):
            errors.append(f"{prefix}: backlog item '{backlog_item_id}' does not exist in project '{project_id}'")
    elif op == "promote_decision_from_branch_note":
        require_fields("branch_id", "branch_note_id", "decision_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        elif branch["status"] == "abandoned":
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' is abandoned")
        note = _branch_note_exists(repository, schema, project_id, str(record.get("branch_note_id", "")), branch_note_cache)
        if note is None:
            errors.append(f"{prefix}: branch note '{record.get('branch_note_id', '')}' does not exist in project '{project_id}'")
        elif note["kind"] != "decision_proposal":
            errors.append(f"{prefix}: branch note '{record.get('branch_note_id', '')}' is not a decision_proposal")
    elif op == "update_component_after_merge":
        require_fields("branch_id", "component_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        elif branch["status"] == "abandoned":
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' is abandoned")
    elif op == "update_project_execution_state_after_merge":
        require_fields("branch_id")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        elif branch["status"] == "abandoned":
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' is abandoned")
        active_task_id = str(record.get("active_task_id", "")).strip()
        if active_task_id and not _backlog_item_exists(repository, schema, project_id, active_task_id, backlog_cache):
            errors.append(f"{prefix}: active task '{active_task_id}' does not exist in project '{project_id}'")
    elif op == "set_work_branch_status":
        require_fields("branch_id", "status")
        branch = _branch_exists(repository, schema, project_id, str(record.get("branch_id", "")), branch_cache)
        if branch is None:
            errors.append(f"{prefix}: branch '{record.get('branch_id', '')}' does not exist in project '{project_id}'")
        status = str(record.get("status", "")).strip()
        if status not in _MERGE_BRANCH_STATUSES:
            errors.append(f"{prefix}: merge flow only allows branch status merged or abandoned")
    else:
        errors.append(f"{prefix}: unknown operation '{op}'")
    return errors


def _project_exists(repository: DBRepository, schema: str, project_id: str) -> bool:
    row = repository.fetch_one(
        f'SELECT project_id FROM "{schema}"."projects" WHERE project_id = %s',
        (project_id,),
    )
    return row is not None


def _branch_exists(
    repository: DBRepository,
    schema: str,
    project_id: str,
    branch_id: str,
    cache: dict[str, dict[str, Any] | None],
) -> dict[str, Any] | None:
    if branch_id not in cache:
        cache[branch_id] = repository.fetch_one(
            f'SELECT branch_id, project_id, status FROM "{schema}"."work_branches" WHERE project_id = %s AND branch_id = %s',
            (project_id, branch_id),
        )
    return cache[branch_id]


def _backlog_item_exists(
    repository: DBRepository,
    schema: str,
    project_id: str,
    backlog_item_id: str,
    cache: dict[str, bool],
) -> bool:
    cache_key = f"{project_id}:{backlog_item_id}"
    if cache_key not in cache:
        cache[cache_key] = repository.fetch_one(
            f'SELECT backlog_item_id FROM "{schema}"."backlog_items" WHERE project_id = %s AND backlog_item_id = %s',
            (project_id, backlog_item_id),
        ) is not None
    return cache[cache_key]


def _graph_entity_exists(
    repository: DBRepository,
    schema: str,
    project_id: str,
    entity_id: str,
    cache: dict[str, bool],
) -> bool:
    cache_key = f"{project_id}:{entity_id}"
    if cache_key not in cache:
        cache[cache_key] = repository.fetch_one(
            f'SELECT entity_id FROM "{schema}"."graph_entities" WHERE project_id = %s AND entity_id = %s',
            (project_id, entity_id),
        ) is not None
    return cache[cache_key]


def _branch_note_exists(
    repository: DBRepository,
    schema: str,
    project_id: str,
    branch_note_id: str,
    cache: dict[str, dict[str, Any] | None],
) -> dict[str, Any] | None:
    if branch_note_id not in cache:
        cache[branch_note_id] = repository.fetch_one(
            f'SELECT branch_note_id, project_id, branch_id, kind, content, metadata_json FROM "{schema}"."branch_notes" WHERE project_id = %s AND branch_note_id = %s',
            (project_id, branch_note_id),
        )
    return cache[branch_note_id]


def _advance_validation_state(
    *,
    project_exists: bool,
    project_id: str,
    operation: MutationOperation,
    branch_cache: dict[str, dict[str, Any] | None],
    backlog_cache: dict[str, bool],
    graph_cache: dict[str, bool],
    branch_note_cache: dict[str, dict[str, Any] | None],
) -> bool:
    record = operation.record or {}
    op = operation.op

    if op == "upsert_project":
        project_exists = True
    elif op == "upsert_backlog_item":
        backlog_item_id = str(record.get("backlog_item_id", "")).strip()
        if backlog_item_id:
            backlog_cache[f"{project_id}:{backlog_item_id}"] = True
    elif op == "upsert_graph_entity":
        entity_id = str(record.get("entity_id", "")).strip()
        if entity_id:
            graph_cache[f"{project_id}:{entity_id}"] = True
    elif op == "upsert_work_branch":
        branch_id = str(record.get("branch_id", "")).strip()
        if branch_id:
            branch_cache[branch_id] = {
                "branch_id": branch_id,
                "project_id": project_id,
                "status": str(record.get("status", "")).strip() or "active",
            }
    elif op == "append_branch_note":
        branch_note_id = str(record.get("branch_note_id", "")).strip()
        if branch_note_id:
            branch_note_cache[branch_note_id] = {
                "branch_note_id": branch_note_id,
                "project_id": project_id,
                "branch_id": str(record.get("branch_id", "")).strip(),
                "kind": str(record.get("kind", "")).strip(),
                "content": str(record.get("content", "")).strip(),
                "metadata_json": dict(record.get("metadata_json", {})),
            }
    elif op in {"promote_branch_merge", "set_work_branch_status"}:
        branch_id = str(record.get("branch_id", "")).strip()
        if branch_id and branch_id in branch_cache and branch_cache[branch_id] is not None:
            branch_cache[branch_id]["status"] = str(record.get("status", "")).strip() or "merged"
    return project_exists


def _apply_operation(
    *,
    cur: Any,
    schema: str,
    project_id: str,
    target_scope: str,
    operation: MutationOperation,
    source_metadata: dict[str, Any],
) -> dict[str, Any]:
    record = dict(operation.record or {})
    op = operation.op
    warnings: list[str] = []

    if op == "upsert_project":
        created = _upsert_project(
            cur,
            schema=schema,
            project_id=project_id,
            title=str(record.get("title", "")).strip(),
            status=str(record.get("status", "")).strip() or "active",
            metadata=_merge_metadata(record.get("metadata_json"), source_metadata),
        )
        return {"table": "projects", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "set_project_execution_state":
        created = _upsert_singleton(
            cur,
            schema=schema,
            table_name="project_execution_state",
            project_id=project_id,
            values={
                "current_focus": str(record.get("current_focus", "")).strip(),
                "active_task_id": str(record.get("active_task_id", "")).strip(),
                "next_step_text": str(record.get("next_step_text", "")).strip(),
                "warnings_json": Jsonb(list(record.get("warnings_json", []))),
                "snapshot_json": Jsonb(dict(record.get("snapshot_json", {}))),
            },
        )
        return {"table": "project_execution_state", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_constraint":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="constraints",
            project_id=project_id,
            logical_id_field="constraint_id",
            logical_id=str(record["constraint_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "body": str(record.get("body", "")).strip(),
                "status": str(record.get("status", "")).strip() or "active",
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "constraints", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_decision":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="decisions",
            project_id=project_id,
            logical_id_field="decision_id",
            logical_id=str(record["decision_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "status": str(record.get("status", "")).strip() or "accepted",
                "decision_text": str(record.get("decision_text", "")).strip(),
                "rationale": str(record.get("rationale", "")).strip(),
                "consequences": str(record.get("consequences", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "decisions", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_hypothesis":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="hypotheses",
            project_id=project_id,
            logical_id_field="hypothesis_id",
            logical_id=str(record["hypothesis_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "status": str(record.get("status", "")).strip() or "proposed",
                "body": str(record.get("body", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "hypotheses", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_backlog_item":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="backlog_items",
            project_id=project_id,
            logical_id_field="backlog_item_id",
            logical_id=str(record["backlog_item_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "status": str(record.get("status", "")).strip() or "proposed",
                "priority": str(record.get("priority", "")).strip(),
                "body": str(record.get("body", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "backlog_items", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_component":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="components",
            project_id=project_id,
            logical_id_field="component_id",
            logical_id=str(record["component_id"]).strip(),
            values={
                "name": str(record.get("name", "")).strip(),
                "status": str(record.get("status", "")).strip() or "active",
                "description": str(record.get("description", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "components", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_link":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="links",
            project_id=project_id,
            logical_id_field="link_id",
            logical_id=str(record["link_id"]).strip(),
            values={
                "link_type": str(record.get("link_type", "")).strip(),
                "source_ref": str(record.get("source_ref", "")).strip(),
                "target_ref": str(record.get("target_ref", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "links", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_graph_entity":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="graph_entities",
            project_id=project_id,
            logical_id_field="entity_id",
            logical_id=str(record["entity_id"]).strip(),
            values={
                "entity_type": str(record.get("entity_type", "")).strip(),
                "display_name": str(record.get("display_name", "")).strip(),
                "description": str(record.get("description", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "graph_entities", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_graph_relation":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="graph_relations",
            project_id=project_id,
            logical_id_field="relation_id",
            logical_id=str(record["relation_id"]).strip(),
            values={
                "source_entity_id": str(record.get("source_entity_id", "")).strip(),
                "relation_type": str(record.get("relation_type", "")).strip(),
                "target_entity_id": str(record.get("target_entity_id", "")).strip(),
                "description": str(record.get("description", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "graph_relations", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_import_artifact":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="import_artifacts",
            project_id=project_id,
            logical_id_field="artifact_id",
            logical_id=str(record["artifact_id"]).strip(),
            values={
                "section_name": str(record.get("section_name", "")).strip(),
                "artifact_kind": str(record.get("artifact_kind", "")).strip(),
                "raw_text": str(record.get("raw_text", "")).strip(),
                "payload_json": Jsonb(_merge_metadata(record.get("payload_json"), source_metadata)),
                "source_ref": str(record.get("source_ref", "")).strip(),
                "status": str(record.get("status", "")).strip() or "unresolved",
            },
            touch_updated_at=False,
        )
        return {"table": "import_artifacts", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "append_source_audit":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="source_audits",
            project_id=project_id,
            logical_id_field="audit_id",
            logical_id=str(record["audit_id"]).strip(),
            values={
                "source_kind": str(record.get("source_kind", "")).strip(),
                "source_ref": str(record.get("source_ref", "")).strip(),
                "source_hash": str(record.get("source_hash", "")).strip(),
                "raw_text": str(record.get("raw_text", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
            touch_updated_at=False,
        )
        return {"table": "source_audits", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_work_branch":
        created = _upsert_branch(
            cur,
            schema=schema,
            project_id=project_id,
            branch_id=str(record["branch_id"]).strip(),
            values={
                "git_branch_name": str(record["git_branch_name"]).strip(),
                "base_ref": str(record.get("base_ref", "")).strip(),
                "status": str(record.get("status", "")).strip() or "active",
                "title": str(record.get("title", "")).strip(),
                "goal": str(record.get("goal", "")).strip(),
                "owner": str(record.get("owner", "")).strip(),
                "linked_task_id": _nullable_text(record.get("linked_task_id")),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
        )
        return {"table": "work_branches", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "set_branch_execution_state":
        created = _upsert_branch_execution_state(
            cur,
            schema=schema,
            project_id=project_id,
            branch_id=str(record["branch_id"]).strip(),
            values={
                "current_focus": str(record.get("current_focus", "")).strip(),
                "active_task_id": _nullable_text(record.get("active_task_id")),
                "next_step_text": str(record.get("next_step_text", "")).strip(),
            },
        )
        return {"table": "branch_execution_state", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "upsert_branch_task_link":
        created = _upsert_branch_simple_record(
            cur,
            schema=schema,
            table_name="branch_task_links",
            project_id=project_id,
            primary_field="branch_task_link_id",
            primary_value=str(record["branch_task_link_id"]).strip(),
            values={
                "branch_id": str(record.get("branch_id", "")).strip(),
                "task_id": str(record.get("task_id", "")).strip(),
                "relation_type": str(record.get("relation_type", "")).strip(),
            },
        )
        return {"table": "branch_task_links", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "append_branch_note":
        created = _upsert_branch_simple_record(
            cur,
            schema=schema,
            table_name="branch_notes",
            project_id=project_id,
            primary_field="branch_note_id",
            primary_value=str(record["branch_note_id"]).strip(),
            values={
                "branch_id": str(record.get("branch_id", "")).strip(),
                "kind": str(record.get("kind", "")).strip(),
                "content": str(record.get("content", "")).strip(),
                "metadata_json": Jsonb(_merge_metadata(record.get("metadata_json"), source_metadata)),
            },
            touch_updated_at=False,
        )
        return {"table": "branch_notes", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "promote_branch_merge":
        _update_work_branch_status(
            cur,
            schema=schema,
            project_id=project_id,
            branch_id=str(record["branch_id"]).strip(),
            status="merged",
            metadata_patch={"merged_at": _merge_timestamp(record), "merged_from_branch": str(record["branch_id"]).strip()},
        )
        return {"table": "work_branches", "created": 0, "updated": 1, "warnings": warnings}
    if op == "complete_backlog_item":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="backlog_items",
            project_id=project_id,
            logical_id_field="backlog_item_id",
            logical_id=str(record["backlog_item_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "status": "completed",
                "priority": str(record.get("priority", "")).strip(),
                "body": str(record.get("body", "")).strip(),
                "metadata_json": Jsonb(
                    _merge_metadata(
                        record.get("metadata_json"),
                        {
                            **source_metadata,
                            "merged_from_branch": str(record.get("branch_id", "")).strip(),
                            "merged_at": _merge_timestamp(record),
                        },
                    )
                ),
            },
        )
        return {"table": "backlog_items", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "promote_decision_from_branch_note":
        note = _fetch_branch_note(cur, schema, project_id, str(record["branch_note_id"]).strip())
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="decisions",
            project_id=project_id,
            logical_id_field="decision_id",
            logical_id=str(record["decision_id"]).strip(),
            values={
                "title": str(record.get("title", "")).strip(),
                "status": str(record.get("status", "")).strip() or "accepted",
                "decision_text": str(record.get("decision_text", "")).strip() or str(note.get("content", "")).strip(),
                "rationale": str(record.get("rationale", "")).strip(),
                "consequences": str(record.get("consequences", "")).strip(),
                "metadata_json": Jsonb(
                    _merge_metadata(
                        note.get("metadata_json"),
                        {
                            **source_metadata,
                            **_as_dict(record.get("metadata_json")),
                            "merged_from_branch": str(record.get("branch_id", "")).strip(),
                            "merged_at": _merge_timestamp(record),
                            "source_branch_note_id": str(record["branch_note_id"]).strip(),
                        },
                    )
                ),
            },
        )
        return {"table": "decisions", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "update_component_after_merge":
        created = _upsert_simple_record(
            cur,
            schema=schema,
            table_name="components",
            project_id=project_id,
            logical_id_field="component_id",
            logical_id=str(record["component_id"]).strip(),
            values={
                "name": str(record.get("name", "")).strip(),
                "status": str(record.get("status", "")).strip() or "active",
                "description": str(record.get("description", "")).strip(),
                "metadata_json": Jsonb(
                    _merge_metadata(
                        record.get("metadata_json"),
                        {
                            **source_metadata,
                            "merged_from_branch": str(record.get("branch_id", "")).strip(),
                            "merged_at": _merge_timestamp(record),
                        },
                    )
                ),
            },
        )
        return {"table": "components", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "update_project_execution_state_after_merge":
        created = _upsert_singleton(
            cur,
            schema=schema,
            table_name="project_execution_state",
            project_id=project_id,
            values={
                "current_focus": str(record.get("current_focus", "")).strip(),
                "active_task_id": str(record.get("active_task_id", "")).strip(),
                "next_step_text": str(record.get("next_step_text", "")).strip(),
                "warnings_json": Jsonb(list(record.get("warnings_json", []))),
                "snapshot_json": Jsonb(
                    _merge_metadata(
                        record.get("snapshot_json"),
                        {
                            "merged_from_branch": str(record.get("branch_id", "")).strip(),
                            "merged_at": _merge_timestamp(record),
                        },
                    )
                ),
            },
        )
        return {"table": "project_execution_state", "created": 1 if created else 0, "updated": 0 if created else 1, "warnings": warnings}
    if op == "set_work_branch_status":
        status = str(record["status"]).strip()
        patch = {"abandoned_at": _merge_timestamp(record)}
        if status == "merged":
            patch = {"merged_from_branch": str(record["branch_id"]).strip(), "merged_at": _merge_timestamp(record)}
        _update_work_branch_status(
            cur,
            schema=schema,
            project_id=project_id,
            branch_id=str(record["branch_id"]).strip(),
            status=status,
            metadata_patch=patch,
        )
        return {"table": "work_branches", "created": 0, "updated": 1, "warnings": warnings}
    raise ValueError(f"Unsupported operation: {op}")


def _upsert_project(cur: Any, *, schema: str, project_id: str, title: str, status: str, metadata: dict[str, Any]) -> bool:
    cur.execute(f'SELECT 1 FROM "{schema}"."projects" WHERE project_id = %s', (project_id,))
    exists = cur.fetchone() is not None
    cur.execute(
        f"""
        INSERT INTO "{schema}"."projects"(project_id, slug, title, status, metadata_json)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (project_id) DO UPDATE SET
            slug = EXCLUDED.slug,
            title = EXCLUDED.title,
            status = EXCLUDED.status,
            metadata_json = "{schema}"."projects".metadata_json || EXCLUDED.metadata_json,
            updated_at = NOW()
        """,
        (project_id, project_id, title, status or "active", Jsonb(metadata)),
    )
    return not exists


def _upsert_singleton(cur: Any, *, schema: str, table_name: str, project_id: str, values: dict[str, Any]) -> bool:
    cur.execute(f'SELECT 1 FROM "{schema}"."{table_name}" WHERE project_id = %s', (project_id,))
    exists = cur.fetchone() is not None
    columns = ["project_id", *values.keys()]
    placeholders = ", ".join(["%s"] * len(columns))
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in values.keys()) + ", updated_at = NOW()"
    cur.execute(
        f'INSERT INTO "{schema}"."{table_name}" ({", ".join(columns)}) VALUES ({placeholders}) '
        f"ON CONFLICT (project_id) DO UPDATE SET {assignments}",
        (project_id, *values.values()),
    )
    return not exists


def _upsert_simple_record(
    cur: Any,
    *,
    schema: str,
    table_name: str,
    project_id: str,
    logical_id_field: str,
    logical_id: str,
    values: dict[str, Any],
    touch_updated_at: bool = True,
) -> bool:
    cur.execute(
        f'SELECT 1 FROM "{schema}"."{table_name}" WHERE project_id = %s AND {logical_id_field} = %s',
        (project_id, logical_id),
    )
    exists = cur.fetchone() is not None
    columns = ["project_id", logical_id_field, *values.keys()]
    placeholders = ", ".join(["%s"] * len(columns))
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in values.keys())
    if touch_updated_at:
        assignments += ", updated_at = NOW()"
    cur.execute(
        f'INSERT INTO "{schema}"."{table_name}" ({", ".join(columns)}) VALUES ({placeholders}) '
        f"ON CONFLICT (project_id, {logical_id_field}) DO UPDATE SET {assignments}",
        (project_id, logical_id, *values.values()),
    )
    return not exists


def _upsert_branch(cur: Any, *, schema: str, project_id: str, branch_id: str, values: dict[str, Any]) -> bool:
    cur.execute(f'SELECT 1 FROM "{schema}"."work_branches" WHERE project_id = %s AND branch_id = %s', (project_id, branch_id))
    exists = cur.fetchone() is not None
    columns = ["branch_id", "project_id", *values.keys()]
    placeholders = ", ".join(["%s"] * len(columns))
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in values.keys()) + ", updated_at = NOW()"
    cur.execute(
        f'INSERT INTO "{schema}"."work_branches" ({", ".join(columns)}) VALUES ({placeholders}) '
        f"ON CONFLICT (branch_id) DO UPDATE SET {assignments}",
        (branch_id, project_id, *values.values()),
    )
    return not exists


def _upsert_branch_execution_state(cur: Any, *, schema: str, project_id: str, branch_id: str, values: dict[str, Any]) -> bool:
    cur.execute(f'SELECT 1 FROM "{schema}"."branch_execution_state" WHERE branch_id = %s', (branch_id,))
    exists = cur.fetchone() is not None
    columns = ["branch_id", "project_id", *values.keys()]
    placeholders = ", ".join(["%s"] * len(columns))
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in values.keys()) + ", updated_at = NOW()"
    cur.execute(
        f'INSERT INTO "{schema}"."branch_execution_state" ({", ".join(columns)}) VALUES ({placeholders}) '
        f"ON CONFLICT (branch_id) DO UPDATE SET {assignments}",
        (branch_id, project_id, *values.values()),
    )
    return not exists


def _upsert_branch_simple_record(
    cur: Any,
    *,
    schema: str,
    table_name: str,
    project_id: str,
    primary_field: str,
    primary_value: str,
    values: dict[str, Any],
    touch_updated_at: bool = False,
) -> bool:
    cur.execute(f'SELECT 1 FROM "{schema}"."{table_name}" WHERE {primary_field} = %s', (primary_value,))
    exists = cur.fetchone() is not None
    columns = [primary_field, "project_id", *values.keys()]
    placeholders = ", ".join(["%s"] * len(columns))
    assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in values.keys())
    if touch_updated_at:
        assignments += ", updated_at = NOW()"
    cur.execute(
        f'INSERT INTO "{schema}"."{table_name}" ({", ".join(columns)}) VALUES ({placeholders}) '
        f"ON CONFLICT ({primary_field}) DO UPDATE SET {assignments}",
        (primary_value, project_id, *values.values()),
    )
    return not exists


def _update_work_branch_status(cur: Any, *, schema: str, project_id: str, branch_id: str, status: str, metadata_patch: dict[str, Any]) -> None:
    cur.execute(
        f"""
        UPDATE "{schema}"."work_branches"
        SET status = %s,
            metadata_json = metadata_json || %s,
            updated_at = NOW()
        WHERE project_id = %s AND branch_id = %s
        """,
        (status, Jsonb(metadata_patch), project_id, branch_id),
    )


def _fetch_branch_note(cur: Any, schema: str, project_id: str, branch_note_id: str) -> dict[str, Any]:
    cur.execute(
        f'SELECT branch_note_id, branch_id, kind, content, metadata_json FROM "{schema}"."branch_notes" WHERE project_id = %s AND branch_note_id = %s',
        (project_id, branch_note_id),
    )
    row = cur.fetchone()
    return dict(row) if row is not None else {}


def _touch_affected_sections(
    cur: Any,
    schema: str,
    project_id: str,
    affected_tables: list[str],
    extra_sections: list[str] | None = None,
) -> None:
    for section_name in _affected_sections_for_tables(affected_tables, extra_sections or []):
        cur.execute(
            f"""
            INSERT INTO "{schema}"."project_sections_state"(project_id, section_name, content_hash, status, warnings_json, last_updated_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            ON CONFLICT (project_id, section_name) DO UPDATE SET
                last_updated_at = NOW()
            """,
            (project_id, section_name, "", "dirty", Jsonb([])),
        )


def _affected_sections_for_tables(affected_tables: list[str], extra_sections: list[str] | None = None) -> list[str]:
    sections: list[str] = []
    for table_name in affected_tables:
        section_name = _TABLE_TO_SECTION.get(table_name)
        if section_name and section_name not in sections:
            sections.append(section_name)
    for section_name in extra_sections or []:
        if section_name and section_name not in sections:
            sections.append(section_name)
    return sections


def _artifact_sections_from_operations(operations: list[MutationOperation]) -> list[str]:
    sections: list[str] = []
    for operation in operations:
        if operation.op != "upsert_import_artifact":
            continue
        section_name = str((operation.record or {}).get("section_name", "")).strip()
        if not section_name or section_name in sections:
            continue
        sections.append(section_name)
    return sections


def _bootstrap_projection_targets_from_operations(operations: list[MutationOperation]) -> list[str]:
    targets: list[str] = []
    for operation in operations:
        if operation.op != "upsert_import_artifact":
            continue
        record = operation.record or {}
        if str(record.get("section_name", "")).strip() != _BOOTSTRAP_PROJECTION_SECTION:
            continue
        payload = _as_dict(record.get("payload_json"))
        file_name = str(payload.get("bootstrap_file", "")).strip()
        if not file_name:
            source_ref = str(record.get("source_ref", "")).strip().replace("\\", "/")
            marker = f"/{_BOOTSTRAP_PROJECTION_SECTION}/"
            if marker in source_ref:
                file_name = source_ref.split(marker, 1)[1].strip()
        if not file_name or "/" in file_name:
            continue
        target = f"{_BOOTSTRAP_PROJECTION_SECTION}/{file_name}"
        if target not in targets:
            targets.append(target)
    return targets


def _projection_targets_for_sections(affected_sections: list[str], bootstrap_targets: list[str]) -> list[str]:
    targets: list[str] = []
    for section in affected_sections:
        file_name = _SECTION_TO_FILE.get(section)
        if file_name and file_name not in targets:
            targets.append(file_name)
    for target in bootstrap_targets:
        if target not in targets:
            targets.append(target)
    return targets


def _merge_timestamp(record: dict[str, Any]) -> str:
    value = str(record.get("merged_at", "")).strip()
    return value or datetime.now(timezone.utc).isoformat()


def _nullable_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _as_dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _merge_metadata(primary: Any, secondary: dict[str, Any] | None) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    merged.update(_as_dict(primary))
    if secondary:
        merged.update(secondary)
    return merged


def _bundle_from_dict(payload: dict[str, Any]) -> StructuredMutationBundle:
    return StructuredMutationBundle(
        project_id=str(payload.get("project_id", "")).strip(),
        target_scope=str(payload.get("target_scope", "")).strip(),  # type: ignore[arg-type]
        operations=[
            MutationOperation(
                op=str(item.get("op", "")).strip(),
                record=dict(item.get("record", {})),
            )
            for item in payload.get("operations", [])
        ],
        source_metadata=dict(payload.get("source_metadata", {})),
        idempotency_key=str(payload.get("idempotency_key", "")).strip(),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Apply a structured mutation bundle to project_memory.")
    parser.add_argument("--bundle-file", required=True, help="Path to a JSON file with StructuredMutationBundle payload.")
    parser.add_argument("--validate-only", action="store_true", help="Only validate the bundle.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = DBSettings.from_env()
    payload = json.loads(Path(args.bundle_file).read_text(encoding="utf-8"))
    bundle = _bundle_from_dict(payload)
    if args.validate_only:
        result = {"validation_errors": validate_structured_mutation_bundle(settings, bundle)}
    else:
        result = asdict(apply_structured_mutation_bundle(settings, bundle))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
