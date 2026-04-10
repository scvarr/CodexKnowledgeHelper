from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from parse_lightrag_bundle import maybe_split_files, parse_bundle, write_files

from .project import validate_project_id


SOURCE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
SOURCE_KINDS = {"dialog", "bundle", "code_summary"}


@dataclass(frozen=True)
class MergeSource:
    name: str
    kind: str
    text: str


@dataclass(frozen=True)
class ParsedMergeSource:
    name: str
    kind: str
    raw_path: Path
    draft_dir: Path | None
    parsed_files: list[Path]


@dataclass(frozen=True)
class MergeDraftResult:
    project_id: str
    merge_id: str
    merge_dir: Path
    sources_dir: Path
    drafts_dir: Path
    sources: list[ParsedMergeSource]


def validate_source_name(name: str) -> str:
    normalized = name.strip()
    if not SOURCE_NAME_RE.fullmatch(normalized):
        raise ValueError(f"Unsafe merge source name: {name}")
    return normalized


def parse_sources_json(sources_json: str) -> list[MergeSource]:
    try:
        data = json.loads(sources_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"sources_json must be valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("sources_json must be a JSON array")

    sources: list[MergeSource] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"source #{index} must be an object")
        name = validate_source_name(str(item.get("name", "")).strip())
        kind = str(item.get("kind", "")).strip()
        if kind not in SOURCE_KINDS:
            raise ValueError(f"source #{index} has unsupported kind: {kind}")
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"source #{index} must have non-empty text")
        sources.append(MergeSource(name=name, kind=kind, text=text))
    if not sources:
        raise ValueError("sources_json must contain at least one source")
    return sources


def create_merge_draft(
    *,
    repo_root: Path,
    project_id: str,
    sources_json: str,
    code_summary: str = "",
    timestamp: str | None = None,
) -> MergeDraftResult:
    safe_project_id = validate_project_id(project_id)
    merge_id = timestamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    merge_dir = repo_root / "source_merges" / safe_project_id / merge_id
    sources_dir = merge_dir / "sources"
    drafts_dir = merge_dir / "drafts"
    sources_dir.mkdir(parents=True, exist_ok=True)
    drafts_dir.mkdir(parents=True, exist_ok=True)

    sources = parse_sources_json(sources_json)
    if code_summary.strip():
        sources.append(MergeSource(name="code-summary", kind="code_summary", text=code_summary))

    parsed_sources: list[ParsedMergeSource] = []
    for source in sources:
        raw_path = sources_dir / f"{source.name}.md"
        raw_path.write_text(source.text, encoding="utf-8")

        parsed_files: list[Path] = []
        draft_dir: Path | None = None
        if source.kind == "bundle":
            draft_dir = drafts_dir / source.name
            files = maybe_split_files(parse_bundle(source.text), split=True)
            parsed_files = write_files(files, draft_dir, overwrite=False)

        parsed_sources.append(
            ParsedMergeSource(
                name=source.name,
                kind=source.kind,
                raw_path=raw_path,
                draft_dir=draft_dir,
                parsed_files=parsed_files,
            )
        )

    return MergeDraftResult(
        project_id=safe_project_id,
        merge_id=merge_id,
        merge_dir=merge_dir,
        sources_dir=sources_dir,
        drafts_dir=drafts_dir,
        sources=parsed_sources,
    )
