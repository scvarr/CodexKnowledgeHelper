from __future__ import annotations

import unittest

from parse_kb_bundle import maybe_split_files, normalize_bundle_text, parse_bundle, split_sections


class ParserSectionTests(unittest.TestCase):
    def test_split_sections_keeps_non_configured_file_as_single_file(self) -> None:
        files = split_sections("00_project.md", "# РџСЂРѕРµРєС‚\n\n## РЎС‚Р°С‚СѓСЃ\n\nready\n")

        self.assertEqual(files, [("00_project.md", "# РџСЂРѕРµРєС‚\n\n## РЎС‚Р°С‚СѓСЃ\n\nready\n")])

    def test_split_sections_splits_decisions_by_h2(self) -> None:
        files = split_sections(
            "03_decisions.md",
            "# Р РµС€РµРЅРёСЏ\n\n## dec-001\n\nРџРµСЂРІРѕРµ\n\n## dec-002\n\nР’С‚РѕСЂРѕРµ\n",
        )

        self.assertEqual([name for name, _ in files], ["03_decisions/001.md", "03_decisions/002.md"])
        self.assertIn("# Р РµС€РµРЅРёСЏ\n\n## dec-001", files[0][1])
        self.assertIn("# Р РµС€РµРЅРёСЏ\n\n## dec-002", files[1][1])

    def test_maybe_split_files_preserves_legacy_mode(self) -> None:
        parsed = parse_bundle("# FILE: 03_decisions.md\n# Р РµС€РµРЅРёСЏ\n\n## dec-001\n\nРџРµСЂРІРѕРµ\n")

        self.assertEqual(maybe_split_files(parsed, split=False), parsed)
        self.assertEqual(maybe_split_files(parsed, split=True)[0][0], "03_decisions/001.md")

    def test_parse_bundle_accepts_leading_utf8_bom(self) -> None:
        parsed = parse_bundle("\ufeff# FILE: 00_project.md\n# РџСЂРѕРµРєС‚\n")
        self.assertEqual(parsed[0][0], "00_project.md")

    def test_normalize_bundle_text_reports_bom_warning(self) -> None:
        normalized, warnings = normalize_bundle_text("\ufeff# FILE: 00_project.md\n# РџСЂРѕРµРєС‚\n")
        self.assertFalse(normalized.startswith("\ufeff"))
        self.assertTrue(warnings)
        self.assertIn("UTF-8 BOM", warnings[0])


if __name__ == "__main__":
    unittest.main()
