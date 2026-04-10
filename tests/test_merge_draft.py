from __future__ import annotations

import json
from pathlib import Path
import shutil
import unittest

from mcp_knowledgehelper.merge import create_merge_draft


class MergeDraftTests(unittest.TestCase):
    def make_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def test_create_merge_draft_saves_sources_and_parses_bundle(self) -> None:
        root = self.make_root("merge_draft")
        sources = [
            {
                "name": "dialog-a",
                "kind": "dialog",
                "text": "РЎС‹СЂРѕР№ РґРёР°Р»РѕРі РїСЂРѕ Р°СЂС…РёС‚РµРєС‚СѓСЂСѓ.",
            },
            {
                "name": "bundle-b",
                "kind": "bundle",
                "text": "# FILE: 03_decisions.md\n# Decisions\n\n## dec-001\n\nUse MCP.\n",
            },
        ]

        result = create_merge_draft(
            repo_root=root,
            project_id="proj-test",
            sources_json=json.dumps(sources),
            code_summary="# Code Summary\n\nImplemented CLI.\n",
            timestamp="20260406-150000",
        )

        self.assertEqual(result.merge_id, "20260406-150000")
        self.assertTrue((root / "source_merges" / "proj-test" / "20260406-150000" / "sources" / "dialog-a.md").is_file())
        self.assertTrue((root / "source_merges" / "proj-test" / "20260406-150000" / "sources" / "code-summary.md").is_file())
        self.assertTrue(
            (
                root
                / "source_merges"
                / "proj-test"
                / "20260406-150000"
                / "drafts"
                / "bundle-b"
                / "03_decisions"
                / "001.md"
            ).is_file()
        )
        self.assertEqual([source.kind for source in result.sources], ["dialog", "bundle", "code_summary"])

    def test_create_merge_draft_rejects_unsafe_source_name(self) -> None:
        root = self.make_root("merge_draft_unsafe")
        sources = [{"name": "../bad", "kind": "dialog", "text": "bad"}]

        with self.assertRaises(ValueError):
            create_merge_draft(
                repo_root=root,
                project_id="proj-test",
                sources_json=json.dumps(sources),
                timestamp="20260406-150001",
            )

    def test_create_merge_draft_rejects_invalid_kind(self) -> None:
        root = self.make_root("merge_draft_invalid_kind")
        sources = [{"name": "notes", "kind": "unknown", "text": "bad"}]

        with self.assertRaises(ValueError):
            create_merge_draft(
                repo_root=root,
                project_id="proj-test",
                sources_json=json.dumps(sources),
                timestamp="20260406-150002",
            )


if __name__ == "__main__":
    unittest.main()
