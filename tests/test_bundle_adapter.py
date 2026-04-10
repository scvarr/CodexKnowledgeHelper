from __future__ import annotations

import unittest

from mcp_knowledgehelper.services.bundle_adapter import build_structured_bundle_from_parsed_files


class BundleAdapterTests(unittest.TestCase):
    def test_accepts_supported_bootstrap_projection_file(self) -> None:
        result = build_structured_bundle_from_parsed_files(
            project_id="proj-test",
            parsed_files=[("09_bootstrap_projection/manifest.md", "# Project Memory Manifest\n")],
            audit_source_ref="source_updates/proj-test/20260409-000000.md",
            audit_kind="update_bundle",
            audit_raw_text="# FILE: 09_bootstrap_projection/manifest.md\n# Project Memory Manifest\n",
            source_metadata={"adapter": "file_blocks", "mode": "update"},
        )

        self.assertEqual(result.validation_errors, [])
        self.assertFalse(any("Unsupported section family" in warning for warning in result.warnings))
        artifact_ops = [op for op in result.bundle.operations if op.op == "upsert_import_artifact"]
        self.assertEqual(len(artifact_ops), 1)
        self.assertEqual(artifact_ops[0].record["section_name"], "09_bootstrap_projection")
        self.assertEqual(artifact_ops[0].record["artifact_kind"], "bootstrap_projection_file")

    def test_rejects_unknown_bootstrap_projection_file(self) -> None:
        result = build_structured_bundle_from_parsed_files(
            project_id="proj-test",
            parsed_files=[("09_bootstrap_projection/unknown.md", "# Unknown\n")],
            audit_source_ref="source_updates/proj-test/20260409-000000.md",
            audit_kind="update_bundle",
            audit_raw_text="# FILE: 09_bootstrap_projection/unknown.md\n# Unknown\n",
            source_metadata={"adapter": "file_blocks", "mode": "update"},
        )

        self.assertTrue(result.validation_errors)
        self.assertIn("Unsupported bootstrap projection file", result.validation_errors[0])

    def test_decisions_ignore_non_id_heading_sections(self) -> None:
        result = build_structured_bundle_from_parsed_files(
            project_id="proj-test",
            parsed_files=[
                (
                    "03_decisions.md",
                    "# Decisions\n\n"
                    "## dec-001\n"
                    "Status: accepted\n\n"
                    "## Consequences\n"
                    "- Keep things simple.\n",
                )
            ],
            audit_source_ref="source_updates/proj-test/20260410-000000.md",
            audit_kind="update_bundle",
            audit_raw_text="# FILE: 03_decisions.md\n",
            source_metadata={"adapter": "file_blocks", "mode": "update"},
        )

        decision_ops = [op for op in result.bundle.operations if op.op == "upsert_decision"]
        decision_ids = [str(op.record.get("decision_id", "")) for op in decision_ops]
        self.assertEqual(decision_ids, ["dec-001"])
        self.assertFalse(any(item.startswith("bundle-03_decisions") for item in decision_ids))


if __name__ == "__main__":
    unittest.main()
