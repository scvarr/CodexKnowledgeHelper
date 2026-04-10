from __future__ import annotations

import hashlib
from pathlib import Path
import re

from parse_kb_bundle import split_sections


_STATUS_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:status|СЃС‚Р°С‚СѓСЃ)\s*:\s*`?(?P<value>[\w-]+)`?\s*$",
    flags=re.IGNORECASE | re.MULTILINE,
)
_PRIORITY_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:priority|РїСЂРёРѕСЂРёС‚РµС‚)\s*:\s*`?(?P<value>[\w-]+)`?\s*$",
    flags=re.IGNORECASE | re.MULTILINE,
)
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", flags=re.MULTILINE)
_SECOND_LEVEL_RE = re.compile(r"^##\s+(.+?)\s*$", flags=re.MULTILINE)
_CONSTRAINT_RE = re.compile(r"(constraint|restriction|limit|РѕРіСЂР°РЅРёС‡)", flags=re.IGNORECASE)

_SECTION_FAMILY_PREFIXES = (
    "00_project",
    "03_decisions",
    "04_hypotheses",
    "05_backlog",
    "06_components",
    "07_links",
    "08_source_map",
    "09_bootstrap_projection",
    "graph_entities",
    "graph_relations",
)


def _extract_named_section(text: str, names: tuple[str, ...]) -> str:
    matches = list(_SECOND_LEVEL_RE.finditer(text))
    if not matches:
        return ""
    wanted = {name.lower() for name in names}
    for index, match in enumerate(matches):
        if match.group(1).strip().lower() not in wanted:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end].strip()
        if body:
            return _squash_text(body.splitlines()[0].strip())
    return ""


def _extract_record_title(text: str) -> str:
    match = _HEADING_RE.search(text)
    return _squash_text(match.group(1).strip()) if match else ""


def _extract_logical_id(text: str) -> str:
    match = _SECOND_LEVEL_RE.search(text)
    if not match:
        return ""
    heading = match.group(1).strip()
    return heading if re.match(r"^[A-Za-z0-9._-]+$", heading) else ""


def _extract_status(text: str) -> str:
    match = _STATUS_RE.search(text)
    return match.group("value").strip().lower() if match else ""


def _extract_priority(text: str) -> str:
    match = _PRIORITY_RE.search(text)
    return match.group("value").strip().lower() if match else ""


def _extract_constraint_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith(("- ", "* ")):
            body = stripped[2:].strip()
            if _CONSTRAINT_RE.search(body):
                lines.append(body)
    return lines


def _normalize_body(text: str) -> str:
    return text.strip()


def _default_status_for_table(table_name: str) -> str:
    return {
        "decisions": "accepted",
        "hypotheses": "proposed",
        "backlog_items": "proposed",
        "components": "active",
    }.get(table_name, "active")


def _section_family(file_source: str) -> str:
    rel_path = file_source.split("/", 1)[1]
    for prefix in _SECTION_FAMILY_PREFIXES:
        if rel_path == f"{prefix}.md" or rel_path.startswith(f"{prefix}/"):
            return prefix
    return rel_path.split("/", 1)[0]


def _stable_record_id(file_source: str, ordinal: int, prefix: str = "bundle") -> str:
    rel_path = file_source.split("/", 1)[1]
    stem = rel_path.replace("/", "_").replace(".md", "")
    return f"{prefix}-{stem}-{ordinal:03d}"


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _squash_text(text: str) -> str:
    return " ".join(text.split())


def _iter_section_records(file_source: str, content: str) -> list[tuple[str, str]]:
    rel_path = file_source.split("/", 1)[1]
    parts = split_sections(rel_path, content)
    if len(parts) == 1 and parts[0][0] == rel_path:
        return [(file_source, content)]
    project_id = file_source.split("/", 1)[0]
    return [(f"{project_id}/{name}", body) for name, body in parts]
