from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg

from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.mcp_tools.read_tools import (
    kb_get_active_tasks,
    kb_get_components,
    kb_get_decisions,
    kb_get_graph_projection,
    kb_get_links,
    kb_get_next_steps,
    kb_get_project_overview,
)
from mcp_knowledgehelper.services.mutation_apply_service import apply_knowledge_update_text, capture_project_bundle_text
from mcp_knowledgehelper.project import ProjectIngestError


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for memory workflow tests")
class MemoryWorkflowTests(unittest.TestCase):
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
        self.project_id = "proj-memory"
        self._cleanup_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def _prepare_bootstrap_scripts(self, root: Path) -> None:
        scripts_dir = root / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        source_scripts = Path.cwd() / "scripts"
        for name in ("rehydrate_from_projection.py", "bootstrap_workspace.py", "repo_map.py"):
            shutil.copy(source_scripts / name, scripts_dir / name)

    def test_capture_renders_projection_and_stores_audit_copy(self) -> None:
        root = self.make_root("memory_capture")
        calls: list[tuple[str, list[str]]] = []

        def sync_func(project_id: str, *, written_files: list[Path]) -> dict[str, str]:
            calls.append((project_id, [path.as_posix() for path in written_files]))
            return {"status": "ok"}

        result = capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text=(
                "# FILE: 00_project.md\n"
                "# Project\n\n"
                "## Title\n\nMemory Project\n\n"
                "## Goal\n\nUse DB-first writes.\n\n"
                "# FILE: 03_decisions.md\n"
                "# Decisions\n\n"
                "## dec-001\n\nStatus: accepted\n\nUse MCP.\n"
            ),
            timestamp="20260406-140000",
            sync=True,
            sync_func=sync_func,
        )

        self.assertEqual(result.audit_path, root / "source" / self.project_id / "20260406-140000.md")
        self.assertTrue((root / "knowledge_base" / self.project_id / "00_project.md").is_file())
        self.assertTrue((root / "knowledge_base" / self.project_id / "03_decisions.md").is_file())
        self.assertEqual(result.sync_response, {"status": "ok"})
        self.assertTrue(result.mutation_result)
        self.assertTrue(result.mutation_result["applied"])
        self.assertTrue(result.auto_projection_refresh_executed)
        self.assertIsInstance(result.auto_projection_changed_files, list)
        self.assertEqual(calls[0][0], self.project_id)
        self.assertTrue(any(path.endswith("/03_decisions.md") for path in calls[0][1]))

    def test_capture_rejects_existing_project_without_overwrite(self) -> None:
        root = self.make_root("memory_capture_existing")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nExisting\n",
            sync=False,
        )

        with self.assertRaises(ProjectIngestError):
            capture_project_bundle_text(
                repo_root=root,
                project_id=self.project_id,
                bundle_text="# FILE: 00_project.md\n# New\n",
                sync=False,
            )

    def test_capture_rejects_unsafe_paths(self) -> None:
        root = self.make_root("memory_capture_unsafe")

        with self.assertRaises(ValueError):
            capture_project_bundle_text(
                repo_root=root,
                project_id=self.project_id,
                bundle_text=f"# FILE: knowledge_base/{self.project_id}/00_project.md\nbad\n",
                sync=False,
            )

    def test_update_uses_db_project_and_renders_projection(self) -> None:
        root = self.make_root("memory_update")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )

        result = apply_knowledge_update_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 05_backlog.md\n# Backlog\n\n## task-001\n\nStatus: proposed\n",
            timestamp="20260406-140001",
            sync=False,
        )

        self.assertIsNone(result.sync_response)
        self.assertEqual(result.audit_path, root / "source_updates" / self.project_id / "20260406-140001.md")
        self.assertTrue((root / "knowledge_base" / self.project_id / "05_backlog.md").is_file())
        self.assertIn((root / "knowledge_base" / self.project_id / "05_backlog.md").resolve(), result.written_files)

    def test_update_sync_receives_projection_written_files(self) -> None:
        root = self.make_root("memory_update_sync")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )
        calls: list[tuple[str, list[str]]] = []

        def sync_func(project_id: str, *, written_files: list[Path]) -> dict[str, str]:
            calls.append((project_id, [path.as_posix() for path in written_files]))
            return {"status": "ok"}

        result = apply_knowledge_update_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 05_backlog.md\n# Backlog\n\n## task-001\n\nStatus: proposed\n",
            timestamp="20260406-140002",
            sync=True,
            sync_func=sync_func,
        )

        self.assertEqual(result.sync_response, {"status": "ok"})
        self.assertEqual(calls[0][0], self.project_id)
        self.assertTrue(any(path.endswith("/05_backlog.md") for path in calls[0][1]))

    def test_capture_populates_exact_readers_from_bullet_project_and_split_records(self) -> None:
        root = self.make_root("memory_capture_exact_readers")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text=(
                "# FILE: 00_project.md\n"
                "# Project\n\n"
                "- Title: Memory Project\n"
                "- Status: active\n"
                "- Current Focus: Ship DB-first bootstrap\n"
                "- Active Task: task-001\n"
                "- Next Step: Validate exact readers\n"
                "- Constraint: Keep PostgreSQL canonical truth.\n\n"
                "# FILE: 03_decisions.md\n"
                "# Decisions\n\n"
                "## [dec-001] DB-first truth\n"
                "- Title: DB-first truth\n"
                "- Status: accepted\n\n"
                "Use PostgreSQL as canonical truth.\n\n"
                "# FILE: 05_backlog.md\n"
                "# Backlog\n\n"
                "## [task-001] Improve ingest quality\n"
                "- Title: Improve ingest quality\n"
                "- Status: active\n"
                "- Priority: high\n\n"
                "Fix legacy adapter field extraction.\n\n"
                "# FILE: 06_components.md\n"
                "# Components\n\n"
                "## [component-001] Legacy Import Adapter\n"
                "- Title: Legacy Import Adapter\n"
                "- Status: active\n\n"
                "Parses FILE bundles into canonical mutations.\n\n"
                "# FILE: 07_links.md\n"
                "# Links\n\n"
                "## [link-001]\n"
                "- Type: implements\n"
                "- Source: task-001\n"
                "- Target: component-001\n\n"
                "Active task hardens the adapter.\n\n"
                "# FILE: graph_entities/001.md\n"
                "## [entity-task] Active task\n"
                "- Type: task\n\n"
                "Current hardening task.\n\n"
                "# FILE: graph_entities/002.md\n"
                "## [entity-component] Legacy Import Adapter\n"
                "- Type: component\n\n"
                "Bundle adapter.\n\n"
                "# FILE: graph_relations/001.md\n"
                "## [rel-001]\n"
                "- Source: entity-task\n"
                "- Relation: implements\n"
                "- Target: entity-component\n\n"
                "Task improves the adapter.\n"
            ),
            sync=False,
        )

        overview = kb_get_project_overview(self.project_id)
        self.assertEqual(overview["title"], "Memory Project")
        self.assertEqual(overview["current_focus"], "Ship DB-first bootstrap")
        self.assertEqual(overview["active_task_id"], "task-001")

        next_steps = kb_get_next_steps(self.project_id)
        self.assertEqual(next_steps["next_step_text"], "Validate exact readers")

        active_tasks = kb_get_active_tasks(self.project_id, limit=5)
        self.assertEqual(active_tasks[0]["backlog_item_id"], "task-001")
        self.assertEqual(active_tasks[0]["title"], "Improve ingest quality")
        self.assertEqual(active_tasks[0]["priority"], "high")

        decisions = kb_get_decisions(self.project_id, status="all")
        self.assertEqual(decisions[0]["decision_id"], "dec-001")
        self.assertEqual(decisions[0]["title"], "DB-first truth")
        self.assertIn("Use PostgreSQL as canonical truth.", decisions[0]["decision_text"])

        components = kb_get_components(self.project_id)
        self.assertEqual(components[0]["component_id"], "component-001")
        self.assertEqual(components[0]["name"], "Legacy Import Adapter")

        links = kb_get_links(self.project_id)
        self.assertEqual(links[0]["link_id"], "link-001")
        self.assertEqual(links[0]["source_ref"], "task-001")
        self.assertEqual(links[0]["target_ref"], "component-001")

        graph = kb_get_graph_projection(self.project_id)
        self.assertEqual(sorted(item["entity_id"] for item in graph["entities"]), ["entity-component", "entity-task"])
        self.assertEqual(graph["relations"][0]["relation_id"], "rel-001")
        self.assertEqual(graph["relations"][0]["source_entity_id"], "entity-task")

    def test_update_accepts_standard_bootstrap_projection_files(self) -> None:
        root = self.make_root("memory_update_bootstrap_projection")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )

        result = apply_knowledge_update_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text=(
                "# FILE: 09_bootstrap_projection/manifest.md\n"
                "# Project Memory Manifest\n\n"
                "- ProjectId: `proj-memory`\n"
                "- BootstrapMode: `rehydrate`\n"
                "- ActiveTask: `task-001`\n"
            ),
            sync=False,
        )

        self.assertTrue(result.mutation_result)
        self.assertIn("09_bootstrap_projection", result.mutation_result["affected_sections"])
        self.assertTrue(any(path.as_posix().endswith("/09_bootstrap_projection/manifest.md") for path in result.written_files))
        self.assertFalse(any("Unsupported section family" in warning for warning in result.warnings))
        self.assertTrue(result.auto_projection_refresh_executed)
        self.assertTrue(any(path.endswith("09_bootstrap_projection/manifest.md") for path in result.auto_projection_changed_files))

    def test_update_rejects_unknown_bootstrap_projection_file(self) -> None:
        root = self.make_root("memory_update_bootstrap_projection_invalid")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )

        with self.assertRaises(ProjectIngestError):
            apply_knowledge_update_text(
                repo_root=root,
                project_id=self.project_id,
                bundle_text="# FILE: 09_bootstrap_projection/unknown.md\n# Unknown\n",
                sync=False,
            )

    def test_update_auto_rehydrates_ai_after_bootstrap_projection_apply(self) -> None:
        root = self.make_root("memory_update_auto_rehydrate")
        self._prepare_bootstrap_scripts(root)
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )

        result = apply_knowledge_update_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text=(
                "# FILE: 09_bootstrap_projection/manifest.md\n"
                "# Project Memory Manifest\n\n"
                "- ProjectId: `proj-memory`\n"
                "- BootstrapMode: `rehydrate`\n"
                "- ActiveTask: `task-001`\n"
                "- ActiveConstraints:\n"
                "  - `constraint-a`\n"
                "- CurrentFocus: `Ship auto rehydrate`\n"
                "- ActiveADR: `dec-001`\n"
                "- LastSync: `2026-04-09`\n"
                "\n"
                "# FILE: 09_bootstrap_projection/current_state.md\n"
                "# Current State\n\n- DB-first is active.\n"
                "# FILE: 09_bootstrap_projection/active_constraints.md\n"
                "# Active Constraints\n\n- constraint-a\n"
                "# FILE: 09_bootstrap_projection/next_steps.md\n"
                "# Next Steps\n\n- Verify /ai snapshot.\n"
                "# FILE: 09_bootstrap_projection/active_task.md\n"
                "# Active Task\n\n- `task-001`\n"
                "# FILE: 09_bootstrap_projection/active_adr.md\n"
                "# Active ADR\n\n- `dec-001`\n"
            ),
            sync=False,
        )

        self.assertTrue(result.auto_rehydrate_executed)
        self.assertTrue(result.auto_rehydrate_projection_path.endswith("-bootstrap-projection.json"))
        self.assertIn("ai/context/current_task.md", result.auto_rehydrate_updated_ai_files)
        self.assertTrue((root / "ai" / "context" / "current_task.md").is_file())
        self.assertEqual(result.auto_rehydrate_error, "")
        self.assertTrue(result.auto_projection_refresh_executed)


if __name__ == "__main__":
    unittest.main()
