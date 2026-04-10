from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .repositories import DBConfigError, DBRepository, DBSettings, build_schema_bootstrap_sql


def build_schema_mvp_sql(schema: str) -> str:
    if not schema:
        raise DBConfigError("schema must not be empty")

    bootstrap = build_schema_bootstrap_sql(schema)
    return bootstrap + f"""
CREATE TABLE IF NOT EXISTS "{schema}"."projects" (
    project_id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "{schema}"."project_execution_state" (
    project_id TEXT PRIMARY KEY REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    current_focus TEXT NOT NULL DEFAULT '',
    active_task_id TEXT NOT NULL DEFAULT '',
    next_step_text TEXT NOT NULL DEFAULT '',
    warnings_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    snapshot_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "{schema}"."constraints" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    constraint_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, constraint_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."decisions" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    decision_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'accepted',
    decision_text TEXT NOT NULL DEFAULT '',
    rationale TEXT NOT NULL DEFAULT '',
    consequences TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, decision_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."hypotheses" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    hypothesis_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'proposed',
    body TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, hypothesis_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."backlog_items" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    backlog_item_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'proposed',
    priority TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, backlog_item_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."components" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    component_id TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    description TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, component_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."links" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    link_id TEXT NOT NULL,
    link_type TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    target_ref TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, link_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."graph_entities" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    entity_id TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, entity_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."graph_relations" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    relation_id TEXT NOT NULL,
    source_entity_id TEXT NOT NULL,
    relation_type TEXT NOT NULL DEFAULT '',
    target_entity_id TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, relation_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."project_sections_state" (
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    section_name TEXT NOT NULL,
    content_hash TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unknown',
    warnings_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_projection_at TIMESTAMPTZ,
    PRIMARY KEY(project_id, section_name)
);

CREATE TABLE IF NOT EXISTS "{schema}"."source_audits" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    audit_id TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    source_hash TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, audit_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."source_updates" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    update_id TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, update_id)
);

CREATE TABLE IF NOT EXISTS "{schema}"."projection_snapshots" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    section_name TEXT NOT NULL,
    content_hash TEXT NOT NULL DEFAULT '',
    file_path TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    rendered_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS "{schema}"."import_artifacts" (
    id BIGSERIAL PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    artifact_id TEXT NOT NULL,
    section_name TEXT NOT NULL DEFAULT '',
    artifact_kind TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    payload_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    source_ref TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unresolved',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, artifact_id)
);

CREATE INDEX IF NOT EXISTS idx_{schema}_constraints_project_id
ON "{schema}"."constraints"(project_id);

CREATE INDEX IF NOT EXISTS idx_{schema}_decisions_project_status
ON "{schema}"."decisions"(project_id, status);

CREATE INDEX IF NOT EXISTS idx_{schema}_hypotheses_project_status
ON "{schema}"."hypotheses"(project_id, status);

CREATE INDEX IF NOT EXISTS idx_{schema}_backlog_items_project_status_priority
ON "{schema}"."backlog_items"(project_id, status, priority);

CREATE INDEX IF NOT EXISTS idx_{schema}_components_project_id
ON "{schema}"."components"(project_id);

CREATE INDEX IF NOT EXISTS idx_{schema}_graph_entities_project_id
ON "{schema}"."graph_entities"(project_id);

CREATE INDEX IF NOT EXISTS idx_{schema}_graph_relations_project_id
ON "{schema}"."graph_relations"(project_id);

CREATE INDEX IF NOT EXISTS idx_{schema}_projection_snapshots_project_section
ON "{schema}"."projection_snapshots"(project_id, section_name, rendered_at DESC);

CREATE INDEX IF NOT EXISTS idx_{schema}_import_artifacts_project_section
ON "{schema}"."import_artifacts"(project_id, section_name, status);

INSERT INTO "{schema}"."schema_migrations"(version, description)
VALUES ('0002_schema_mvp', 'Canonical schema MVP')
ON CONFLICT (version) DO NOTHING;
"""


