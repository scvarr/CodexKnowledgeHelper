"""Создание локального ADR как рабочей копии или экспортированной проекции."""

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path


def parse_args() -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(description="Создать новый локальный ADR по шаблону.")
    parser.add_argument("--title", required=True, help="Название ADR.")
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[1],
        type=Path,
        help="Корень репозитория. По умолчанию используется родитель scripts/.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Показать, что будет сделано, без записи файлов.",
    )
    return parser.parse_args()


def main() -> int:
    """Создать новый локальный ADR, не перезаписывая существующие файлы."""
    args = parse_args()
    root = args.root.resolve()
    adr_dir = root / "ai" / "adr"

    if not adr_dir.exists():
        print(f"[ERROR] Каталог ADR не найден: {adr_dir}")
        return 1

    next_number = _find_next_number(adr_dir.glob("ADR-*.md"))
    slug = _slugify(args.title)
    adr_name = f"ADR-{next_number:04d}-{slug}"
    adr_path = adr_dir / f"{adr_name}.md"
    content = _render_adr(adr_name)

    if args.dry_run:
        print("[DRY-RUN] Будут выполнены действия:")
        print(f"  - создать {adr_path}")
        return 0

    if adr_path.exists():
        print(f"[ERROR] Файл ADR уже существует: {adr_path}")
        return 1

    adr_path.write_text(content, encoding="utf-8")
    print(f"[OK] Создан ADR: {adr_path}")
    return 0


def _find_next_number(paths) -> int:
    numbers = []
    for path in paths:
        match = re.match(r"ADR-(\d{4})-", path.name)
        if match:
            numbers.append(int(match.group(1)))
    return (max(numbers) + 1) if numbers else 1


def _slugify(title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", title.lower())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned or "decision"


def _render_adr(adr_name: str) -> str:
    return (
        f"# {adr_name}\n\n"
        "- Статус: `proposed`\n"
        f"- Дата: `{date.today().isoformat()}`\n\n"
        "- Роль: `working_copy | exported_view`\n\n"
        "## Контекст\n\n"
        "TODO\n\n"
        "## Решение\n\n"
        "TODO\n\n"
        "## Последствия\n\n"
        "TODO\n"
    )


if __name__ == "__main__":
    raise SystemExit(main())
