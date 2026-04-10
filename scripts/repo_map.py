"""Логика построения и рендеринга карты репозитория."""

from __future__ import annotations

from pathlib import Path


DEFAULT_EXCLUDES = {
    ".git",
    ".idea",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
}


def build_repo_map(root: Path, excludes: set[str] | None = None) -> dict:
    """Собрать структуру репозитория для последующего рендера."""
    excludes = DEFAULT_EXCLUDES | set(excludes or set())
    tree = _walk_directory(root, root, excludes)
    top_level_notes = _collect_top_level_notes(root, excludes)
    return {
        "root_name": root.name,
        "tree": tree,
        "top_level_notes": top_level_notes,
    }


def render_repo_map(repo_map: dict) -> str:
    """Преобразовать структуру репозитория в Markdown."""
    lines = [
        "# RepoMap",
        "",
        "## Формат",
        "",
        "- Дерево файлов.",
        "- Краткое назначение ключевых директорий.",
        "- TODO-секции для будущего расширения.",
        "- Без перегруза деталями, с сохранением читаемости.",
        "",
        "## Дерево",
        "",
        "```text",
    ]
    lines.extend(_render_tree(repo_map["tree"]))
    lines.extend(
        [
            "```",
            "",
            "## Ключевые директории",
            "",
        ]
    )
    if repo_map["top_level_notes"]:
        for name, description in repo_map["top_level_notes"]:
            lines.append(f"- `{name}` — {description}")
    else:
        lines.append("- TODO: добавить краткие назначения.")
    lines.extend(
        [
            "",
            "## TODO",
            "",
            "- Добавить заметки по нетривиальным зонам репозитория.",
            "- Обновлять после структурных изменений.",
            "- Не превращать карту в подробную документацию.",
        ]
    )
    return "\n".join(lines) + "\n"


def _walk_directory(current: Path, root: Path, excludes: set[str]) -> list[dict]:
    nodes: list[dict] = []
    entries = sorted(
        (
            entry
            for entry in current.iterdir()
            if entry.name not in excludes and not _is_ignored(entry, root)
        ),
        key=lambda item: (not item.is_dir(), item.name.lower()),
    )
    for entry in entries:
        node = {"name": entry.name, "type": "dir" if entry.is_dir() else "file"}
        if entry.is_dir():
            node["children"] = _walk_directory(entry, root, excludes)
        nodes.append(node)
    return nodes


def _is_ignored(path: Path, root: Path) -> bool:
    relative_parts = path.relative_to(root).parts
    return any(part.endswith(".pyc") for part in relative_parts)


def _collect_top_level_notes(root: Path, excludes: set[str]) -> list[tuple[str, str]]:
    notes: list[tuple[str, str]] = []
    descriptions = {
        "ai": "контекст, задачи, артефакты и шаблоны для AI-assisted работы",
        "docs": "краткие инструкции по процессу и модели работы",
        "scripts": "служебные CLI-скрипты для поддержки bootstrap",
        "skills": "прикладные навыки для типовых AI-процедур",
        "AGENTS.md": "короткие правила работы в репозитории",
        "README_AI.md": "быстрый вход в AI-структуру проекта",
    }
    for entry in sorted(root.iterdir(), key=lambda item: item.name.lower()):
        if entry.name in excludes or _is_ignored(entry, root):
            continue
        description = descriptions.get(entry.name)
        if description:
            notes.append((entry.name, description))
    return notes


def _render_tree(nodes: list[dict], prefix: str = "") -> list[str]:
    lines: list[str] = []
    for index, node in enumerate(nodes):
        is_last = index == len(nodes) - 1
        branch = "\\-- " if is_last else "+-- "
        suffix = "/" if node["type"] == "dir" else ""
        lines.append(f"{prefix}{branch}{node['name']}{suffix}")
        if node["type"] == "dir":
            extension = "    " if is_last else "|   "
            lines.extend(_render_tree(node.get("children", []), prefix + extension))
    return lines
