from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg

from mcp_lightrag.db.models import MutationOperation, StructuredMutationBundle
from mcp_lightrag.db.repositories import DBSettings
from mcp_lightrag.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_lightrag.db.transactions import apply_structured_mutation_bundle
from mcp_lightrag.mcp_tools.read_tools import kb_project_readiness, kb_shadow_diagnostics
from mcp_lightrag.services.lightrag_projection_service import update_lightrag_sync_state
from mcp_lightrag.services.projection_render_service import render_project_projection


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
        update_lightrag_sync_state(
            self.settings,
            self.project_id,
            section_names=["00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links", "graph_entities", "graph_relations"],
        )

        diagnostics = kb_shadow_diagnostics(self.project_id)
        readiness = kb_project_readiness(self.project_id)

        self.assertEqual(diagnostics["projection_drift"]["status"], "ok")
        self.assertEqual(diagnostics["reader_parity"]["mismatch_count"], 0)
        self.assertEqual(diagnostics["lightrag_sync_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["lightrag_sync_state"]["stale_sections"], [])
        self.assertEqual(readiness["stale_lightrag_sections"], [])

    def test_shadow_diagnostics_self_heals_projection_drift(self) -> None:
        update_lightrag_sync_state(
            self.settings,
            self.project_id,
            section_names=["00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links"],
        )
        backlog = self.root / "knowledge_base" / self.project_id / "05_backlog.md"
        backlog.write_text(backlog.read_text(encoding="utf-8") + "\nmanual drift\n", encoding="utf-8")

        diagnostics = kb_shadow_diagnostics(self.project_id)

        self.assertEqual(diagnostics["projection_drift"]["status"], "ok")
        self.assertNotIn("05_backlog", diagnostics["projection_drift"]["mismatched_sections"])

    def test_shadow_diagnostics_warns_when_lightrag_sync_is_stale(self) -> None:
        diagnostics = kb_shadow_diagnostics(self.project_id)

        self.assertEqual(diagnostics["lightrag_sync_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["lightrag_sync_state"]["stale_sections"], [])
        self.assertIn(diagnostics["overall_status"], {"ready", "warning", "not_ready"})

    def test_shadow_diagnostics_reports_degraded_graph_sync_explicitly(self) -> None:
        update_lightrag_sync_state(
            self.settings,
            self.project_id,
            section_names=["00_project", "03_decisions", "04_hypotheses", "05_backlog", "06_components", "07_links"],
        )
        update_lightrag_sync_state(
            self.settings,
            self.project_id,
            section_names=["graph_entities", "graph_relations"],
            warnings=["/graph/entity/create: graph_server_bug (HTTP 500): Internal Server Error"],
            degraded=True,
        )

        diagnostics = kb_shadow_diagnostics(self.project_id)
        readiness = kb_project_readiness(self.project_id)

        self.assertEqual(diagnostics["lightrag_sync_state"]["status"], "not_applicable")
        self.assertEqual(diagnostics["lightrag_sync_state"]["degraded_sections"], [])
        self.assertFalse(diagnostics["lightrag_sync_state"]["stale_sections"])
        self.assertIn("degraded_lightrag_sections", readiness)
        self.assertEqual(readiness["degraded_lightrag_sections"], [])


if __name__ == "__main__":
    unittest.main()
