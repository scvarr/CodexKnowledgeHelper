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
from mcp_lightrag.services import lightrag_sync_service as sync_module
from mcp_lightrag.services.lightrag_projection_service import build_db_graph_projection


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for LightRAG sync tests")
class LightRAGSyncServiceTests(unittest.TestCase):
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
        self.project_id = "proj-sync"
        self.root = self.make_root("lightrag_sync")
        self._cleanup_project()
        self._seed_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def _seed_project(self) -> None:
        canonical = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="canonical",
            operations=[
                MutationOperation(op="upsert_project", record={"title": "Sync Project", "status": "active"}),
                MutationOperation(
                    op="upsert_backlog_item",
                    record={"backlog_item_id": "task-001", "title": "Active task", "status": "active", "priority": "high", "body": "Sync backlog"},
                ),
                MutationOperation(op="upsert_graph_entity", record={"entity_id": "entity-001", "entity_type": "task", "display_name": "Active task"}),
                MutationOperation(op="upsert_graph_entity", record={"entity_id": "entity-002", "entity_type": "component", "display_name": "Sync service"}),
                MutationOperation(
                    op="upsert_graph_relation",
                    record={"relation_id": "relation-001", "source_entity_id": "entity-001", "relation_type": "implements", "target_entity_id": "entity-002"},
                ),
                MutationOperation(
                    op="set_project_execution_state",
                    record={"current_focus": "Ship sync", "active_task_id": "task-001", "next_step_text": "Run LightRAG ingest"},
                ),
            ],
        )
        result = apply_structured_mutation_bundle(self.settings, canonical)
        self.assertTrue(result.applied)

    def test_db_graph_projection_builder_uses_db_truth(self) -> None:
        graph = build_db_graph_projection(self.settings, self.project_id)
        self.assertEqual(graph.validation_errors, [])
        self.assertTrue(any(item.entity_name == "proj-sync::__root__" for item in graph.entities))
        self.assertTrue(any(item.relation_type == "implements" for item in graph.relations))

    def test_full_ingest_is_graph_only_and_updates_sync_state(self) -> None:
        result = sync_module.ingest_project(self.project_id, wait_for_completion=False)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["graph_sync"]["status"], "success")
        self.assertEqual(result["reason"], "postgres_native_graph")
        self.assertTrue(result["graph_sync"]["created_entities_count"] >= 3)

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT last_lightrag_sync_at FROM "{self.settings.schema}"."project_sections_state" WHERE project_id = %s AND section_name = %s',
                    (self.project_id, "graph_entities"),
                )
                graph_sync_at = cur.fetchone()[0]
                cur.execute(
                    f'SELECT last_lightrag_sync_at FROM "{self.settings.schema}"."project_sections_state" WHERE project_id = %s AND section_name = %s',
                    (self.project_id, "05_backlog"),
                )
                backlog_sync_at = cur.fetchone()[0]
        self.assertIsNotNone(graph_sync_at)
        self.assertIsNone(backlog_sync_at)

    def test_unsupported_backend_returns_failed_status(self) -> None:
        original = os.environ.get("GRAPH_RUNTIME_BACKEND")
        os.environ["GRAPH_RUNTIME_BACKEND"] = "neo4j"
        try:
            result = sync_module.ingest_project(self.project_id, wait_for_completion=False)
        finally:
            if original is None:
                os.environ.pop("GRAPH_RUNTIME_BACKEND", None)
            else:
                os.environ["GRAPH_RUNTIME_BACKEND"] = original

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["reason"], "unsupported_graph_runtime_backend")

    def test_sync_changed_project_skips_when_only_non_graph_sections_changed(self) -> None:
        sync_module.ingest_project(self.project_id, wait_for_completion=False)

        update = StructuredMutationBundle(
            project_id=self.project_id,
            target_scope="canonical",
            operations=[
                MutationOperation(
                    op="upsert_backlog_item",
                    record={"backlog_item_id": "task-001", "title": "Active task", "status": "active", "priority": "high", "body": "Updated backlog sync"},
                ),
            ],
        )
        apply_structured_mutation_bundle(self.settings, update)

        result = sync_module.sync_changed_project(self.project_id, wait_for_completion=False)

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_graph_changes")
        self.assertEqual(result["graph_sync"]["status"], "skipped")

    def test_written_files_sync_skips_for_non_graph_file(self) -> None:
        result = sync_module.sync_written_project_files(
            self.project_id,
            written_files=[self.root / "knowledge_base" / self.project_id / "05_backlog.md"],
            wait_for_completion=False,
        )

        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["reason"], "no_graph_changes")


if __name__ == "__main__":
    unittest.main()
