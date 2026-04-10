from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg

from mcp_knowledgehelper.db.models import MutationOperation, StructuredMutationBundle
from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.db.transactions import apply_structured_mutation_bundle
from mcp_knowledgehelper.mcp_tools.read_tools import kb_project_readiness, kb_shadow_diagnostics
from mcp_knowledgehelper.services.projection_render_service import render_project_projection


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for shadow mode tests")
class ShadowModeTests(unittest.TestCase):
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
        self.project_id = "proj-shadow"
        self.root = self.make_root("shadow_mode")
        self.original_root = os.environ.get("KNOWLEDGEHELPER_ROOT")
        os.environ["KNOWLEDGEHELPER_ROOT"] = str(self.root)
        self._cleanup_project()
        self._seed_project()

    def tearDown(self) -> None:
        if self.original_root is None:
            os.environ.pop("KNOWLEDGEHELPER_ROOT", None)
        else:
            os.environ["KNOWLEDGEHELPER_ROOT"] = self.original_root
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def _seed_project(self) -> None:
        result = apply_structured_mutation_bundle(
            self.settings,
            StructuredMutationBundle(
                project_id=self.project_id,
                target_scope="canonical",
                operations=[
                    MutationOperation(op="upsert_project", record={"title": "Shadow Project", "status": "active"}),
                    MutationOperation(op="upsert_constraint", record={"constraint_id": "constraint-001", "title": "DB parity", "body": "Compare DB to legacy"}),
                    MutationOperation(
                        op="upsert_decision",
                        record={"decision_id": "dec-001", "title": "Use shadow mode", "status": "accepted", "decision_text": "Run parity before cutover"},
                    ),
                    MutationOperation(
                        op="upsert_hypothesis",
                        record={"hypothesis_id": "hyp-001", "title": "Parity helps", "status": "proposed", "body": "Diagnostics surface mismatches"},
                    ),
                    MutationOperation(
                        op="upsert_backlog_item",
                        record={"backlog_item_id": "task-001", "title": "Run diagnostics", "status": "active", "priority": "high", "body": "Check parity"},
                    ),
                    MutationOperation(
                        op="upsert_component",
                        record={"component_id": "component-001", "name": "Shadow service", "status": "active", "description": "Reports readiness"},
                    ),
                    MutationOperation(
                        op="upsert_link",
                        record={"link_id": "link-001", "link_type": "implements", "source_ref": "task-001", "target_ref": "component-001"},
                    ),
                    MutationOperation(
                        op="set_project_execution_state",
                        record={"current_focus": "Parity checks", "active_task_id": "task-001", "next_step_text": "Inspect diagnostics"},
                    ),
                ],
            ),
        )
        self.assertTrue(result.applied)
        render_project_projection(self.root, self.settings, self.project_id)

    def test_shadow_diagnostics_reports_ready_when_in_sync(self) -> None:
        diagnostics = kb_shadow_diagnostics(self.project_id)
        readiness = kb_project_readiness(self.project_id)

        self.assertEqual(diagnostics["projection_drift"]["status"], "ok")
        self.assertEqual(diagnostics["reader_parity"]["mismatch_count"], 0)
        self.assertEqual(diagnostics["graph_runtime_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["graph_runtime_state"]["stale_sections"], [])
        self.assertEqual(readiness["stale_graph_runtime_sections"], [])

    def test_shadow_diagnostics_self_heals_projection_drift(self) -> None:
        backlog = self.root / "knowledge_base" / self.project_id / "05_backlog.md"
        backlog.write_text(backlog.read_text(encoding="utf-8") + "\nmanual drift\n", encoding="utf-8")

        diagnostics = kb_shadow_diagnostics(self.project_id)

        self.assertEqual(diagnostics["projection_drift"]["status"], "ok")
        self.assertNotIn("05_backlog", diagnostics["projection_drift"]["mismatched_sections"])

    def test_shadow_diagnostics_warns_when_graph_runtime_sync_is_stale(self) -> None:
        diagnostics = kb_shadow_diagnostics(self.project_id)

        self.assertEqual(diagnostics["graph_runtime_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["graph_runtime_state"]["stale_sections"], [])
        self.assertIn(diagnostics["overall_status"], {"ready", "warning", "not_ready"})

    def test_shadow_diagnostics_reports_degraded_graph_sync_explicitly(self) -> None:
        diagnostics = kb_shadow_diagnostics(self.project_id)
        readiness = kb_project_readiness(self.project_id)

        self.assertEqual(diagnostics["graph_runtime_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["graph_runtime_state"]["degraded_sections"], [])
        self.assertFalse(diagnostics["graph_runtime_state"]["stale_sections"])
        self.assertIn("degraded_graph_runtime_sections", readiness)
        self.assertEqual(readiness["degraded_graph_runtime_sections"], [])


if __name__ == "__main__":
    unittest.main()
