#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Callable

from mcp_lightrag.services.mutation_apply_service import KnowledgeUpdateResult, apply_knowledge_update_text


def apply_knowledge_update(
    *,
    repo_root: Path,
    project_id: str,
    input_file: Path,
    sync: bool = False,
    timestamp: str | None = None,
    sync_func: Callable[[str], dict[str, Any]] | None = None,
) -> KnowledgeUpdateResult:
    text = input_file.read_text(encoding="utf-8")
    return apply_knowledge_update_text(
        repo_root=repo_root,
        project_id=project_id,
        bundle_text=text,
        sync=sync,
        timestamp=timestamp,
        sync_func=sync_func,
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Apply a KnowledgeHelper update bundle with changed # FILE blocks."
    )
    parser.add_argument("--project-id", required=True, help="Canonical project id under knowledge_base.")
    parser.add_argument("--input-file", required=True, help="Path to update bundle.")
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Run lightrag_sync_changed_project after writing canonical files.",
    )
    return parser


def main() -> int:
    parser = make_parser()
    args = parser.parse_args()
    try:
        result = apply_knowledge_update(
            repo_root=Path.cwd(),
            project_id=args.project_id,
            input_file=Path(args.input_file),
            sync=args.sync,
        )
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    print(f"project_id: {result.project_id}")
    print(f"audit_path: {result.audit_path}")
    print(f"written_files: {len(result.written_files)}")
    for path in result.written_files:
        print(f"- {path}")
    if result.sync_response is not None:
        print(f"sync_status: {result.sync_response.get('ingest_response', {}).get('status')}")
        print(f"track_id: {result.sync_response.get('ingest_response', {}).get('track_id')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
