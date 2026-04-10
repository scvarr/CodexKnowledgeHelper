"""Тонкая CLI-обёртка для обновления RepoMap."""

from __future__ import annotations

import argparse
from pathlib import Path

from repo_map import build_repo_map, render_repo_map


def parse_args() -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(description="Обновить ai/artifacts/RepoMap.md.")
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
        help="Путь к RepoMap.md относительно корня репозитория.",
    )
    return parser.parse_args()


def main() -> int:
    """Обновить RepoMap.md через общую логику repo_map.py."""
    args = parse_args()
    root = args.root.resolve()
    output_path = (root / args.output).resolve()

    if not root.exists():
        print(f"[ERROR] Корень репозитория не найден: {root}")
        return 1

    if not output_path.parent.exists():
        print(f"[ERROR] Каталог для RepoMap не найден: {output_path.parent}")
        return 1

    output_path.write_text(render_repo_map(build_repo_map(root)), encoding="utf-8")
    print(f"[OK] RepoMap обновлён: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
