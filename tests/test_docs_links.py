from __future__ import annotations

from pathlib import Path
import re
import unittest


LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+\.md)\)")


class DocsLinksTests(unittest.TestCase):
    def test_docs_readme_links_exist(self) -> None:
        docs_dir = Path.cwd() / "docs"
        readme = docs_dir / "README.md"
        text = readme.read_text(encoding="utf-8")

        links = LINK_RE.findall(text)
        self.assertTrue(links)
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((docs_dir / link).is_file())


if __name__ == "__main__":
    unittest.main()
