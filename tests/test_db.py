from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mcp_knowledgehelper.db import DBConfigError, DBSettings, build_schema_bootstrap_sql, split_sql_statements
from mcp_knowledgehelper.db.schema import (
    build_branch_schema_extension_sql,
    build_schema_cleanup_v2_sql,
    build_schema_mvp_sql,
)


class DBSettingsTests(unittest.TestCase):
    def test_from_env_loads_expected_defaults(self) -> None:
        settings = DBSettings.from_env(
            {
                "KNOWLEDGEHELPER_DB_DSN": "postgresql://rag:rag@127.0.0.1:15432/project_memory",
            }
        )

        self.assertEqual(settings.schema, "project_memory")
        self.assertEqual(settings.write_mode, "db_primary")
        self.assertEqual(settings.projection_mode, "generated_only")
        self.assertEqual(settings.read_policy, "exact_first")
        self.assertEqual(settings.connect_timeout_seconds, 10)

    def test_from_env_rejects_missing_dsn(self) -> None:
        with self.assertRaises(DBConfigError):
            DBSettings.from_env({})

    def test_from_env_loads_dsn_from_env_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text("KNOWLEDGEHELPER_DB_DSN=postgresql://rag:rag@127.0.0.1:15432/project_memory\n", encoding="utf-8")

            with patch("mcp_knowledgehelper.db.repositories._candidate_env_paths", return_value=[env_path]):
                settings = DBSettings.from_env()

        self.assertEqual(settings.dsn, "postgresql://rag:rag@127.0.0.1:15432/project_memory")

    def test_from_env_rejects_invalid_schema(self) -> None:
        with self.assertRaises(DBConfigError):
            DBSettings.from_env(
                {
                    "KNOWLEDGEHELPER_DB_DSN": "postgresql://rag:rag@127.0.0.1:15432/project_memory",
                    "KNOWLEDGEHELPER_DB_SCHEMA": "project-memory",
                }
            )

    def test_build_schema_bootstrap_sql_creates_schema_and_migrations_table(self) -> None:
        sql = build_schema_bootstrap_sql("project_memory")

        self.assertIn('CREATE SCHEMA IF NOT EXISTS "project_memory";', sql)
        self.assertIn('"project_memory"."schema_migrations"', sql)

    def test_masked_dsn_hides_password(self) -> None:
        settings = DBSettings.from_env(
            {
                "KNOWLEDGEHELPER_DB_DSN": "postgresql://rag:secret@127.0.0.1:15432/project_memory",
            }
        )

        self.assertEqual(settings.masked_dsn(), "postgresql://rag:***@127.0.0.1:15432/project_memory")

    def test_build_schema_mvp_sql_includes_core_tables_and_indexes(self) -> None:
        sql = build_schema_mvp_sql("project_memory")

        self.assertIn('"project_memory"."projects"', sql)
        self.assertIn('"project_memory"."project_execution_state"', sql)
        self.assertIn('"project_memory"."constraints"', sql)
        self.assertIn('"project_memory"."decisions"', sql)
        self.assertIn('"project_memory"."import_artifacts"', sql)
        self.assertIn("0002_schema_mvp", sql)
        self.assertNotIn("last_lightrag_sync_at", sql)

    def test_build_branch_schema_extension_sql_includes_branch_tables_and_migration(self) -> None:
        sql = build_branch_schema_extension_sql("project_memory")

        self.assertIn('"project_memory"."work_branches"', sql)
        self.assertIn('"project_memory"."branch_task_links"', sql)
        self.assertIn('"project_memory"."branch_notes"', sql)
        self.assertIn('"project_memory"."branch_execution_state"', sql)
        self.assertIn("project_memory_branch_task_links_branch_fk", sql)
        self.assertIn("project_memory_branch_notes_branch_fk", sql)
        self.assertIn("project_memory_branch_execution_state_branch_fk", sql)
        self.assertIn("0003_branch_schema_v1", sql)

    def test_build_schema_cleanup_v2_sql_drops_legacy_column(self) -> None:
        sql = build_schema_cleanup_v2_sql("project_memory")

        self.assertIn("DROP COLUMN IF EXISTS last_lightrag_sync_at", sql)
        self.assertIn("0004_drop_legacy_graph_sync", sql)

    def test_split_sql_statements_splits_multi_statement_script(self) -> None:
        statements = split_sql_statements(
            "CREATE SCHEMA x; INSERT INTO x.t VALUES ('a;b'); CREATE TABLE y(id INT);"
        )

        self.assertEqual(len(statements), 3)
        self.assertEqual(statements[0], "CREATE SCHEMA x")
        self.assertEqual(statements[1], "INSERT INTO x.t VALUES ('a;b')")
        self.assertEqual(statements[2], "CREATE TABLE y(id INT)")


if __name__ == "__main__":
    unittest.main()
