from __future__ import annotations

from dataclasses import dataclass
import json
import os
import time
from typing import Any, Iterable

import httpx


class LightRAGError(RuntimeError):
    """Raised when the LightRAG API returns an error or invalid response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        path: str = "",
        response_text: str = "",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.path = path
        self.response_text = response_text


TERMINAL_TRACK_STATUSES = {
    "processed",
    "failed",
    "done",
    "completed",
    "success",
    "skipped",
    "finished",
    "docstatus.processed",
    "docstatus.failed",
    "docstatus.skipped",
}
NON_TERMINAL_TRACK_STATUSES = {
    "pending",
    "processing",
    "running",
    "queued",
    "in_progress",
    "busy",
    "docstatus.pending",
    "docstatus.processing",
}


def build_query_payload(
    query: str,
    *,
    mode: str = "mix",
    only_need_context: bool | None = None,
    response_type: str | None = None,
    top_k: int | None = None,
    chunk_top_k: int | None = None,
    max_total_tokens: int | None = None,
    include_references: bool = True,
    include_chunk_content: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "query": query,
        "mode": mode,
        "include_references": include_references,
        "include_chunk_content": include_chunk_content,
    }
    optional = {
        "only_need_context": only_need_context,
        "response_type": response_type,
        "top_k": top_k,
        "chunk_top_k": chunk_top_k,
        "max_total_tokens": max_total_tokens,
    }
    payload.update({key: value for key, value in optional.items() if value is not None})
    return payload


def build_ingest_payload(texts: list[str], file_sources: list[str]) -> dict[str, Any]:
    if len(texts) != len(file_sources):
        raise ValueError("texts and file_sources must have the same length")
    return {"texts": texts, "file_sources": file_sources}


def build_compact_query_options(
    *,
    detail_level: str = "minimal",
    max_facts: int | None = 5,
    max_refs: int | None = 5,
    include_quotes: bool = False,
    focus_ref_ids: list[str] | None = None,
) -> dict[str, Any]:
    options: dict[str, Any] = {
        "detail_level": detail_level,
        "include_quotes": include_quotes,
    }
    optional = {
        "max_facts": max_facts,
        "max_refs": max_refs,
        "focus_ref_ids": focus_ref_ids,
    }
    options.update({key: value for key, value in optional.items() if value is not None})
    return options


def build_entity_create_payload(entity_name: str, entity_data: dict[str, Any]) -> dict[str, Any]:
    return {"entity_name": entity_name, "entity_data": entity_data}


def build_relation_create_payload(source_entity: str, target_entity: str, relation_data: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_entity": source_entity,
        "target_entity": target_entity,
        "relation_data": relation_data,
    }


def summarize_track_statuses(payload: Any) -> dict[str, int]:
    counter: dict[str, int] = {}
    for status in _iter_track_status_strings(payload):
        counter[status] = counter.get(status, 0) + 1
    return dict(sorted(counter.items()))


def is_terminal_track_response(payload: Any, summary: dict[str, int] | None = None) -> bool:
    if summary is None:
        summary = summarize_track_statuses(payload)
    if summary:
        return all(status in TERMINAL_TRACK_STATUSES for status in summary)
    if isinstance(payload, dict):
        top_level_status = payload.get("status")
        if isinstance(top_level_status, str):
            normalized = top_level_status.strip().lower()
            if normalized in TERMINAL_TRACK_STATUSES:
                return True
            if normalized in NON_TERMINAL_TRACK_STATUSES:
                return False
        if isinstance(payload.get("busy"), bool):
            return not payload["busy"]
    return False


def build_track_progress_fingerprint(payload: Any) -> tuple[Any, ...]:
    if not isinstance(payload, dict):
        return ()
    documents = payload.get("documents")
    if not isinstance(documents, list):
        return ()
    fingerprint: list[tuple[str, str, str, str]] = []
    for item in documents:
        if not isinstance(item, dict):
            continue
        fingerprint.append(
            (
                str(item.get("id") or ""),
                str(item.get("status") or ""),
                str(item.get("updated_at") or ""),
                str(item.get("error_msg") or ""),
            )
        )
    return tuple(sorted(fingerprint))


def _iter_track_status_strings(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        top_level_status = value.get("status")
        if isinstance(top_level_status, str):
            normalized = top_level_status.strip().lower()
            if normalized:
                yield normalized

        status_summary = value.get("status_summary")
        if isinstance(status_summary, dict):
            for key, count in status_summary.items():
                if not isinstance(key, str) or not isinstance(count, int):
                    continue
                normalized = key.strip().lower()
                if normalized and count > 0:
                    for _ in range(count):
                        yield normalized

        documents = value.get("documents")
        if isinstance(documents, list):
            for item in documents:
                if not isinstance(item, dict):
                    continue
                status = item.get("status")
                if isinstance(status, str):
                    normalized = status.strip().lower()
                    if normalized:
                        yield normalized
        return


@dataclass(frozen=True)
class LightRAGClient:
    base_url: str
    timeout: float = 30.0
    status_timeout: float | None = None
    ingest_timeout: float | None = None
    query_timeout: float | None = None
    list_timeout: float | None = None
    delete_timeout: float | None = None
    allow_stale_track_completion: bool = True

    def _progress_enabled(self) -> bool:
        return os.environ.get("LIGHTRAG_PROGRESS_STDOUT", "").strip().lower() in {"1", "true", "yes", "on"}

    def _emit_progress(self, phase: str, **fields: Any) -> None:
        if not self._progress_enabled():
            return
        print(json.dumps({"event": "lightrag_wait", "phase": phase, **fields}, ensure_ascii=False), flush=True)

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        request_timeout: float | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"
        try:
            with httpx.Client(timeout=request_timeout if request_timeout is not None else self.timeout) as client:
                response = client.request(method, url, json=json)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            raise LightRAGError(
                f"LightRAG API returned HTTP {exc.response.status_code}: {exc.response.text}",
                status_code=exc.response.status_code,
                path=path,
                response_text=exc.response.text,
            ) from exc
        except httpx.HTTPError as exc:
            raise LightRAGError(f"LightRAG API request failed: {exc}", path=path) from exc
        except ValueError as exc:
            raise LightRAGError("LightRAG API returned non-JSON response", path=path) from exc

        if not isinstance(data, dict):
            raise LightRAGError("LightRAG API returned JSON that is not an object")
        return data

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health", request_timeout=self.status_timeout)

    def query(
        self,
        query: str,
        *,
        mode: str = "mix",
        only_need_context: bool | None = None,
        response_type: str | None = None,
        top_k: int | None = None,
        chunk_top_k: int | None = None,
        max_total_tokens: int | None = None,
        include_references: bool = True,
        include_chunk_content: bool = False,
    ) -> dict[str, Any]:
        payload = build_query_payload(
            query,
            mode=mode,
            only_need_context=only_need_context,
            response_type=response_type,
            top_k=top_k,
            chunk_top_k=chunk_top_k,
            max_total_tokens=max_total_tokens,
            include_references=include_references,
            include_chunk_content=include_chunk_content,
        )
        return self._request("POST", "/query", json=payload, request_timeout=self.query_timeout)

    def query_compact(
        self,
        query: str,
        *,
        mode: str = "mix",
        detail_level: str = "minimal",
        top_k: int | None = None,
        chunk_top_k: int | None = None,
        max_total_tokens: int | None = None,
        max_facts: int | None = 5,
        max_refs: int | None = 5,
        include_quotes: bool = False,
        include_references: bool = True,
        include_chunk_content: bool = False,
        focus_ref_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        raw_response = self.query(
            query,
            mode=mode,
            only_need_context=True,
            response_type="json",
            top_k=top_k,
            chunk_top_k=chunk_top_k,
            max_total_tokens=max_total_tokens,
            include_references=include_references,
            include_chunk_content=include_chunk_content,
        )
        return {
            "raw_response": raw_response,
            "compact_options": build_compact_query_options(
                detail_level=detail_level,
                max_facts=max_facts,
                max_refs=max_refs,
                include_quotes=include_quotes,
                focus_ref_ids=focus_ref_ids,
            ),
            "transport": {
                "query": query,
                "mode": mode,
                "response_type": "json",
                "only_need_context": True,
                "include_references": include_references,
                "include_chunk_content": include_chunk_content,
                "top_k": top_k,
                "chunk_top_k": chunk_top_k,
                "max_total_tokens": max_total_tokens,
            },
        }

    def ingest_texts(self, texts: list[str], file_sources: list[str]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/documents/texts",
            json=build_ingest_payload(texts, file_sources),
            request_timeout=self.ingest_timeout,
        )

    def create_entity(self, entity_name: str, entity_data: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/graph/entity/create",
            json=build_entity_create_payload(entity_name, entity_data),
            request_timeout=self.ingest_timeout,
        )

    def create_relation(self, source_entity: str, target_entity: str, relation_data: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/graph/relation/create",
            json=build_relation_create_payload(source_entity, target_entity, relation_data),
            request_timeout=self.ingest_timeout,
        )

    def delete_entity(self, entity_name: str) -> dict[str, Any]:
        return self._request(
            "DELETE",
            "/documents/delete_entity",
            json={"entity_name": entity_name},
            request_timeout=self.delete_timeout,
        )

    def get_graph(self, label: str, *, max_depth: int = 8, max_nodes: int = 5000) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/graphs?label={label}&max_depth={max_depth}&max_nodes={max_nodes}",
            request_timeout=self.status_timeout,
        )

    def list_documents(self, *, page_size: int = 200) -> list[dict[str, Any]]:
        documents: list[dict[str, Any]] = []
        page = 1
        while True:
            data = self._request(
                "POST",
                "/documents/paginated",
                json={
                    "page": page,
                    "page_size": page_size,
                    "sort_field": "file_path",
                    "sort_direction": "asc",
                },
                request_timeout=self.list_timeout,
            )
            page_documents = data.get("documents", [])
            if not isinstance(page_documents, list):
                raise LightRAGError("LightRAG document list response has invalid documents")
            documents.extend(page_documents)

            pagination = data.get("pagination", {})
            if not isinstance(pagination, dict) or not pagination.get("has_next"):
                break
            page += 1
        return documents

    def delete_documents(
        self,
        doc_ids: list[str],
        *,
        delete_file: bool = False,
        delete_llm_cache: bool = False,
    ) -> dict[str, Any]:
        if not doc_ids:
            return {"status": "skipped", "message": "No documents to delete", "doc_id": ""}
        return self._request(
            "DELETE",
            "/documents/delete_document",
            json={
                "doc_ids": doc_ids,
                "delete_file": delete_file,
                "delete_llm_cache": delete_llm_cache,
            },
            request_timeout=self.delete_timeout,
        )

    def wait_for_pipeline_idle(self, *, timeout_seconds: float = 120.0, interval_seconds: float = 3.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_seconds
        latest: dict[str, Any] = {}
        started = time.monotonic()
        poll_count = 0
        while time.monotonic() <= deadline:
            latest = self.pipeline_status()
            poll_count += 1
            self._emit_progress(
                "pipeline_status",
                poll_count=poll_count,
                elapsed_seconds=round(time.monotonic() - started, 2),
                busy=bool(latest.get("busy")),
                docs=latest.get("docs"),
                cur_batch=latest.get("cur_batch"),
                batchs=latest.get("batchs"),
                latest_message=str(latest.get("latest_message") or ""),
            )
            if not latest.get("busy"):
                self._emit_progress(
                    "pipeline_idle",
                    poll_count=poll_count,
                    elapsed_seconds=round(time.monotonic() - started, 2),
                    latest_message=str(latest.get("latest_message") or ""),
                )
                return latest
            time.sleep(interval_seconds)
        raise LightRAGError("Timed out waiting for LightRAG pipeline to become idle")

    def pipeline_status(self) -> dict[str, Any]:
        return self._request("GET", "/documents/pipeline_status", request_timeout=self.status_timeout)

    def track_status(self, track_id: str) -> dict[str, Any]:
        return self._request("GET", f"/documents/track_status/{track_id}", request_timeout=self.status_timeout)

    def wait_for_track_completion(
        self,
        track_id: str,
        *,
        timeout_seconds: float = 600.0,
        interval_seconds: float = 5.0,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_seconds
        latest: dict[str, Any] = {}
        stale_track_streak = 0
        last_fingerprint: tuple[Any, ...] = ()
        started = time.monotonic()
        poll_count = 0
        while time.monotonic() <= deadline:
            request_started = time.monotonic()
            self._emit_progress(
                "track_status_request_started",
                track_id=track_id,
                poll_count=poll_count + 1,
                elapsed_seconds=round(request_started - started, 2),
            )
            latest = self.track_status(track_id)
            request_finished = time.monotonic()
            poll_count += 1
            summary = summarize_track_statuses(latest)
            self._emit_progress(
                "track_status_response",
                track_id=track_id,
                poll_count=poll_count,
                request_started=round(request_started - started, 2),
                request_finished=round(request_finished - started, 2),
                request_duration_seconds=round(request_finished - request_started, 3),
                elapsed_seconds=round(request_finished - started, 2),
                stale_track_streak=stale_track_streak,
                status_summary=summary,
            )
            if is_terminal_track_response(latest, summary):
                self._emit_progress(
                    "track_terminal",
                    track_id=track_id,
                    poll_count=poll_count,
                    elapsed_seconds=round(request_finished - started, 2),
                    status_summary=summary,
                )
                return latest
            fingerprint = build_track_progress_fingerprint(latest)
            stale_track_streak = stale_track_streak + 1 if fingerprint and fingerprint == last_fingerprint else 1
            self._emit_progress(
                "track_status_non_terminal",
                track_id=track_id,
                poll_count=poll_count,
                elapsed_seconds=round(request_finished - started, 2),
                stale_track_streak=stale_track_streak,
                status_summary=summary,
            )
            if self.allow_stale_track_completion and stale_track_streak >= 3:
                self._emit_progress(
                    "track_assumed_complete",
                    track_id=track_id,
                    poll_count=poll_count,
                    elapsed_seconds=round(request_finished - started, 2),
                    status_summary=summary,
                    reason="stale_track_status",
                )
                return {
                    **latest,
                    "_completion_assumed": True,
                    "_completion_reason": "stale_track_status",
                }
            last_fingerprint = fingerprint
            time.sleep(interval_seconds)
        raise LightRAGError(f"Timed out waiting for LightRAG track to complete: {track_id}")
