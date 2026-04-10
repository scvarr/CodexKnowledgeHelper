from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg

from mcp_lightrag.db.repositories import DBSettings
from mcp_lightrag.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_lightrag.services.lifecycle_service import (
    create_branch_payload,
    create_project_payload,
    drop_project_payload,
    import_project_payload,
    list_projects_payload,
    rebuild_project_projection_payload,
    reload_project_payload,
    set_branch_status_payload,
)


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for lifecycle tests")
class LifecycleServiceTests(unittest.TestCase):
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
        self.project_id = "proj-lifecycle"
        self.root = self.make_root("lifecycle_service")
        import mcp_lightrag.services.lightrag_sync_service as sync_module

        self.original_repo_root = sync_module.get_repo_root
        sync_module.get_repo_root = lambda: self.root
        self.addCleanup(lambda: setattr(sync_module, "get_repo_root", self.original_repo_root))
        self._cleanup_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def _bundle_text(self, title: str = "Lifecycle Bundle") -> str:
        return (
            "# FILE: 00_project.md\n"
            "# Project\n\n"
            f"## Title\n\n{title}\n\n"
            "## Goal\n\nKeep lifecycle deterministic.\n\n"
            "# FILE: 03_decisions.md\n"
            "# Decisions\n\n"
            "## dec-001\n\n"
            "Status: accepted\n\n"
            "Title: Use lifecycle tools\n\n"
            "Decision:\n"
            "Use lifecycle tools.\n\n"
            "# FILE: 05_backlog.md\n"
            "# Backlog\n\n"
            "## task-001\n\n"
            "Title: Create branch\n\n"
            "Status: active\n\n"
            "Priority: high\n\n"
            "Description:\n"
            "Create branch.\n\n"
            "# FILE: 06_components.md\n"
            "# Components\n\n"
            "## component-001\n\n"
            "Name: Lifecycle Service\n\n"
            "Status: active\n\n"
            "Purpose:\n"
            "Supports lifecycle tests.\n\n"
            "# FILE: 07_links.md\n"
            "# Links\n\n"
            "## link-001\n\n"
            "Type: implements\n\n"
            "Source: task-001\n\n"
            "Target: component-001\n\n"
            "# FILE: graph_entities.md\n"
            "# Graph Entities\n\n"
            "* task: task-001\n"
            "* component: component-001\n\n"
            "# FILE: graph_relations.md\n"
            "# Graph Relations\n\n"
            "task-001 -> implements -> component-001\n"
        )

    def test_list_projects_filters_active_vs_archived(self) -> None:
        create_project_payload("proj-active", "Active Project")
        create_project_payload("proj-archived", "Archived Project", status="archived")
        self.addCleanup(lambda: self._cleanup_other("proj-active"))
        self.addCleanup(lambda: self._cleanup_other("proj-archived"))

        active = list_projects_payload(status="active")
        archived = list_projects_payload(status="archived")

        self.assertTrue(any(item["project_id"] == "proj-active" for item in active["projects"]))
        self.assertFalse(any(item["project_id"] == "proj-archived" for item in active["projects"]))
        self.assertTrue(any(item["project_id"] == "proj-archived" for item in archived["projects"]))

    def test_create_rebuild_drop_and_reimport_flow(self) -> None:
        created = create_project_payload(self.project_id, "Lifecycle Project")
        self.assertTrue(created["applied"])
        project_dir = self.root / "knowledge_base" / self.project_id
        self.assertTrue(project_dir.is_dir())

        rebuilt = rebuild_project_projection_payload(self.project_id, sync_lightrag=False)
        self.assertTrue(rebuilt["applied"])

        dry_run = drop_project_payload(self.project_id)
        self.assertTrue(dry_run["dry_run"])
        self.assertIn("delete_db_project:proj-lifecycle", dry_run["planned_actions"])

        dropped = drop_project_payload(self.project_id, dry_run=False, delete_projection=True, delete_lightrag=True)
        self.assertTrue(dropped["applied"])
        self.assertFalse(project_dir.exists())
        self.assertEqual(dropped["deleted_doc_ids"], [])
        self.assertEqual(dropped["deleted_entities"], [])
        self.assertEqual(dropped["lightrag_action"], "not_applicable")

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))
                self.assertEqual(cur.fetchone()[0], 0)

        imported = import_project_payload(self.project_id, bundle_text=self._bundle_text())
        self.assertTrue(imported["applied"])

    def test_reload_project_dry_run_and_apply(self) -> None:
        import_project_payload(self.project_id, bundle_text=self._bundle_text())

        preview = reload_project_payload(self.project_id, bundle_text=self._bundle_text(title="Reloaded Lifecycle Bundle"))
        self.assertTrue(preview["dry_run"])
        self.assertIn("import:bundle_text", preview["planned_actions"])

        applied = reload_project_payload(
            self.project_id,
            bundle_text=self._bundle_text(title="Reloaded Lifecycle Bundle"),
            dry_run=False,
        )
        self.assertTrue(applied["applied"])
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))
                self.assertEqual(cur.fetchone()[0], 1)

    def test_branch_lifecycle_transitions_do_not_touch_canonical_truth(self) -> None:
        import_project_payload(self.project_id, bundle_text=self._bundle_text())

        created = create_branch_payload(
            self.project_id,
            "branch-001",
            "feature/lifecycle",
            linked_task_id="task-001",
            title="Lifecycle branch",
            goal="Test transitions",
        )
        self.assertTrue(created["applied"])

        self.assertTrue(set_branch_status_payload(self.project_id, "branch-001", "paused")["applied"])
        self.assertTrue(set_branch_status_payload(self.project_id, "branch-001", "active")["applied"])
        self.assertTrue(set_branch_status_payload(self.project_id, "branch-001", "ready_for_merge")["applied"])
        invalid = set_branch_status_payload(self.project_id, "branch-001", "active")
        self.assertFalse(invalid["applied"])
        abandoned = set_branch_status_payload(self.project_id, "branch-001", "abandoned")
        self.assertTrue(abandoned["applied"])

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT status FROM "{self.settings.schema}"."work_branches" WHERE project_id = %s AND branch_id = %s',
                    (self.project_id, "branch-001"),
                )
                self.assertEqual(cur.fetchone()[0], "abandoned")
                cur.execute(
                    f'SELECT decision_text FROM "{self.settings.schema}"."decisions" WHERE project_id = %s AND decision_id = %s',
                    (self.project_id, "dec-001"),
                )
                self.assertEqual(cur.fetchone()[0], "Use lifecycle tools.")

        dropped = drop_project_payload(self.project_id, dry_run=False, delete_projection=True, delete_lightrag=False)
        self.assertTrue(dropped["applied"])
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(f'SELECT COUNT(*) FROM "{self.settings.schema}"."work_branches" WHERE project_id = %s', (self.project_id,))
                self.assertEqual(cur.fetchone()[0], 0)

    def _cleanup_other(self, project_id: str) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (project_id,))


if __name__ == "__main__":
    unittest.main()
