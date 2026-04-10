from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest

import psycopg

from apply_knowledge_update import apply_knowledge_update
from mcp_knowledgehelper.db.repositories import DBSettings
from mcp_knowledgehelper.db.schema import apply_branch_schema_extension, apply_schema_mvp
from mcp_knowledgehelper.services.mutation_apply_service import capture_project_bundle_text


@unittest.skipUnless(os.environ.get("KNOWLEDGEHELPER_DB_DSN"), "KNOWLEDGEHELPER_DB_DSN is required for knowledge update tests")
class KnowledgeUpdateTests(unittest.TestCase):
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
        self.project_id = "proj-test"
        self._cleanup_project()

    def tearDown(self) -> None:
        self._cleanup_project()

    def _cleanup_project(self) -> None:
        with psycopg.connect(self.settings.dsn) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(f'DELETE FROM "{self.settings.schema}"."projects" WHERE project_id = %s', (self.project_id,))

    def write_bundle(self, root: Path, text: str) -> Path:
        path = root / "update.md"
        path.write_text(text, encoding="utf-8")
        return path

    def _seed_project(self, root: Path) -> None:
        capture_project_bundle_text(
            repo_root=root,
            project_id=self.project_id,
            bundle_text="# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
            sync=False,
        )

    def test_applies_new_section_and_stores_audit_copy(self) -> None:
        root = self.make_root("knowledge_update_new")
        self._seed_project(root)
        bundle = self.write_bundle(
            root,
            "# FILE: 05_backlog/014.md\n# Backlog\n\n## task-014\n\nStatus: proposed\n",
        )

        result = apply_knowledge_update(
            repo_root=root,
            project_id=self.project_id,
            input_file=bundle,
            timestamp="20260406-120000",
        )

        written = root / "knowledge_base" / self.project_id / "05_backlog.md"
        self.assertTrue(written.is_file())
        self.assertIn("task-014", written.read_text(encoding="utf-8"))
        self.assertEqual(result.audit_path, root / "source_updates" / self.project_id / "20260406-120000.md")
        self.assertEqual(result.audit_path.read_text(encoding="utf-8"), bundle.read_text(encoding="utf-8"))
        self.assertIsNone(result.sync_response)

    def test_repeated_update_upserts_same_logical_record(self) -> None:
        root = self.make_root("knowledge_update_overwrite")
        self._seed_project(root)
        bundle = self.write_bundle(root, "# FILE: 03_decisions/001.md\n## dec-001\n\nStatus: accepted\n\nnew\n")

        apply_knowledge_update(
            repo_root=root,
            project_id=self.project_id,
            input_file=bundle,
            timestamp="20260406-120001",
        )
        apply_knowledge_update(
            repo_root=root,
            project_id=self.project_id,
            input_file=bundle,
            timestamp="20260406-120002",
        )

        with psycopg.connect(self.settings.dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f'SELECT COUNT(*) FROM "{self.settings.schema}"."decisions" WHERE project_id = %s AND decision_id = %s',
                    (self.project_id, "dec-001"),
                )
                count = cur.fetchone()[0]
        self.assertEqual(count, 1)

    def test_rejects_unsafe_paths(self) -> None:
        root = self.make_root("knowledge_update_unsafe")
        self._seed_project(root)
        cases = [
            "# FILE: ../outside.md\nbad\n",
            "# FILE: C:/outside.md\nbad\n",
            f"# FILE: knowledge_base/{self.project_id}/00_project.md\nbad\n",
            f"# FILE: {self.project_id}/00_project.md\nbad\n",
            "# FILE: notes.txt\nbad\n",
        ]

        for index, text in enumerate(cases):
            with self.subTest(index=index):
                bundle = self.write_bundle(root, text)
                with self.assertRaises(ValueError):
                    apply_knowledge_update(
                        repo_root=root,
                        project_id=self.project_id,
                        input_file=bundle,
                        timestamp=f"20260406-1201{index:02d}",
                    )

    def test_sync_flag_calls_sync_func_with_projection_files(self) -> None:
        root = self.make_root("knowledge_update_sync")
        self._seed_project(root)
        bundle = self.write_bundle(root, "# FILE: 00_project.md\n# Project\n\n## Title\n\nUpdated\n")
        calls: list[tuple[str, list[str]]] = []

        def sync_func(project_id: str, *, written_files: list[Path]) -> dict[str, str]:
            calls.append((project_id, [path.as_posix() for path in written_files]))
            return {"status": "ok"}

        result = apply_knowledge_update(
            repo_root=root,
            project_id=self.project_id,
            input_file=bundle,
            sync=True,
            timestamp="20260406-120002",
            sync_func=sync_func,
        )

        self.assertEqual(calls[0][0], self.project_id)
        self.assertTrue(any(path.endswith("/00_project.md") for path in calls[0][1]))
        self.assertEqual(result.sync_response, {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