def build_branch_schema_extension_sql(schema: str) -> str:
    if not schema:
        raise DBConfigError("schema must not be empty")

    return f"""
CREATE TABLE IF NOT EXISTS "{schema}"."work_branches" (
    branch_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    git_branch_name TEXT NOT NULL,
    base_ref TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    title TEXT NOT NULL DEFAULT '',
    goal TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT '',
    linked_task_id TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(project_id, branch_id),
    UNIQUE(project_id, git_branch_name),
    CHECK (status IN ('active', 'paused', 'ready_for_merge', 'merged', 'abandoned'))
);

CREATE TABLE IF NOT EXISTS "{schema}"."branch_task_links" (
    branch_task_link_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    relation_type TEXT NOT NULL DEFAULT 'implements',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(branch_id, task_id, relation_type),
    CHECK (relation_type IN ('implements', 'investigates', 'blocks', 'partial_for'))
);

CREATE TABLE IF NOT EXISTS "{schema}"."branch_notes" (
    branch_note_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'summary',
    content TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{{}}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (kind IN ('summary', 'progress', 'risk', 'decision_proposal', 'test_result', 'merge_note'))
);

CREATE TABLE IF NOT EXISTS "{schema}"."branch_execution_state" (
    branch_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES "{schema}"."projects"(project_id) ON DELETE CASCADE,
    current_focus TEXT NOT NULL DEFAULT '',
    active_task_id TEXT,
    next_step_text TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_{schema}_work_branches_project_status
ON "{schema}"."work_branches"(project_id, status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_{schema}_branch_task_links_project_branch
ON "{schema}"."branch_task_links"(project_id, branch_id);

CREATE INDEX IF NOT EXISTS idx_{schema}_branch_notes_project_branch_kind
ON "{schema}"."branch_notes"(project_id, branch_id, kind, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_{schema}_branch_execution_state_project_id
ON "{schema}"."branch_execution_state"(project_id);

ALTER TABLE "{schema}"."work_branches"
ALTER COLUMN linked_task_id DROP NOT NULL;

ALTER TABLE "{schema}"."work_branches"
ALTER COLUMN linked_task_id DROP DEFAULT;

ALTER TABLE "{schema}"."branch_execution_state"
ALTER COLUMN active_task_id DROP NOT NULL;

ALTER TABLE "{schema}"."branch_execution_state"
ALTER COLUMN active_task_id DROP DEFAULT;

ALTER TABLE "{schema}"."work_branches"
DROP CONSTRAINT IF EXISTS "{schema}_work_branches_project_branch_key";

ALTER TABLE "{schema}"."work_branches"
ADD CONSTRAINT "{schema}_work_branches_project_branch_key"
UNIQUE (project_id, branch_id);

ALTER TABLE "{schema}"."branch_task_links"
DROP CONSTRAINT IF EXISTS "{schema}_branch_task_links_branch_fk";

ALTER TABLE "{schema}"."branch_task_links"
ADD CONSTRAINT "{schema}_branch_task_links_branch_fk"
FOREIGN KEY (project_id, branch_id)
REFERENCES "{schema}"."work_branches"(project_id, branch_id)
ON DELETE CASCADE;

ALTER TABLE "{schema}"."branch_task_links"
DROP CONSTRAINT IF EXISTS "{schema}_branch_task_links_task_fk";

ALTER TABLE "{schema}"."branch_task_links"
ADD CONSTRAINT "{schema}_branch_task_links_task_fk"
FOREIGN KEY (project_id, task_id)
REFERENCES "{schema}"."backlog_items"(project_id, backlog_item_id)
ON DELETE CASCADE;

ALTER TABLE "{schema}"."branch_notes"
DROP CONSTRAINT IF EXISTS "{schema}_branch_notes_branch_fk";

ALTER TABLE "{schema}"."branch_notes"
ADD CONSTRAINT "{schema}_branch_notes_branch_fk"
FOREIGN KEY (project_id, branch_id)
REFERENCES "{schema}"."work_branches"(project_id, branch_id)
ON DELETE CASCADE;

ALTER TABLE "{schema}"."branch_execution_state"
DROP CONSTRAINT IF EXISTS "{schema}_branch_execution_state_branch_fk";

ALTER TABLE "{schema}"."branch_execution_state"
ADD CONSTRAINT "{schema}_branch_execution_state_branch_fk"
FOREIGN KEY (project_id, branch_id)
REFERENCES "{schema}"."work_branches"(project_id, branch_id)
ON DELETE CASCADE;

ALTER TABLE "{schema}"."branch_execution_state"
DROP CONSTRAINT IF EXISTS "{schema}_branch_execution_state_task_fk";

ALTER TABLE "{schema}"."branch_execution_state"
ADD CONSTRAINT "{schema}_branch_execution_state_task_fk"
FOREIGN KEY (project_id, active_task_id)
REFERENCES "{schema}"."backlog_items"(project_id, backlog_item_id)
ON DELETE SET NULL;

ALTER TABLE "{schema}"."work_branches"
DROP CONSTRAINT IF EXISTS "{schema}_work_branches_linked_task_fk";

ALTER TABLE "{schema}"."work_branches"
ADD CONSTRAINT "{schema}_work_branches_linked_task_fk"
FOREIGN KEY (project_id, linked_task_id)
REFERENCES "{schema}"."backlog_items"(project_id, backlog_item_id)
ON DELETE SET NULL;

INSERT INTO "{schema}"."schema_migrations"(version, description)
VALUES ('0003_branch_schema_v1', 'Branch working-state schema v1')
ON CONFLICT (version) DO NOTHING;
"""


