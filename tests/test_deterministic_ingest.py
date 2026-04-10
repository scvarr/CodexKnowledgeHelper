from __future__ import annotations

from pathlib import Path
import shutil
import unittest

from mcp_knowledgehelper.deterministic import (
    build_graph_projection,
    build_retrieval_projection,
    canonicalize_projection_file_source,
    has_deterministic_inputs,
)


class DeterministicIngestTests(unittest.TestCase):
    def make_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def write_project(self, root: Path) -> Path:
        project_dir = root / "knowledge_base" / "proj-test"
        project_dir.mkdir(parents=True)
        (project_dir / "graph_entities.md").write_text(
            "# Graph Entities\n\n* Project: proj-test\n* Concept: canonical KB\n* Component: MCP server\n",
            encoding="utf-8",
        )
        (project_dir / "graph_relations.md").write_text(
            "# Graph Relations\n\nproj-test -> uses -> canonical KB\nMCP server -> exposes -> canonical KB\n",
            encoding="utf-8",
        )
        (project_dir / "00_project.md").write_text("# Project\n\nCore context.\n", encoding="utf-8")
        (project_dir / "03_decisions").mkdir()
        (project_dir / "03_decisions" / "001.md").write_text(
            "# Decision\n\nStatus: accepted\n\nUse MCP.\n",
            encoding="utf-8",
        )
        (project_dir / "03_decisions" / "002.md").write_text(
            "# Decision\n\nStatus: rejected\n\nOld path.\n",
            encoding="utf-8",
        )
        (project_dir / "04_hypotheses.md").write_text("# Hypotheses\n\nTry graph-first.\n", encoding="utf-8")
        (project_dir / "05_backlog").mkdir()
        (project_dir / "05_backlog" / "001.md").write_text(
            "# Task\n\nStatus: active\nPriority: low\n\nShip deterministic sync.\n",
            encoding="utf-8",
        )
        (project_dir / "05_backlog" / "002.md").write_text(
            "# Task\n\nStatus: proposed\nPriority: high\n\nAdd benchmark.\n",
            encoding="utf-8",
        )
        (project_dir / "05_backlog" / "003.md").write_text(
            "# Task\n\nStatus: proposed\nPriority: low\n\nSkip this.\n",
            encoding="utf-8",
        )
        (project_dir / "06_components.md").write_text("# Components\n\nServer.\n", encoding="utf-8")
        (project_dir / "07_links.md").write_text("# Links\n\n- docs\n", encoding="utf-8")
        (project_dir / "08_source_map.md").write_text("# Source Map\n\nToo verbose.\n", encoding="utf-8")
        return project_dir

    def test_has_deterministic_inputs_requires_graph_files(self) -> None:
        root = self.make_root("deterministic_inputs")
        self.write_project(root)

        self.assertTrue(has_deterministic_inputs(root, "proj-test"))

    def test_build_graph_projection_parses_entities_and_relations(self) -> None:
        root = self.make_root("deterministic_graph_valid")
        self.write_project(root)

        result = build_graph_projection(root, "proj-test")

        self.assertEqual(result.validation_errors, [])
        self.assertEqual(result.root_entity.entity_name, "proj-test::__root__")
        self.assertEqual(
            [entity.display_name for entity in result.entities],
            ["__root__", "proj-test", "canonical KB", "MCP server"],
        )
        self.assertTrue(any(relation.relation_type == "uses" for relation in result.relations))
        self.assertTrue(any(relation.relation_type == "contains" for relation in result.relations))

    def test_build_graph_projection_reports_invalid_relation(self) -> None:
        root = self.make_root("deterministic_graph_invalid")
        project_dir = self.write_project(root)
        (project_dir / "graph_relations.md").write_text(
            "# Graph Relations\n\nUnknown -> uses -> canonical KB\n",
            encoding="utf-8",
        )

        result = build_graph_projection(root, "proj-test")

        self.assertEqual(len(result.validation_errors), 1)
        self.assertIn("Unknown", result.validation_errors[0])

    def test_build_retrieval_projection_filters_selective_inputs(self) -> None:
        root = self.make_root("deterministic_projection")
        self.write_project(root)

        docs = build_retrieval_projection(root, "proj-test")

        file_sources = [doc.file_source for doc in docs]
        self.assertIn("proj-test/__projection__/00_project.md", file_sources)
        self.assertIn("proj-test/__projection__/03_decisions/001.md", file_sources)
        self.assertNotIn("proj-test/__projection__/03_decisions/002.md", file_sources)
        self.assertIn("proj-test/__projection__/05_backlog/001.md", file_sources)
        self.assertIn("proj-test/__projection__/05_backlog/002.md", file_sources)
        self.assertNotIn("proj-test/__projection__/05_backlog/003.md", file_sources)
        self.assertNotIn("proj-test/__projection__/08_source_map.md", file_sources)
        first_doc = docs[0]
        self.assertIn("origin_file_sources", first_doc.text)

    def test_canonicalize_projection_file_source_maps_back_to_canonical(self) -> None:
        canonical, origins = canonicalize_projection_file_source("proj-test/__projection__/03_decisions/001.md")

        self.assertEqual(canonical, "proj-test/03_decisions/001.md")
        self.assertEqual(origins, ["proj-test/03_decisions/001.md"])


if __name__ == "__main__":
    unittest.main()
