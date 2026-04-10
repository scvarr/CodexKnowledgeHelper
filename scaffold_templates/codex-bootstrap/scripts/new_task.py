"""Создание локальной рабочей карточки задачи и обновление индексного файла."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


STATUS_TO_INDEX = {
    "backlog": "backlog.md",
    "active": "active.md",
    "done": "done.md",
}

TRANSLIT_MAP = {
    "а": "a",
    "б": "b",
    "в": "v",
    "г": "g",
    "д": "d",
    "е": "e",
    "ё": "e",
    "ж": "zh",
    "з": "z",
    "и": "i",
    "й": "y",
    "к": "k",
    "л": "l",
    "м": "m",
    "н": "n",
    "о": "o",
    "п": "p",
    "р": "r",
    "с": "s",
    "т": "t",
    "у": "u",
    "ф": "f",
    "х": "h",
    "ц": "ts",
    "ч": "ch",
    "ш": "sh",
    "щ": "sch",
    "ъ": "",
    "ы": "y",
    "ь": "",
    "э": "e",
    "ю": "yu",
    "я": "ya",
}


def parse_args() -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(description="Создать новую рабочую карточку задачи.")
    parser.add_argument("--title", required=True, help="Название задачи.")
    parser.add_argument(
        "--status",
        choices=sorted(STATUS_TO_INDEX),
        default="backlog",
        help="Начальный статус задачи.",
    )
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
    """Создать рабочую карточку задачи и обновить индекс."""
    args = parse_args()
    root = args.root.resolve()
    tasks_dir = root / "ai" / "tasks"
    items_dir = tasks_dir / "items"

    if not items_dir.exists():
        print(f"[ERROR] Каталог задач не найден: {items_dir}")
        return 1

    next_number = _find_next_number(items_dir.glob("TASK-*.md"))
    slug = _slugify(args.title)
    task_id = f"TASK-{next_number:04d}-{slug}"
    task_path = items_dir / f"{task_id}.md"
    index_path = tasks_dir / STATUS_TO_INDEX[args.status]

    task_content = _render_task(task_id, args.title, args.status)
    index_content = _update_index(index_path.read_text(encoding="utf-8"), task_id, args.title)

    if args.dry_run:
        print("[DRY-RUN] Будут выполнены действия:")
        print(f"  - создать {task_path}")
        print(f"  - обновить {index_path}")
        return 0

    if task_path.exists():
        print(f"[ERROR] Файл задачи уже существует: {task_path}")
        return 1

    task_path.write_text(task_content, encoding="utf-8")
    index_path.write_text(index_content, encoding="utf-8")
    print(f"[OK] Создана задача: {task_path}")
    print(f"[OK] Обновлён индекс: {index_path}")
    return 0


def _find_next_number(paths) -> int:
    numbers = []
    for path in paths:
        match = re.match(r"TASK-(\d{4})-", path.name)
        if match:
            numbers.append(int(match.group(1)))
    return (max(numbers) + 1) if numbers else 1


def _slugify(title: str) -> str:
    transliterated = "".join(TRANSLIT_MAP.get(char, char) for char in title.lower())
    cleaned = re.sub(r"[^a-z0-9]+", "-", transliterated)
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned or "task"


def _render_task(task_id: str, title: str, status: str) -> str:
    return (
        "# Задача\n\n"
        f"- ID: `{task_id}`\n"
        f"- Название: `{title}`\n"
        "- Цель: `TODO`\n"
        "- Ограничения: `TODO`\n"
        "- Результат: `TODO`\n"
        "- Артефакты для обновления: `TODO`\n"
        f"- Статус: `{status}`\n"
        "- Роль: `working_copy`\n\n"
        "## Примечание\n\n"
        "Эта карточка хранит локальную рабочую проекцию задачи. Долговременная память по задаче должна быть синхронизирована в KB.\n"
    )


def _update_index(content: str, task_id: str, title: str) -> str:
    entry = f"- [{task_id}](items/{task_id}.md) — {title}"
    lines = content.splitlines()
    if entry in lines:
        return content

    todo_line = "- TODO: добавить ссылки на карточки задач."
    if todo_line in lines:
        index = lines.index(todo_line)
        lines[index] = entry
    else:
        lines.append(entry)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
