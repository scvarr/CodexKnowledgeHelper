from __future__ import annotations

from pathlib import Path
import re
import unittest


FRONTMATTER_RE = re.compile(r"^---\nname: ([a-z0-9-]+)\ndescription: (.+?)\n---\n", re.DOTALL)


class SkillsTemplateTests(unittest.TestCase):
    def test_all_skill_templates_have_installable_frontmatter(self) -> None:
        root = Path.cwd() / "skills_templates"
        skill_files = sorted(root.glob("*/SKILL.md"))

        self.assertTrue(skill_files)
        for path in skill_files:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                match = FRONTMATTER_RE.match(text)
                self.assertIsNotNone(match)
                self.assertEqual(match.group(1), path.parent.name)
                self.assertGreaterEqual(len(match.group(2)), 40)

    def test_skill_templates_follow_db_first_wording(self) -> None:
        root = Path.cwd() / "skills_templates"
        skill_files = sorted(root.glob("*/SKILL.md"))

        for path in skill_files:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("Canonical markdown remains the source of truth", text)
                self.assertNotIn("Treat `knowledge_base/{project_id}` as the KnowledgeHelper source of truth", text)

        bootstrap = (root / "kb-bootstrap-new-project" / "SKILL.md").read_text(encoding="utf-8")
        update = (root / "kb-update-project" / "SKILL.md").read_text(encoding="utf-8")
        capture = (root / "kb-capture-project" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("PostgreSQL as the canonical KnowledgeHelper source of truth", bootstrap)
        self.assertIn("generated projection and audit artifact", bootstrap)
        self.assertIn("PostgreSQL remains the source of truth", update)
        self.assertIn("не указано", capture)


if __name__ == "__main__":
    unittest.main()
