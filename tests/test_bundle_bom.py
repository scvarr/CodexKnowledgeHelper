from __future__ import annotations

import unittest

from mcp_knowledgehelper.services.mutation_apply_service import _parse_legacy_bundle


class BundleBomTests(unittest.TestCase):
    def test_parse_legacy_bundle_normalizes_bom_and_returns_warning(self) -> None:
        parsed, warnings = _parse_legacy_bundle(
            "proj-bom",
            "\ufeff# FILE: 00_project.md\n# Project\n\n## Title\n\nProj\n",
        )
        self.assertEqual(parsed[0][0], "00_project.md")
        self.assertTrue(warnings)
        self.assertIn("UTF-8 BOM", warnings[0])


if __name__ == "__main__":
    unittest.main()

