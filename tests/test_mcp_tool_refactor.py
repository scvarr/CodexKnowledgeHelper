from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from mcp_lightrag.mcp_tools.capture_tools import kb_apply_update_bundle as tool_kb_apply_update_bundle, kb_capture_project_bundle
from mcp_lightrag.mcp_tools.lightrag_tools import lightrag_ingest_project, lightrag_sync_changed_project
from mcp_lightrag.mcp_tools.read_tools import kb_bootstrap_projection, kb_get_project_state, kb_project_status
from mcp_lightrag.server import (
    kb_apply_update_bundle,
    kb_capture_project_bundle as server_kb_capture_project_bundle,
    kb_create_branch,
    kb_create_project,
    kb_create_merge_draft,
    kb_drop_project,
    kb_get_active_tasks,
    kb_get_branch_bootstrap,
    kb_get_branch_notes,
    kb_get_branch_state,
    kb_get_branch_tasks,
    kb_get_components,
    kb_get_constraints,
    kb_get_decisions,
    kb_get_graph_projection,
    kb_get_hypotheses,
    kb_get_links,
    kb_get_next_steps,
    kb_import_project,
    kb_list_projects,
    kb_get_project_overview,
    kb_get_project_state as server_kb_get_project_state,
    kb_rebuild_project_projection,
    kb_reload_project,
    kb_get_source_refs,
    kb_list_work_branches,
    kb_project_status as server_kb_project_status,
    kb_set_branch_status,
    kb_validate_projection,
    lightrag_health,
    lightrag_ingest_project as server_lightrag_ingest_project,
    lightrag_pipeline_status,
    lightrag_sync_changed_project as server_lightrag_sync_changed_project,
    lightrag_track_status,
)
from mcp_lightrag.services.mutation_apply_service import KnowledgeCaptureResult, KnowledgeUpdateResult
from mcp_lightrag.services.deterministic_read_service import ChangedFilesResponse, ProjectStatusResponse


