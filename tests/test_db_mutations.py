from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

from mcp_knowledgehelper.db.models import MutationOperation, StructuredMutationBundle
from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.db.transactions import apply_structured_mutation_bundle, validate_structured_mutation_bundle
from mcp_knowledgehelper.services.projection_render_service import render_project_projection


class DBMutationsValidationUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = DBSettings(
            dsn="postgresql://example",
            schema="project_memory",
            write_mode="db_primary",
            projection_mode="generated_only",
            read_policy="exact_first",
            connect_timeout_seconds=10,
        )

    def test_validation_rejects_missing_project_id(self) -> None:
        bundle = StructuredMutationBundle(project_id="", target_scope="canonical", operations=[MutationOperation(op="upsert_project", record={})])
        errors = validate_structured_mutation_bundle(self.settings, bundle)
        self.assertTrue(errors)


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for DB mutation tests")
class DBMutationsIntegrationTests(unittest.TestCase):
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
        self.project_id = "proj-mutations"
        self._cleanup_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def test_canonical_branch_and_merge_scopes(self) -> None:
        canonical_bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="canonical",
            operations=[
                MutationOperation(op="upsert_project", record={"title": "Mutation Project", "status": "active"}),
                MutationOperation(
                    op="upsert_backlog_item",
                    record={"backlog_item_id": "task-001", "title": "Task", "status": "active", "priority": "high", "body": "Do work"},
                ),
                MutationOperation(
                    op="upsert_decision",
                    record={"decision_id": "dec-001", "title": "Use DB mutations", "status": "accepted", "decision_text": "Write via DB."},
                ),
                MutationOperation(
                    op="set_project_execution_state",
                    record={"current_focus": "Initial setup", "active_task_id": "task-001", "next_step_text": "Continue"},
                ),
            ],
        )
        canonical_result = apply_structured_mutation_bundle(self.settings, canonical_bundle)
        self.assertTrue(canonical_result.applied)
        self.assertIn("03_decisions", canonical_result.affected_sections)
        self.assertIn("03_decisions.md", canonical_result.projection_targets)

        branch_bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="branch",
            operations=[
                MutationOperation(
                    op="upsert_work_branch",
                    record={"branch_id": "branch-001", "git_branch_name": "feature/task-001", "linked_task_id": "task-001", "title": "Task 001"},
                ),
                MutationOperation(
                    op="append_branch_note",
                    record={"branch_note_id": "note-001", "branch_id": "branch-001", "kind": "decision_proposal", "content": "Promote cached lookup"},
                ),
                MutationOperation(
                    op="set_branch_execution_state",
                    record={"branch_id": "branch-001", "active_task_id": "task-001", "current_focus": "Branch work", "next_step_text": "Prepare merge"},
                ),
            ],
        )
        branch_result = apply_structured_mutation_bundle(self.settings, branch_bundle)
        self.assertTrue(branch_result.applied)
        self.assertEqual(branch_result.projection_targets, [])
        self.assertEqual(branch_result.projection_sync_targets, [])

        invalid_merge = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="merge_outcome",
            operations=[
                MutationOperation(
                    op="promote_decision_from_branch_note",
                    record={"branch_id": "branch-001", "branch_note_id": "missing-note", "decision_id": "dec-merge"},
                )
            ],
        )
        invalid_result = apply_structured_mutation_bundle(self.settings, invalid_merge)
        self.assertFalse(invalid_result.applied)
        self.assertTrue(invalid_result.validation_errors)

        merge_bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="merge_outcome",
            operations=[
                MutationOperation(op="promote_branch_merge", record={"branch_id": "branch-001"}),
                MutationOperation(
                    op="promote_decision_from_branch_note",
                    record={"branch_id": "branch-001", "branch_note_id": "note-001", "decision_id": "dec-002", "title": "Promoted decision"},
                ),
                MutationOperation(
                    op="complete_backlog_item",
                    record={"branch_id": "branch-001", "backlog_item_id": "task-001", "title": "Task", "priority": "high", "body": "Done"},
                ),
                MutationOperation(
                    op="update_project_execution_state_after_merge",
                    record={"branch_id": "branch-001", "current_focus": "Merged", "next_step_text": "Next task"},
                ),
                MutationOperation(op="set_work_branch_status", record={"branch_id": "branch-001", "status": "merged"}),
            ],
        )
        merge_result = apply_structured_mutation_bundle(self.settings, merge_bundle)
        self.assertTrue(merge_result.applied)
        self.assertIn("05_backlog.md", merge_result.projection_targets)
        self.assertIn("03_decisions.md", merge_result.projection_targets)

        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT status FROM "{self.settings.schema}"."backlog_items" WHERE project_id = %s AND backlog_item_id = %s',
                    (self.project_id, "task-001"),
                )
                backlog_status = cur.fetchone()[0]
                cur.execute(
                    f'SELECT status FROM "{self.settings.schema}"."work_branches" WHERE project_id = %s AND branch_id = %s',
                    (self.project_id, "branch-001"),
                )
                branch_status = cur.fetchone()[0]
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."decisions" WHERE project_id = %s AND decision_id = %s',
                    (self.project_id, "dec-002"),
                )
                promoted_decisions = cur.fetchone()[0]
                cur.execute(
                    f'SELECT current_focus FROM "{self.settings.schema}"."project_execution_state" WHERE project_id = %s',
                    (self.project_id,),
                )
                current_focus = cur.fetchone()[0]
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."branch_notes" WHERE project_id = %s',
                    (self.project_id,),
                )
                branch_notes_count = cur.fetchone()[0]

        self.assertEqual(backlog_status, "completed")
        self.assertEqual(branch_status, "merged")
        self.assertEqual(promoted_decisions, 1)
        self.assertEqual(current_focus, "Merged")
        self.assertEqual(branch_notes_count, 1)

    def test_branch_link_validation_rejects_cross_project_task_and_canonical_validation_is_atomic(self) -> None:
        canonical_bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="canonical",
            operations=[MutationOperation(op="upsert_project", record={"title": "Mutation Project"})],
        )
        apply_structured_mutation_bundle(self.settings, canonical_bundle)

        branch_bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="branch",
            operations=[
                MutationOperation(op="upsert_work_branch", record={"branch_id": "branch-002", "git_branch_name": "feature/invalid"}),
                MutationOperation(
                    op="upsert_branch_task_link",
                    record={"branch_task_link_id": "btl-001", "branch_id": "branch-002", "task_id": "missing-task", "relation_type": "implements"},
                ),
            ],
        )
        result = apply_structured_mutation_bundle(self.settings, branch_bundle)
        self.assertFalse(result.applied)

        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."work_branches" WHERE project_id = %s AND branch_id = %s',
                    (self.project_id, "branch-002"),
                )
                count = cur.fetchone()[0]
        self.assertEqual(count, 0)

    def test_repeated_canonical_apply_does_not_duplicate_records_and_drives_projection_sections(self) -> None:
        bundle = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="canonical",
            operations=[
                MutationOperation(op="upsert_project", record={"title": "Projection Project"}),
                MutationOperation(
                    op="upsert_backlog_item",
                    record={"backlog_item_id": "task-001", "title": "Task", "status": "active", "priority": "high"},
                ),
                MutationOperation(
                    op="upsert_decision",
                    record={"decision_id": "dec-001", "title": "Decision", "status": "accepted", "decision_text": "Use deterministic writes"},
                ),
            ],
        )
        first = apply_structured_mutation_bundle(self.settings, bundle)
        second = apply_structured_mutation_bundle(self.settings, bundle)
        self.assertTrue(first.applied)
        self.assertTrue(second.applied)

        root = self.make_root("db_mutation_projection")
        render_project_projection(root, self.settings, self.project_id)

        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."decisions" WHERE project_id = %s AND decision_id = %s',
                    (self.project_id, "dec-001"),
                )
                decisions = cur.fetchone()[0]
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."backlog_items" WHERE project_id = %s AND backlog_item_id = %s',
                    (self.project_id, "task-001"),
                )
                backlog = cur.fetchone()[0]
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."project_sections_state" WHERE project_id = %s AND section_name IN (%s, %s)',
                    (self.project_id, "03_decisions", "05_backlog"),
                )
                touched_sections = cur.fetchone()[0]

        self.assertEqual(decisions, 1)
        self.assertEqual(backlog, 1)
        self.assertGreaterEqual(touched_sections, 2)


if __name__ == "__main__":
    unittest.main()
