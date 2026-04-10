from __future__ import annotations

import unittest

from mcp_lightrag.client import (
    LightRAGError,
    LightRAGClient,
    build_compact_query_options,
    build_entity_create_payload,
    build_relation_create_payload,
    build_track_progress_fingerprint,
    build_ingest_payload,
    build_query_payload,
    is_terminal_track_response,
    summarize_track_statuses,
)


class ClientPayloadTests(unittest.TestCase):
    def test_build_query_payload_omits_none_values(self) -> None:
        payload = build_query_payload(
            "project context",
            only_need_context=True,
            top_k=None,
            chunk_top_k=3,
            include_chunk_content=True,
        )

        self.assertEqual(payload["query"], "project context")
        self.assertEqual(payload["mode"], "mix")
        self.assertTrue(payload["only_need_context"])
        self.assertEqual(payload["chunk_top_k"], 3)
        self.assertNotIn("top_k", payload)

    def test_build_ingest_payload_requires_aligned_sources(self) -> None:
        with self.assertRaises(ValueError):
            build_ingest_payload(["text"], [])

    def test_build_ingest_payload_uses_lightrag_texts_shape(self) -> None:
        payload = build_ingest_payload(["body"], ["proj/00_project.md"])

        self.assertEqual(payload, {"texts": ["body"], "file_sources": ["proj/00_project.md"]})

    def test_build_compact_query_options_omits_none_values(self) -> None:
        options = build_compact_query_options(
            detail_level="expanded",
            max_facts=None,
            max_refs=3,
            focus_ref_ids=["ref-2"],
        )

        self.assertEqual(options["detail_level"], "expanded")
        self.assertEqual(options["max_refs"], 3)
        self.assertEqual(options["focus_ref_ids"], ["ref-2"])
        self.assertNotIn("max_facts", options)

    def test_build_compact_query_options_uses_compact_defaults(self) -> None:
        options = build_compact_query_options()

        self.assertEqual(
            options,
            {
                "detail_level": "minimal",
                "include_quotes": False,
                "max_facts": 5,
                "max_refs": 5,
            },
        )

    def test_build_entity_create_payload_uses_graph_shape(self) -> None:
        payload = build_entity_create_payload("proj-test::entity", {"entity_type": "COMPONENT"})

        self.assertEqual(
            payload,
            {"entity_name": "proj-test::entity", "entity_data": {"entity_type": "COMPONENT"}},
        )

    def test_build_relation_create_payload_uses_graph_shape(self) -> None:
        payload = build_relation_create_payload("proj-test::a", "proj-test::b", {"relation_type": "uses"})

        self.assertEqual(
            payload,
            {
                "source_entity": "proj-test::a",
                "target_entity": "proj-test::b",
                "relation_data": {"relation_type": "uses"},
            },
        )

    def test_summarize_track_statuses_handles_docstatus_summary(self) -> None:
        payload = {"status_summary": {"DocStatus.PROCESSED": 3}}

        summary = summarize_track_statuses(payload)

        self.assertEqual(summary, {"docstatus.processed": 3})

    def test_is_terminal_track_response_accepts_docstatus_terminal(self) -> None:
        payload = {"status_summary": {"DocStatus.PROCESSED": 3}}

        self.assertTrue(is_terminal_track_response(payload))

    def test_summarize_track_statuses_ignores_metadata_integer_fields(self) -> None:
        payload = {
            "documents": [
                {
                    "id": "doc-1",
                    "status": "processed",
                    "metadata": {
                        "processing_start_time": 1775566274,
                        "processing_end_time": 1775566307,
                    },
                }
            ],
            "status_summary": {"DocStatus.PROCESSED": 1},
        }

        summary = summarize_track_statuses(payload)

        self.assertEqual(summary, {"docstatus.processed": 1, "processed": 1})
        self.assertNotIn("processing_start_time", summary)
        self.assertNotIn("processing_end_time", summary)

    def test_is_terminal_track_response_accepts_processed_documents_with_metadata(self) -> None:
        payload = {
            "documents": [
                {
                    "id": f"doc-{index}",
                    "status": "processed",
                    "metadata": {
                        "processing_start_time": 1775566274 + index,
                        "processing_end_time": 1775566307 + index,
                    },
                }
                for index in range(31)
            ],
            "status_summary": {"DocStatus.PROCESSED": 31},
        }

        summary = summarize_track_statuses(payload)

        self.assertTrue(is_terminal_track_response(payload, summary))
        self.assertEqual(summary["docstatus.processed"], 31)
        self.assertEqual(summary["processed"], 31)
        self.assertNotIn("processing_start_time", summary)

    def test_is_terminal_track_response_rejects_mixed_processed_and_pending_documents(self) -> None:
        payload = {
            "documents": [
                {"id": "doc-1", "status": "processed", "metadata": {"processing_start_time": 1}},
                {"id": "doc-2", "status": "pending", "metadata": {"processing_start_time": 2}},
            ],
            "status_summary": {"DocStatus.PROCESSED": 1, "DocStatus.PENDING": 1},
        }

        summary = summarize_track_statuses(payload)

        self.assertFalse(is_terminal_track_response(payload, summary))
        self.assertEqual(summary["docstatus.pending"], 1)
        self.assertEqual(summary["pending"], 1)

    def test_build_track_progress_fingerprint_uses_status_and_timestamps(self) -> None:
        payload = {
            "documents": [
                {"id": "b", "status": "processing", "updated_at": "2026-04-07T09:40:20Z", "error_msg": None},
                {"id": "a", "status": "processed", "updated_at": "2026-04-07T09:40:21Z", "error_msg": ""},
            ]
        }

        self.assertEqual(
            build_track_progress_fingerprint(payload),
            (
                ("a", "processed", "2026-04-07T09:40:21Z", ""),
                ("b", "processing", "2026-04-07T09:40:20Z", ""),
            ),
        )

    def test_wait_for_track_completion_returns_when_pipeline_idle_and_track_stale(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(base_url="http://example.test", timeout=1.0)
                self.track_calls = 0

            def track_status(self, track_id: str) -> dict[str, object]:
                self.track_calls += 1
                return {
                    "track_id": track_id,
                    "documents": [
                        {
                            "id": "doc-1",
                            "status": "processing",
                            "updated_at": "2026-04-07T09:40:20Z",
                            "error_msg": None,
                        }
                    ],
                    "status_summary": {"DocStatus.PROCESSING": 1},
                }

            def pipeline_status(self) -> dict[str, object]:
                raise AssertionError("pipeline_status should not be called for stale-track fallback")

        client = FakeClient()

        result = client.wait_for_track_completion("insert_test", timeout_seconds=1.0, interval_seconds=0.0)

        self.assertTrue(result["_completion_assumed"])
        self.assertEqual(result["_completion_reason"], "stale_track_status")
        self.assertEqual(client.track_calls, 3)

    def test_wait_for_track_completion_strict_mode_times_out_instead_of_assuming_completion(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(base_url="http://example.test", timeout=1.0, allow_stale_track_completion=False)

            def track_status(self, track_id: str) -> dict[str, object]:
                return {
                    "track_id": track_id,
                    "documents": [
                        {
                            "id": "doc-1",
                            "status": "processing",
                            "updated_at": "2026-04-07T09:40:20Z",
                            "error_msg": None,
                        }
                    ],
                    "status_summary": {"DocStatus.PROCESSING": 1},
                }

        client = FakeClient()

        with self.assertRaises(LightRAGError):
            client.wait_for_track_completion("insert_test", timeout_seconds=0.0, interval_seconds=0.0)

    def test_wait_for_track_completion_returns_terminal_track_without_assumption(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(base_url="http://example.test", timeout=1.0)

            def track_status(self, track_id: str) -> dict[str, object]:
                return {
                    "track_id": track_id,
                    "documents": [{"id": "doc-1", "status": "processed"}],
                    "status_summary": {"DocStatus.PROCESSED": 1},
                }

            def pipeline_status(self) -> dict[str, object]:
                raise AssertionError("pipeline_status should not be called for terminal tracks")

        client = FakeClient()

        result = client.wait_for_track_completion("insert_test", timeout_seconds=1.0, interval_seconds=0.0)

        self.assertNotIn("_completion_assumed", result)

    def test_ingest_texts_uses_ingest_timeout_override(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(
                    base_url="http://example.test",
                    timeout=30.0,
                    ingest_timeout=180.0,
                    status_timeout=5.0,
                )
                self.calls: list[dict[str, object]] = []

            def _request(self, method: str, path: str, *, json=None, request_timeout=None):  # type: ignore[override]
                self.calls.append(
                    {"method": method, "path": path, "json": json, "request_timeout": request_timeout}
                )
                return {"status": "success", "track_id": "insert_test"}

        client = FakeClient()
        client.ingest_texts(["body"], ["proj-test/00_project.md"])

        self.assertEqual(client.calls[0]["path"], "/documents/texts")
        self.assertEqual(client.calls[0]["request_timeout"], 180.0)

    def test_status_endpoints_use_status_timeout_override(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(
                    base_url="http://example.test",
                    timeout=30.0,
                    ingest_timeout=180.0,
                    status_timeout=5.0,
                )
                self.calls: list[dict[str, object]] = []

            def _request(self, method: str, path: str, *, json=None, request_timeout=None):  # type: ignore[override]
                self.calls.append(
                    {"method": method, "path": path, "json": json, "request_timeout": request_timeout}
                )
                return {"busy": False} if "pipeline_status" in path else {"status_summary": {"DocStatus.PROCESSED": 1}}

        client = FakeClient()
        client.pipeline_status()
        client.track_status("insert_test")

        self.assertEqual(client.calls[0]["request_timeout"], 5.0)
        self.assertEqual(client.calls[1]["request_timeout"], 5.0)

    def test_graph_endpoints_use_expected_paths(self) -> None:
        class FakeClient(LightRAGClient):
            def __init__(self) -> None:
                super().__init__(
                    base_url="http://example.test",
                    timeout=30.0,
                    ingest_timeout=180.0,
                    status_timeout=5.0,
                    delete_timeout=9.0,
                )
                self.calls: list[dict[str, object]] = []

            def _request(self, method: str, path: str, *, json=None, request_timeout=None):  # type: ignore[override]
                self.calls.append(
                    {"method": method, "path": path, "json": json, "request_timeout": request_timeout}
                )
                return {"status": "ok"}

        client = FakeClient()
        client.create_entity("proj-test::entity", {"entity_type": "COMPONENT"})
        client.create_relation("proj-test::a", "proj-test::b", {"relation_type": "uses"})
        client.delete_entity("proj-test::entity")
        client.get_graph("proj-test::__root__")

        self.assertEqual(client.calls[0]["path"], "/graph/entity/create")
        self.assertEqual(client.calls[1]["path"], "/graph/relation/create")
        self.assertEqual(client.calls[2]["path"], "/documents/delete_entity")
        self.assertTrue(str(client.calls[3]["path"]).startswith("/graphs?label=proj-test::__root__"))


if __name__ == "__main__":
    unittest.main()
