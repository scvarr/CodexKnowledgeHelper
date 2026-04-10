"""Генерация AI-артефактов для текущего репозитория."""

from __future__ import annotations

import argparse
from pathlib import Path

from repo_map import build_repo_map, render_repo_map


def parse_args() -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(
        description="Сгенерировать RepoMap.md для AI-артефактов."
    )
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[1],
        type=Path,
        help="Корень репозитория. По умолчанию используется родитель scripts/.",
    )
    parser.add_argument(
        "--output",
        default=Path("ai/artifacts/RepoMap.md"),
        type=Path,
        help="Путь к итоговому RepoMap.md относительно корня репозитория.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Показать, что будет сделано, без записи файлов.",
    )
    return parser.parse_args()


def main() -> int:
    """Собрать и записать RepoMap.md."""
    args = parse_args()
    root = args.root.resolve()
    output_path = (root / args.output).resolve()
    artifacts_dir = output_path.parent

    if not root.exists():
        print(f"[ERROR] Корень репозитория не найден: {root}")
        return 1

    if not artifacts_dir.exists():
        print(f"[ERROR] Каталог артефактов не найден: {artifacts_dir}")
        return 1

    repo_map = build_repo_map(root)
    content = render_repo_map(repo_map)

    if args.dry_run:
        print("[DRY-RUN] Будет обновлён файл:")
        print(f"  - {output_path}")
        print("[DRY-RUN] Предпросмотр первых строк:")
        preview = "\n".join(content.splitlines()[:20])
        print(preview)
        return 0

    output_path.write_text(content, encoding="utf-8")
    print(f"[OK] RepoMap обновлён: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