class MCPToolRefactorTests(unittest.TestCase):
    def test_server_reexports_public_tool_functions(self) -> None:
        self.assertTrue(callable(server_kb_capture_project_bundle))
        self.assertTrue(callable(kb_apply_update_bundle))
        self.assertTrue(callable(server_kb_project_status))
        self.assertTrue(callable(kb_bootstrap_projection))
        self.assertTrue(callable(server_kb_get_project_state))
        self.assertTrue(callable(kb_get_project_state))
        self.assertTrue(callable(kb_list_projects))
        self.assertTrue(callable(kb_create_project))
        self.assertTrue(callable(kb_import_project))
        self.assertTrue(callable(kb_rebuild_project_projection))
        self.assertTrue(callable(kb_reload_project))
        self.assertTrue(callable(kb_drop_project))
        self.assertTrue(callable(kb_create_branch))
        self.assertTrue(callable(kb_set_branch_status))
        self.assertTrue(callable(kb_get_constraints))
        self.assertTrue(callable(kb_get_project_overview))
        self.assertTrue(callable(kb_get_active_tasks))
        self.assertTrue(callable(kb_get_decisions))
        self.assertTrue(callable(kb_get_components))
        self.assertTrue(callable(kb_get_hypotheses))
        self.assertTrue(callable(kb_get_links))
        self.assertTrue(callable(kb_get_next_steps))
        self.assertTrue(callable(kb_get_source_refs))
        self.assertTrue(callable(kb_get_graph_projection))
        self.assertTrue(callable(kb_validate_projection))
        self.assertTrue(callable(kb_list_work_branches))
        self.assertTrue(callable(kb_get_branch_state))
        self.assertTrue(callable(kb_get_branch_notes))
        self.assertTrue(callable(kb_get_branch_tasks))
        self.assertTrue(callable(kb_get_branch_bootstrap))
        self.assertTrue(callable(kb_create_merge_draft))
        self.assertTrue(callable(lightrag_health))
        self.assertTrue(callable(server_lightrag_ingest_project))
        self.assertTrue(callable(server_lightrag_sync_changed_project))
        self.assertTrue(callable(lightrag_pipeline_status))
        self.assertTrue(callable(lightrag_track_status))

    def test_capture_tool_keeps_payload_shape(self) -> None:
        fake_result = KnowledgeCaptureResult(
            project_id="proj-test",
            audit_path=Path("E:/KnowledgeHelper/source/proj-test/20260408-000000.md"),
            written_files=[Path("E:/KnowledgeHelper/knowledge_base/proj-test/00_project.md")],
            sync_response={"status": "ok"},
            warnings=["legacy"],
            mutation_result={"applied": True},
        )
        with patch("mcp_lightrag.mcp_tools.capture_tools.get_repo_root", return_value=Path("E:/KnowledgeHelper")):
            with patch("mcp_lightrag.mcp_tools.capture_tools.capture_project_bundle_text", return_value=fake_result):
                payload = kb_capture_project_bundle("proj-test", "# FILE: 00_project.md\n# Project\n", sync=True)

        self.assertEqual(
            set(payload),
            {
                "project_id",
                "audit_path",
                "written_files",
                "written_files_count",
                "warnings",
                "mutation_result",
                "sync_response",
                "auto_projection_refresh_executed",
                "auto_projection_repair_actions",
                "auto_projection_changed_files",
                "auto_rehydrate_executed",
                "auto_rehydrate_projection_path",
                "auto_rehydrate_updated_ai_files",
                "auto_rehydrate_error",
            },
        )
        self.assertEqual(payload["project_id"], "proj-test")
        self.assertEqual(payload["written_files_count"], 1)
        self.assertEqual(payload["warnings"], ["legacy"])
        self.assertEqual(payload["mutation_result"], {"applied": True})

    def test_apply_update_tool_reports_mutation_telemetry(self) -> None:
        fake_result = KnowledgeUpdateResult(
            project_id="proj-test",
            audit_path=Path("E:/KnowledgeHelper/source_updates/proj-test/20260410-000000.md"),
            written_files=[Path("E:/KnowledgeHelper/knowledge_base/proj-test/05_backlog.md")],
            sync_response={"status": "skipped"},
            warnings=[],
            mutation_result={"applied": True},
        )
        with patch("mcp_lightrag.mcp_tools.capture_tools.get_repo_root", return_value=Path("E:/KnowledgeHelper")):
            with patch("mcp_lightrag.mcp_tools.capture_tools.apply_knowledge_update_text", return_value=fake_result):
                payload = tool_kb_apply_update_bundle("proj-test", "# FILE: 05_backlog.md\n# Backlog\n")

        self.assertTrue(payload["mutation_applied"])
        self.assertEqual(payload["status_reason"], "mutation_applied")
        self.assertEqual(str(payload["audit_path"]).replace("\\", "/"), "E:/KnowledgeHelper/source_updates/proj-test/20260410-000000.md")

    def test_project_status_tool_uses_service_payload(self) -> None:
        fake_status = ProjectStatusResponse(
            project_id="proj-test",
            canonical_dir="knowledge_base/proj-test",
            canonical_exists=True,
            canonical_files_count=2,
            latest_source_audits=["source/proj-test/1.md"],
            latest_update_audits=["source_updates/proj-test/2.md"],
            sections=[],
            changed=ChangedFilesResponse(existing_file_sources=["proj-test/00_project.md"]),
        )
        with patch("mcp_lightrag.mcp_tools.read_tools.get_repo_root", return_value=Path("E:/KnowledgeHelper")):
            with patch("mcp_lightrag.mcp_tools.read_tools.build_project_status_payload", return_value=fake_status) as mocked:
                result = kb_project_status("proj-test", base_ref="HEAD~1")

        self.assertIs(result, fake_status)
        mocked.assert_called_once_with(Path("E:/KnowledgeHelper"), "proj-test", "HEAD~1")

    def test_bootstrap_and_reader_tools_route_to_deterministic_service(self) -> None:
        with patch("mcp_lightrag.mcp_tools.read_tools.build_bootstrap_projection_payload", return_value={"project_id": "proj-test"}) as bootstrap_mock:
            projection = kb_bootstrap_projection("proj-test")
        self.assertEqual(projection["project_id"], "proj-test")
        bootstrap_mock.assert_called_once_with("proj-test")

        with patch("mcp_lightrag.mcp_tools.read_tools.get_project_state_payload", return_value={"project_id": "proj-test", "exists": True}) as state_mock:
            state = kb_get_project_state("proj-test")
        self.assertEqual(state["project_id"], "proj-test")
        state_mock.assert_called_once_with("proj-test")

    def test_lightrag_tool_routing_stays_service_based(self) -> None:
        with patch("mcp_lightrag.mcp_tools.lightrag_tools.ingest_project", return_value={"status": "ok"}) as ingest_mock:
            result = lightrag_ingest_project("proj-test", wait_for_completion=False)
        self.assertEqual(result, {"status": "ok"})
        ingest_mock.assert_called_once_with(
            "proj-test",
            wait_for_completion=False,
            track_timeout_seconds=None,
            poll_interval_seconds=None,
        )

        with patch("mcp_lightrag.mcp_tools.lightrag_tools.sync_changed_project", return_value={"status": "ok"}) as sync_mock:
            result = lightrag_sync_changed_project("proj-test", base_ref="HEAD~2", wait_for_completion=False)
        self.assertEqual(result, {"status": "ok"})
        sync_mock.assert_called_once_with(
            "proj-test",
            base_ref="HEAD~2",
            wait_for_completion=False,
            pipeline_timeout_seconds=None,
            track_timeout_seconds=None,
            poll_interval_seconds=None,
        )
