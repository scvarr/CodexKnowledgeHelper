from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mcp_knowledgehelper.services import shadow_mode_service as sms


class ShadowModeLegacyParserTests(unittest.TestCase):
    def test_parse_record_sections_extracts_id_from_colon_heading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "03_decisions.md"
            path.write_text(
                "# Decisions\n\n"
                "## DEC-0001: Backend stack\n"
                "- Status: accepted\n\n"
                "## DEC-0002: Storage stack\n"
                "- Status: accepted\n",
                encoding="utf-8",
            )
            rows = sms._parse_record_sections([path], include_priority=False, include_name=False)
        self.assertEqual(rows, [{"id": "DEC-0001", "status": "accepted"}, {"id": "DEC-0002", "status": "accepted"}])

    def test_parse_record_sections_ignores_group_headings_and_uses_h3_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "05_backlog.md"
            path.write_text(
                "# Backlog\n\n"
                "## Active\n"
                "### TASK-0001: Sync done\n"
                "- Status: active\n"
                "- Priority: high\n\n"
                "## Pending\n"
                "### TASK-0002: Next task\n"
                "- Status: backlog\n"
                "- Priority: medium\n",
                encoding="utf-8",
            )
            rows = sms._parse_record_sections([path], include_priority=True, include_name=False)
        self.assertEqual(
            rows,
            [
                {"id": "TASK-0001", "status": "active", "priority": "high"},
                {"id": "TASK-0002", "status": "backlog", "priority": "medium"},
            ],
        )

    def test_normalize_record_section_filters_empty_duplicate_noise(self) -> None:
        normalized, filtered = sms._normalize_record_section(
            "03_decisions",
            [
                {"id": "DEC-0001", "status": "accepted"},
                {"id": "DEC-0001", "status": ""},
                {"id": "DEC-0002", "status": "accepted"},
            ],
        )
        self.assertTrue(filtered)
        self.assertEqual(
            normalized,
            [
                {"id": "DEC-0001", "status": "accepted"},
                {"id": "DEC-0002", "status": "accepted"},
            ],
        )

    def test_normalize_record_section_backlog_prefers_last_valid_task(self) -> None:
        normalized, filtered = sms._normalize_record_section(
            "05_backlog",
            [
                {"id": "TASK-0005", "status": "done", "priority": "high"},
                {"id": "TASK-0005", "status": "", "priority": ""},
                {"id": "TASK-0005", "status": "backlog", "priority": "medium"},
                {"id": "Active", "status": "", "priority": ""},
            ],
        )
        self.assertTrue(filtered)
        self.assertEqual(normalized, [{"id": "TASK-0005", "status": "backlog", "priority": "medium"}])


if __name__ == "__main__":
    unittest.main()
