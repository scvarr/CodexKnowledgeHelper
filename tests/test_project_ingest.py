from __future__ import annotations

import unittest
from pathlib import Path

import mcp_knowledgehelper.project as project_module
from mcp_knowledgehelper.project import (
    build_bootstrap_projection,
    ProjectIngestError,
    build_document_text,
    collect_changed_project_documents,
    collect_project_documents,
    validate_project_id,
)


class ProjectIngestTests(unittest.TestCase):
    def test_validate_project_id_accepts_direct_child(self) -> None:
        self.assertEqual(validate_project_id("proj-dungeon"), "proj-dungeon")

    def test_validate_project_id_rejects_traversal(self) -> None:
        with self.assertRaises(ProjectIngestError):
            validate_project_id("../proj-dungeon")

    def test_validate_project_id_rejects_nested_path(self) -> None:
        with self.assertRaises(ProjectIngestError):
            validate_project_id("draft/proj-dungeon")

    def test_collect_project_documents_uses_sorted_relative_file_sources(self) -> None:
        root = Path(__file__).resolve().parent / "fixtures"
        docs = collect_project_documents(root, "proj-test")

        self.assertEqual([doc.file_source for doc in docs], ["proj-test/a.md", "proj-test/b.md"])
        self.assertIn("project_id: proj-test", docs[0].text)
        self.assertIn("file_source: proj-test/a.md", docs[0].text)
        self.assertIn("# A", docs[0].text)

    def test_collect_project_documents_includes_nested_markdown(self) -> None:
        root = Path(__file__).resolve().parent / "fixtures"
        docs = collect_project_documents(root, "proj-nested")

        self.assertEqual([doc.file_source for doc in docs], ["proj-nested/03_decisions/001.md"])

    def test_collect_changed_project_documents_sees_dirty_project_files(self) -> None:
        root = Path(__file__).resolve().parent / "fixtures"
        original_changed = project_module._git_changed_paths
        original_untracked = project_module._git_untracked_paths
        project_module._git_changed_paths = lambda repo_root, project_rel, base_ref, *, deleted: (
            [Path("knowledge_base/proj-changed/deleted.md")]
            if deleted
            else [Path("knowledge_base/proj-changed/00_project.md")]
        )
        project_module._git_untracked_paths = lambda repo_root, project_rel: [
            Path("knowledge_base/proj-changed/03_decisions.md")
        ]
        self.addCleanup(lambda: setattr(project_module, "_git_changed_paths", original_changed))
        self.addCleanup(lambda: setattr(project_module, "_git_untracked_paths", original_untracked))

        docs = collect_changed_project_documents(root, "proj-changed")

        self.assertEqual(
            docs.existing_file_sources,
            ["proj-changed/00_project.md", "proj-changed/03_decisions.md"],
        )
        self.assertEqual(docs.deleted_file_sources, ["proj-changed/deleted.md"])

    def test_build_document_text_adds_project_metadata(self) -> None:
        text = build_document_text("proj-test", "proj-test/00_project.md", "# Project\n")

        self.assertTrue(text.startswith("<!-- project_id: proj-test -->\n<!-- file_source: proj-test/00_project.md -->\n\n"))
        self.assertTrue(text.endswith("# Project\n"))

    def test_build_bootstrap_projection_returns_minimal_rehydrate_payload(self) -> None:
        root = Path(__file__).resolve().parent / "fixtures"

        projection = build_bootstrap_projection(root, "proj-changed")

        self.assertEqual(projection.project_id, "proj-changed")
        self.assertEqual(projection.bootstrap_mode, "rehydrate")
        self.assertEqual(
            projection.materialize["core_files"],
            [
                "AGENTS.md",
                "README_AI.md",
                "ai/context/project_memory_manifest.md",
                "ai/context/next_steps.md",
                "ai/artifacts/RepoMap.md",
            ],
        )
        self.assertTrue(projection.materialize["prune_recommended"])
        self.assertEqual(projection.source_of_truth["long_term_memory"], "PostgreSQL project_memory")

    def test_build_bootstrap_projection_prefers_active_backlog_file_when_present(self) -> None:
        root = Path(__file__).resolve().parent / "_tmp_projection"
        project_dir = root / "knowledge_base" / "proj-projection"
        updates_dir = root / "source_updates" / "proj-projection"
        project_dir.mkdir(parents=True, exist_ok=True)
        updates_dir.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))

        (project_dir / "00_project.md").write_text("# Project\n\n- Constraint: Keep context minimal.\n", encoding="utf-8")
        (project_dir / "05_backlog").mkdir()
        (project_dir / "05_backlog" / "001.md").write_text(
            "# Backlog\n\n- Status: `proposed`\n",
            encoding="utf-8",
        )
        (project_dir / "05_backlog" / "002.md").write_text(
            "# Backlog\n\n- Status: `active`\n",
            encoding="utf-8",
        )
        (project_dir / "03_decisions").mkdir()
        (project_dir / "03_decisions" / "001.md").write_text(
            "# Decisions\n\nStatus: accepted\n",
            encoding="utf-8",
        )
        (updates_dir / "20260407-101500.md").write_text("# FILE: 00_project.md\n# Project\n", encoding="utf-8")

        projection = build_bootstrap_projection(root, "proj-projection")

        self.assertEqual(projection.active_task, "05_backlog/002.md")
        self.assertEqual(projection.active_adr, "03_decisions/001.md")
        self.assertEqual(projection.last_sync, "20260407-101500")
        self.assertIn("Keep context minimal.", projection.active_constraints)


if __name__ == "__main__":
    unittest.main()
