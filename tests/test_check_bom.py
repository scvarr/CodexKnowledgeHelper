from __future__ import annotations

import shutil
import unittest
from pathlib import Path

from scripts.check_bom import find_bom_files


class CheckBomTests(unittest.TestCase):
    def make_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def test_find_bom_files_detects_utf8_bom(self) -> None:
        root = self.make_root("check_bom")
        good = root / "good.md"
        bad = root / "bad.md"
        good.write_text("# good\n", encoding="utf-8")
        with bad.open("wb") as fh:
            fh.write(b"\xef\xbb\xbf# bad\n")

        found = find_bom_files(root, ("*.md",))
        self.assertEqual([path.name for path in found], ["bad.md"])


if __name__ == "__main__":
    unittest.main()

