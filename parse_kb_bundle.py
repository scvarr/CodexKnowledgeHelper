#!/usr/bin/env python3
"""
Утилита разбирает текст, в котором файлы выведены блоками вида:

# FILE: 00_project.md
<content>

# FILE: 03_decisions.md
<content>

...и сохраняет каждый блок в отдельный файл.

Подходит для подготовки набора файлов KnowledgeHelper из ответа LLM.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

FILE_HEADER_RE = re.compile(r"^# FILE:\s*(.+?)\s*$", re.MULTILINE)
SECTION_HEADER_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
SECTION_SPLITTABLE_STEMS = {
    "03_decisions",
    "04_hypotheses",
    "05_backlog",
    "06_components",
    "07_links",
    "08_source_map",
    "graph_entities",
    "graph_relations",
}

_UTF8_BOM = "\ufeff"


def normalize_bundle_text(text: str) -> Tuple[str, List[str]]:
    """Normalize incoming bundle text and return warnings for recoverable issues."""
    warnings: List[str] = []
    if text.startswith(_UTF8_BOM):
        text = text[len(_UTF8_BOM) :]
        warnings.append("Input bundle had UTF-8 BOM at start; normalized to UTF-8 without BOM.")
    return text, warnings


def parse_bundle(text: str) -> List[Tuple[str, str]]:
    """Разобрать текстовый bundle на список (filename, content)."""
    text, _ = normalize_bundle_text(text)
    matches = list(FILE_HEADER_RE.finditer(text))
    if not matches:
        raise ValueError(
            "Не найдено ни одного блока '# FILE: <имя_файла>'. "
            "Проверь входной текст."
        )

    result: List[Tuple[str, str]] = []
    for i, match in enumerate(matches):
        filename = match.group(1).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip("\n\r ") + "\n"
        result.append((filename, content))
    return result


def sanitize_relative_path(raw_name: str) -> Path:
    """
    Превратить имя файла в безопасительный относительный путь.
    Поддерживаем вложенные каталоги, но запрещаем выход наружу через '..'.
    """
    raw_name = raw_name.strip().replace("\\", "/")
    if not raw_name:
        raise ValueError("Пустое имя файла в заголовке '# FILE:'")

    path = Path(raw_name)
    if path.is_absolute():
        raise ValueError(f"Абсолютные пути запрещены: {raw_name}")
    if any(part == ".." for part in path.parts):
        raise ValueError(f"Недопустимый путь с '..': {raw_name}")
    return path


def split_sections(filename: str, content: str) -> List[Tuple[str, str]]:
    """Split selected markdown files into stable per-section files."""
    rel_path = sanitize_relative_path(filename)
    if rel_path.suffix.lower() != ".md" or rel_path.stem not in SECTION_SPLITTABLE_STEMS:
        return [(filename, content)]

    matches = list(SECTION_HEADER_RE.finditer(content))
    if not matches:
        return [(filename, content)]

    title = content[: matches[0].start()].strip()
    title_prefix = f"{title}\n\n" if title else ""
    section_dir = rel_path.with_suffix("")

    result: List[Tuple[str, str]] = []
    for index, match in enumerate(matches, start=1):
        end = matches[index].start() if index < len(matches) else len(content)
        section = content[match.start() : end].strip("\n\r ") + "\n"
        section_name = (section_dir / f"{index:03d}.md").as_posix()
        result.append((section_name, title_prefix + section))
    return result


def maybe_split_files(files: List[Tuple[str, str]], split: bool) -> List[Tuple[str, str]]:
    if not split:
        return files

    result: List[Tuple[str, str]] = []
    for filename, content in files:
        result.extend(split_sections(filename, content))
    return result


def write_files(files: List[Tuple[str, str]], output_dir: Path, overwrite: bool) -> List[Path]:
    """Записать список файлов в output_dir."""
    written: List[Path] = []
    output_dir.mkdir(parents=True, exist_ok=True)

    for raw_name, content in files:
        rel_path = sanitize_relative_path(raw_name)
        dst = output_dir / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)

        if dst.exists() and not overwrite:
            raise FileExistsError(
                f"Файл уже существует: {dst}. Добавь --overwrite, если нужно перезаписать."
            )

        dst.write_text(content, encoding="utf-8")
        written.append(dst)

    return written


def build_report(written: List[Path], output_dir: Path) -> str:
    lines = [f"Создано файлов: {len(written)}", f"Каталог: {output_dir.resolve()}", ""]
    for path in written:
        try:
            rel = path.relative_to(output_dir)
        except ValueError:
            rel = path
        lines.append(f"- {rel}")
    return "\n".join(lines)


def load_input(args: argparse.Namespace) -> str:
    if args.input_file:
        return Path(args.input_file).read_text(encoding="utf-8")
    if args.stdin:
        return sys.stdin.read()
    if args.text:
        return args.text
    raise ValueError(
        "Нужно передать один источник ввода: --input-file, --stdin или --text."
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Разобрать bundle с блоками '# FILE:' и сохранить файлы на диск."
    )
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "--input-file",
        help="Путь к txt/md-файлу с bundle-ответом модели.",
    )
    input_group.add_argument(
        "--stdin",
        action="store_true",
        help="Читать bundle из stdin. Удобно для pipe.",
    )
    input_group.add_argument(
        "--text",
        help="Передать bundle прямо строкой в аргументе командной строки.",
    )

    parser.add_argument(
        "--output-dir",
        required=True,
        help="Каталог, куда будут записаны разобранные файлы.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Разрешить перезапись существующих файлов.",
    )
    parser.add_argument(
        "--split-sections",
        action="store_true",
        help="Разбить поддерживаемые markdown-файлы на подпапки с отдельными файлами по разделам ##.",
    )
    parser.add_argument(
        "--print-report",
        action="store_true",
        help="После записи вывести краткий отчет по созданным файлам.",
    )
    return parser


def main() -> int:
    parser = make_parser()
    args = parser.parse_args()

    try:
        text = load_input(args)
        files = maybe_split_files(parse_bundle(text), split=args.split_sections)
        written = write_files(files, Path(args.output_dir), overwrite=args.overwrite)
        if args.print_report:
            print(build_report(written, Path(args.output_dir)))
        return 0
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
