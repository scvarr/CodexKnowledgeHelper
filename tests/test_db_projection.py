from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.services.mutation_apply_service import capture_project_bundle_text
from mcp_knowledgehelper.services.projection_render_service import (
    _finalize_text,
    detect_projection_drift,
    render_project_projection,
    render_project_projection_preview,
)


class DBProjectionUnitTests(unittest.TestCase):
    def test_finalize_text_is_stable(self) -> None:
        text = _finalize_text(["# Title", "", "Line"])
        self.assertEqual(text, "# Title\n\nLine\n")


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for DB projection tests")
class DBProjectionIntegrationTests(unittest.TestCase):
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
        self.project_id = "proj-projection-fixture"
        self._cleanup_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def test_render_projection_is_idempotent_and_detects_drift(self) -> None:
        root = self.make_root("db_projection_fixture")
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text=(
                "# FILE: 00_project.md\n"
                "# Project\n\n"
                "## Title\n\nFixture Projection\n\n"
                "## Goal\n\nCheck projection renderer.\n\n"
                "# FILE: 03_decisions.md\n"
                "# Decisions\n\n"
                "## dec-001\n\n"
                "Status: accepted\n\n"
                "Title: Use DB projection\n\n"
                "Decision:\n"
                "Use DB projection.\n\n"
                "# FILE: 05_backlog.md\n"
                "# Backlog\n\n"
                "## task-001\n\n"
                "Title: Render projection\n\n"
                "Status: active\n\n"
                "Priority: high\n\n"
                "Description:\n"
                "Render projection.\n\n"
                "# FILE: 06_components.md\n"
                "# Components\n\n"
                "## component-001\n\n"
                "Name: Projection Renderer\n\n"
                "Status: active\n\n"
                "Purpose:\n"
                "Render projection.\n\n"
                "# FILE: 07_links.md\n"
                "# Links\n\n"
                "## link-001\n\n"
                "Type: uses\n\n"
                "Source: task-001\n\n"
                "Target: component-001\n\n"
                "# FILE: graph_entities.md\n"
                "# Graph Entities\n\n"
                "* task: task-001\n"
                "* component: component-001\n\n"
                "# FILE: graph_relations.md\n"
                "# Graph Relations\n\n"
                "task-001 -> uses -> component-001\n"
            ),
            sync=False,
        )
        first = render_project_projection(root, self.settings, self.project_id)
        second = render_project_projection(root, self.settings, self.project_id)

        self.assertEqual(sorted(first.rendered_files), sorted(second.rendered_files))
        self.assertEqual(second.changed_files, [])
        for file_name in first.rendered_files:
            self.assertTrue((root / "knowledge_base" / self.project_id / file_name).is_file())

        import psycopg

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."projection_snapshots" WHERE project_id = %s',
                    (self.project_id,),
                )
                snapshots = cur.fetchone()[0]
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."project_sections_state" WHERE project_id = %s AND last_projection_at IS NOT NULL',
                    (self.project_id,),
                )
                projected_sections = cur.fetchone()[0]
                cur.execute(
                    f'INSERT INTO "{self.settings.schema}"."work_branches"(branch_id, project_id, git_branch_name, title) VALUES (%s, %s, %s, %s)',
                    ("branch-001", self.project_id, "feature/projection", "Projection branch"),
                )
                cur.execute(
                    f'INSERT INTO "{self.settings.schema}"."branch_notes"(branch_note_id, project_id, branch_id, kind, content) VALUES (%s, %s, %s, %s, %s)',
                    ("note-001", self.project_id, "branch-001", "progress", "Branch-only note"),
                )

        self.assertGreaterEqual(snapshots, len(first.rendered_files))
        self.assertEqual(projected_sections, len(first.rendered_files))

        third = render_project_projection(root, self.settings, self.project_id)
        self.assertEqual(third.changed_files, [])

        target = root / "knowledge_base" / self.project_id / "05_backlog.md"
        target.write_text(target.read_text(encoding="utf-8") + "\nmanual drift\n", encoding="utf-8")
        drift = detect_projection_drift(root, self.settings, self.project_id)
        statuses = {state.section_name: state.status for state in drift.section_states}
        self.assertEqual(drift.status, "drift_detected")
        self.assertEqual(statuses["05_backlog"], "drifted")


if __name__ == "__main__":
    unittest.main()
