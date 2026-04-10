from __future__ import annotations

import argparse
from pathlib import Path


UTF8_BOM = b"\xef\xbb\xbf"
DEFAULT_GLOBS = ("*.md", "*.json", "*.toml", "*.yml", "*.yaml", "*.py")


def find_bom_files(root: Path, globs: tuple[str, ...]) -> list[Path]:
    matches: list[Path] = []
    seen: set[Path] = set()
    for pattern in globs:
        for path in root.rglob(pattern):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            try:
                with path.open("rb") as fh:
                    prefix = fh.read(3)
            except OSError:
                continue
            if prefix == UTF8_BOM:
                matches.append(path)
    return sorted(matches)


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect UTF-8 BOM in text artifacts.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Root path to scan.")
    parser.add_argument("--patterns", nargs="*", default=list(DEFAULT_GLOBS), help="Glob patterns to scan.")
    args = parser.parse_args()

    root = args.root.resolve()
    files = find_bom_files(root, tuple(args.patterns))
    if not files:
        print("No UTF-8 BOM files found.")
        return 0

    print(f"UTF-8 BOM files found: {len(files)}")
    for path in files:
        print(path.as_posix())
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

