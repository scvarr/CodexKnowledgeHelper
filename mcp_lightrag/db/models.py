from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ProjectStateRecord:
    project_id: str
    status: str
    current_focus: str
    active_task_id: str
    next_step_text: str
    warnings: list[str] = field(default_factory=list)
    last_sync_state: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ConstraintRecord:
    project_id: str
    constraint_id: str
    title: str
    body: str
    status: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SectionStateRecord:
    project_id: str
    section_name: str
    content_hash: str
    status: str
    warnings: list[str] = field(default_factory=list)
    file_path: str = ""
    actual_hash: str = ""
    last_updated_at: str = ""
    last_projection_at: str = ""
    last_lightrag_sync_at: str = ""


@dataclass(frozen=True)
class ProjectionValidationResult:
    project_id: str
    status: str
    issues: list[str] = field(default_factory=list)
    section_states: list[SectionStateRecord] = field(default_factory=list)


@dataclass(frozen=True)
class SourceRefRecord:
    project_id: str
    section_name: str
    source_ref: str
    source_kind: str
    metadata: dict[str, Any] = field(default_factory=dict)


MutationScope = Literal["canonical", "branch", "merge_outcome"]


@dataclass(frozen=True)
class MutationOperation:
    op: str
    record: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StructuredMutationBundle:
    project_id: str
    target_scope: MutationScope
    operations: list[MutationOperation] = field(default_factory=list)
    source_metadata: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str = ""


@dataclass(frozen=True)
class MutationApplyResult:
    project_id: str
    target_scope: str
    applied: bool
    affected_tables: list[str] = field(default_factory=list)
    affected_sections: list[str] = field(default_factory=list)
    projection_targets: list[str] = field(default_factory=list)
    lightrag_sync_targets: list[str] = field(default_factory=list)
    created_counts: dict[str, int] = field(default_factory=dict)
    updated_counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    validation_errors: list[str] = field(default_factory=list)