def build_schema_cleanup_v2_sql(schema: str) -> str:
    if not schema:
        raise DBConfigError("schema must not be empty")

    return f"""
ALTER TABLE "{schema}"."project_sections_state"
DROP COLUMN IF EXISTS last_lightrag_sync_at;

INSERT INTO "{schema}"."schema_migrations"(version, description)
VALUES ('0004_drop_legacy_graph_sync', 'Drop legacy graph-sync columns and contracts')
ON CONFLICT (version) DO NOTHING;
"""


def apply_schema_mvp(settings: DBSettings) -> dict[str, Any]:
    sql = build_schema_mvp_sql(settings.schema)
    repository = DBRepository(settings)
    repository.execute_script(sql)
    return {
        "status": "ok",
        "schema": settings.schema,
        "migration_version": "0002_schema_mvp",
    }


def apply_branch_schema_extension(settings: DBSettings) -> dict[str, Any]:
    repository = DBRepository(settings)
    existing = repository.fetch_one(
        f'SELECT version FROM "{settings.schema}"."schema_migrations" WHERE version = %s',
        ("0003_branch_schema_v1",),
    )
    if existing is not None:
        cleanup = apply_schema_cleanup_v2(settings)
        return {
            "status": "ok",
            "schema": settings.schema,
            "migration_version": "0003_branch_schema_v1",
            "cleanup_migration": cleanup["migration_version"],
        }
    repository.execute_script(build_branch_schema_extension_sql(settings.schema))
    cleanup = apply_schema_cleanup_v2(settings)
    return {
        "status": "ok",
        "schema": settings.schema,
        "migration_version": "0003_branch_schema_v1",
        "cleanup_migration": cleanup["migration_version"],
    }


def apply_schema_cleanup_v2(settings: DBSettings) -> dict[str, Any]:
    repository = DBRepository(settings)
    existing = repository.fetch_one(
        f'SELECT version FROM "{settings.schema}"."schema_migrations" WHERE version = %s',
        ("0004_drop_legacy_graph_sync",),
    )
    if existing is not None:
        return {
            "status": "ok",
            "schema": settings.schema,
            "migration_version": "0004_drop_legacy_graph_sync",
        }
    repository.execute_script(build_schema_cleanup_v2_sql(settings.schema))
    return {
        "status": "ok",
        "schema": settings.schema,
        "migration_version": "0004_drop_legacy_graph_sync",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Apply KnowledgeHelper DB schema MVP.")
    parser.add_argument(
        "--branch-extension",
        action="store_true",
        help="Apply the branch working-state schema extension after the canonical MVP schema.",
    )
    parser.add_argument(
        "--health-after",
        action="store_true",
        help="Emit a small post-apply verification summary.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = DBSettings.from_env()
    result = apply_schema_mvp(settings)

    if args.branch_extension:
        result["branch_extension"] = apply_branch_schema_extension(settings)
        result["cleanup_v2"] = apply_schema_cleanup_v2(settings)

    if args.health_after:
        repository = DBRepository(settings)
        result["health"] = repository.fetch_one(
            "SELECT current_database() AS database_name, current_schema() AS current_schema"
        )

    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
