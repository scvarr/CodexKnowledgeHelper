from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg
from psycopg.types.json import Jsonb

from mcp_knowledgehelper.db.models import MutationOperation, StructuredMutationBundle
from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.db.transactions import apply_structured_mutation_bundle
from mcp_knowledgehelper.mcp_tools.read_tools import (
    kb_bootstrap_projection,
    kb_get_active_tasks,
    kb_get_branch_bootstrap,
    kb_get_branch_notes,
    kb_get_branch_state,
    kb_get_branch_tasks,
    kb_get_components,
    kb_get_constraints,
    kb_get_decisions,
    kb_get_graph_projection,
    kb_get_hypotheses,
    kb_get_links,
    kb_get_next_steps,
    kb_get_project_overview,
    kb_get_project_state,
    kb_get_source_refs,
    kb_list_work_branches,
    kb_project_status,
)
from mcp_knowledgehelper.services.projection_render_service import render_project_projection


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for DB reader tests")
class DBReadersIntegrationTests(unittest.TestCase):
    def make_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def setUp(self) -> None:
        self.settings = DBSettings.from_env()
        apply_schema_mvp(self.settings)
        apply_branch_schema_extension(self.settings)
        self.project_id = "proj-readers"
        self.branch_id = "branch-001"
        self._cleanup_project()
        self.root = self.make_root("db_readers")
        self._seed_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def _seed_project(self) -> None:
        canonical_result = apply_structured_mutation_bundle(
            self.settings,
            StructuredMutationBundle(
                project_id=self.project_id,
                target_scope="canonical",
                operations=[
                    MutationOperation(op="upsert_project", record={"title": "Reader Project", "status": "active"}),
                    MutationOperation(op="upsert_constraint", record={"constraint_id": "constraint-001", "title": "DB truth", "body": "Use DB readers."}),
                    MutationOperation(
                        op="upsert_backlog_item",
                        record={"backlog_item_id": "task-001", "title": "Active task", "status": "active", "priority": "high", "body": "Ship readers"},
                    ),
                    MutationOperation(
                        op="upsert_backlog_item",
                        record={"backlog_item_id": "task-002", "title": "Proposed task", "status": "proposed", "priority": "low", "body": "Future work"},
                    ),
                    MutationOperation(
                        op="upsert_decision",
                        record={"decision_id": "dec-001", "title": "Use DB", "status": "accepted", "decision_text": "DB is source of truth"},
                    ),
                    MutationOperation(
                        op="upsert_decision",
                        record={"decision_id": "dec-002", "title": "Pending", "status": "proposed", "decision_text": "Pending branch merge"},
                    ),
                    MutationOperation(
                        op="upsert_hypothesis",
                        record={"hypothesis_id": "hyp-001", "title": "Readers first", "status": "proposed", "body": "Deterministic readers unblock rollout"},
                    ),
                    MutationOperation(
                        op="upsert_component",
                        record={"component_id": "component-001", "name": "Reader Service", "status": "active", "description": "Aggregates DB readers"},
                    ),
                    MutationOperation(
                        op="upsert_link",
                        record={"link_id": "link-001", "link_type": "implements", "source_ref": "task-001", "target_ref": "component-001"},
                    ),
                    MutationOperation(op="upsert_graph_entity", record={"entity_id": "entity-001", "entity_type": "task", "display_name": "Active task"}),
                    MutationOperation(op="upsert_graph_entity", record={"entity_id": "entity-002", "entity_type": "component", "display_name": "Reader Service"}),
                    MutationOperation(
                        op="upsert_graph_relation",
                        record={"relation_id": "relation-001", "source_entity_id": "entity-001", "relation_type": "implements", "target_entity_id": "entity-002"},
                    ),
                    MutationOperation(
                        op="set_project_execution_state",
                        record={"current_focus": "Reader rollout", "active_task_id": "task-001", "next_step_text": "Expose MCP readers"},
                    ),
                    MutationOperation(
                        op="upsert_import_artifact",
                        record={
                            "artifact_id": "artifact-001",
                            "section_name": "03_decisions",
                            "artifact_kind": "legacy_note",
                            "raw_text": "Imported from FILE blocks",
                            "source_ref": "source/proj-readers/20260408-120000.md",
                        },
                    ),
                    MutationOperation(
                        op="append_source_audit",
                        record={
                            "audit_id": "audit-001",
                            "source_kind": "capture_bundle",
                            "source_ref": "source/proj-readers/20260408-120000.md",
                            "raw_text": "# FILE: 00_project.md",
                        },
                    ),
                ],
            ),
        )
        self.assertTrue(canonical_result.applied)

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        f"""
                        INSERT INTO "{self.settings.schema}"."source_updates"(project_id, update_id, source_kind, source_ref, raw_text, metadata_json)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            self.project_id,
                            "update-001",
                            "update_bundle",
                            "source_updates/proj-readers/20260408-121500.md",
                            "# FILE: 05_backlog.md",
                            Jsonb({}),
                        ),
                    )

        branch_result = apply_structured_mutation_bundle(
            self.settings,
            StructuredMutationBundle(
                project_id=self.project_id,
                target_scope="branch",
                operations=[
                    MutationOperation(
                        op="upsert_work_branch",
                        record={
                            "branch_id": self.branch_id,
                            "git_branch_name": "feature/readers",
                            "linked_task_id": "task-001",
                            "title": "Reader work",
                            "goal": "Finish exact readers",
                        },
                    ),
                    MutationOperation(
                        op="set_branch_execution_state",
                        record={
                            "branch_id": self.branch_id,
                            "active_task_id": "task-001",
                            "current_focus": "Branch bootstrap",
                            "next_step_text": "Write branch tests",
                        },
                    ),
                    MutationOperation(
                        op="upsert_branch_task_link",
                        record={
                            "branch_task_link_id": "btl-001",
                            "branch_id": self.branch_id,
                            "task_id": "task-001",
                            "relation_type": "implements",
                        },
                    ),
                    MutationOperation(
                        op="append_branch_note",
                        record={
                            "branch_note_id": "note-001",
                            "branch_id": self.branch_id,
                            "kind": "progress",
                            "content": "Reader API in progress",
                        },
                    ),
                ],
            ),
        )
        self.assertTrue(branch_result.applied)
        render_project_projection(self.root, self.settings, self.project_id)

    def test_canonical_reader_tools_return_db_backed_payloads(self) -> None:
        state = kb_get_project_state(self.project_id)
        self.assertTrue(state["exists"])
        self.assertEqual(state["active_task_id"], "task-001")
        self.assertEqual(state["next_step_text"], "Expose MCP readers")

        overview = kb_get_project_overview(self.project_id)
        self.assertEqual(overview["current_focus"], "Reader rollout")
        self.assertTrue(overview["sections"])

        constraints = kb_get_constraints(self.project_id)
        self.assertEqual(constraints[0]["constraint_id"], "constraint-001")

        active_tasks = kb_get_active_tasks(self.project_id, limit=5)
        self.assertEqual([item["backlog_item_id"] for item in active_tasks], ["task-001"])

        accepted_decisions = kb_get_decisions(self.project_id)
        self.assertEqual([item["decision_id"] for item in accepted_decisions], ["dec-001"])
        all_decisions = kb_get_decisions(self.project_id, status="all")
        self.assertEqual(len(all_decisions), 2)

        hypotheses = kb_get_hypotheses(self.project_id, status="all")
        self.assertEqual(hypotheses[0]["hypothesis_id"], "hyp-001")

        components = kb_get_components(self.project_id)
        self.assertEqual(components[0]["component_id"], "component-001")

        links = kb_get_links(self.project_id)
        self.assertEqual(links[0]["link_id"], "link-001")

        next_steps = kb_get_next_steps(self.project_id)
        self.assertEqual(next_steps["next_step_text"], "Expose MCP readers")

        source_refs = kb_get_source_refs(self.project_id, section="03_decisions")
        self.assertEqual(source_refs["import_artifacts"][0]["section_name"], "03_decisions")
        self.assertEqual(source_refs["source_audits"][0]["source_ref"], "source/proj-readers/20260408-120000.md")
        self.assertEqual(source_refs["source_updates"][0]["source_ref"], "source_updates/proj-readers/20260408-121500.md")

        graph = kb_get_graph_projection(self.project_id)
        self.assertEqual(graph["entities"][0]["entity_id"], "entity-001")
        self.assertEqual(graph["relations"][0]["relation_id"], "relation-001")

    def test_branch_tools_and_db_backed_status_bootstrap_work(self) -> None:
        branches = kb_list_work_branches(self.project_id, status="active")
        self.assertEqual(branches[0]["branch_id"], self.branch_id)

        branch_state = kb_get_branch_state(self.project_id, self.branch_id)
        self.assertTrue(branch_state["exists"])
        self.assertEqual(branch_state["current_focus"], "Branch bootstrap")

        branch_notes = kb_get_branch_notes(self.project_id, self.branch_id, kind="progress")
        self.assertEqual(branch_notes[0]["kind"], "progress")

        branch_tasks = kb_get_branch_tasks(self.project_id, self.branch_id)
        self.assertEqual(branch_tasks[0]["task_id"], "task-001")
        self.assertEqual(branch_tasks[0]["title"], "Active task")

        branch_bootstrap = kb_get_branch_bootstrap(self.project_id, self.branch_id)
        self.assertEqual(branch_bootstrap["canonical"]["project_state"]["active_task_id"], "task-001")
        self.assertEqual(branch_bootstrap["branch"]["state"]["branch_id"], self.branch_id)
        self.assertEqual(branch_bootstrap["branch"]["notes"][0]["kind"], "progress")

        status = kb_project_status(self.project_id)
        self.assertTrue(status.canonical_exists)
        self.assertTrue(status.sections)
        self.assertEqual(status.latest_source_audits[0], "source/proj-readers/20260408-120000.md")
        self.assertEqual(status.latest_update_audits[0], "source_updates/proj-readers/20260408-121500.md")

        bootstrap = kb_bootstrap_projection(self.project_id)
        self.assertTrue(bootstrap["project_exists"])
        self.assertEqual(bootstrap["active_task"], "task-001")
        self.assertEqual(bootstrap["current_focus"], "Reader rollout")
        self.assertEqual(bootstrap["next_step"], "Expose MCP readers")
        self.assertEqual(bootstrap["accepted_decisions"][0]["decision_id"], "dec-001")


if __name__ == "__main__":
    unittest.main()
