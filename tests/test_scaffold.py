from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from mcp_knowledgehelper.scaffold import ScaffoldError, apply_scaffold_copy, plan_scaffold_copy


class ScaffoldTests(unittest.TestCase):
    def make_temp_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def test_plan_scaffold_copy_reports_existing_files(self) -> None:
        root = self.make_temp_root("scaffold_plan")
        template = root / "template"
        target = root / "target"
        (template / "ai").mkdir(parents=True)
        (target / "ai").mkdir(parents=True)
        (template / "AGENTS.md").write_text("# A\n", encoding="utf-8")
        (template / "ai" / "context.md").write_text("# C\n", encoding="utf-8")
        (target / "AGENTS.md").write_text("# Existing\n", encoding="utf-8")

        plan = plan_scaffold_copy(template, target)

        self.assertEqual([item.destination.name for item in plan], ["AGENTS.md", "context.md"])
        self.assertTrue(next(item for item in plan if item.destination.name == "AGENTS.md").exists)

    def test_apply_scaffold_copy_does_not_overwrite_by_default(self) -> None:
        root = self.make_temp_root("scaffold_conflict")
        template = root / "template"
        target = root / "target"
        template.mkdir()
        target.mkdir()
        (template / "AGENTS.md").write_text("# A\n", encoding="utf-8")
        (target / "AGENTS.md").write_text("# Existing\n", encoding="utf-8")

        with self.assertRaises(ScaffoldError):
            apply_scaffold_copy(template, target)

        self.assertEqual((target / "AGENTS.md").read_text(encoding="utf-8"), "# Existing\n")

    def test_apply_scaffold_copy_creates_missing_files(self) -> None:
        root = self.make_temp_root("scaffold_copy")
        template = root / "template"
        target = root / "target"
        (template / "ai").mkdir(parents=True)
        (template / "ai" / "context.md").write_text("# C\n", encoding="utf-8")

        apply_scaffold_copy(template, target)

        self.assertEqual((target / "ai" / "context.md").read_text(encoding="utf-8"), "# C\n")


if __name__ == "__main__":
    unittest.main()
