from __future__ import annotations

import os
import unittest

import psycopg

from mcp_knowledgehelper.db.models import MutationOperation, StructuredMutationBundle
from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_cleanup_v2, apply_schema_mvp
from mcp_knowledgehelper.db.transactions import apply_structured_mutation_bundle


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for migration tests")
class SchemaCleanupMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = DBSettings.from_env()
        apply_schema_mvp(self.settings)
        apply_branch_schema_extension(self.settings)
        self.project_id = "proj-schema-cleanup"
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
        result = apply_structured_mutation_bundle(
            self.settings,
            StructuredMutationBundle(
                project_id=self.project_id,
                target_scope="canonical",
                operations=[
                    MutationOperation(op="upsert_project", record={"title": "Cleanup migration test", "status": "active"}),
                    MutationOperation(op="upsert_decision", record={"decision_id": "dec-001", "title": "keep data", "status": "accepted"}),
                    MutationOperation(op="upsert_backlog_item", record={"backlog_item_id": "task-001", "title": "verify migration", "status": "active"}),
                    MutationOperation(op="upsert_component", record={"component_id": "cmp-001", "name": "core", "status": "active"}),
                    MutationOperation(op="upsert_link", record={"link_id": "lnk-001", "link_type": "implements", "source_ref": "task-001", "target_ref": "cmp-001"}),
                ],
            ),
        )
        self.assertTrue(result.applied)

    def _count_tables(self) -> dict[str, int]:
        tables = (
            "projects",
            "constraints",
            "decisions",
            "hypotheses",
            "backlog_items",
            "components",
            "links",
            "graph_entities",
            "graph_relations",
            "import_artifacts",
            "source_audits",
            "source_updates",
        )
        counts: dict[str, int] = {}
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                for table in tables:
                    cur.execute(
                        f'SELECT COUNT(*) FROM "{self.settings.schema}"."{table}" WHERE project_id = %s',
                        (self.project_id,),
                    )
                    counts[table] = int(cur.fetchone()[0])
        return counts

    def _legacy_column_exists(self) -> bool:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = %s
                          AND table_name = 'project_sections_state'
                          AND column_name = 'last_lightrag_sync_at'
                    )
                    """,
                    (self.settings.schema,),
                )
                return bool(cur.fetchone()[0])

    def test_cleanup_migration_drops_legacy_column_and_preserves_canonical_data(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        f'ALTER TABLE "{self.settings.schema}"."project_sections_state" '
                        "ADD COLUMN IF NOT EXISTS last_lightrag_sync_at TIMESTAMPTZ"
                    )

        self.assertTrue(self._legacy_column_exists())
        before = self._count_tables()

        result = apply_schema_cleanup_v2(self.settings)
        self.assertEqual(result["migration_version"], "0004_drop_legacy_graph_sync")

        after = self._count_tables()
        self.assertEqual(before, after)
        self.assertFalse(self._legacy_column_exists())


if __name__ == "__main__":
    unittest.main()
