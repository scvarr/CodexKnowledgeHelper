from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil


class ScaffoldError(ValueError):
    """Raised when a scaffold cannot be safely planned or applied."""


@dataclass(frozen=True)
class ScaffoldFile:
    source: Path
    destination: Path
    exists: bool


def plan_scaffold_copy(template_dir: Path, target_dir: Path) -> list[ScaffoldFile]:
    if not template_dir.is_dir():
        raise ScaffoldError(f"template directory does not exist: {template_dir}")

    files = sorted(path for path in template_dir.rglob("*") if path.is_file())
    if not files:
        raise ScaffoldError(f"template directory contains no files: {template_dir}")

    return [
        ScaffoldFile(
            source=path,
            destination=target_dir / path.relative_to(template_dir),
            exists=(target_dir / path.relative_to(template_dir)).exists(),
        )
        for path in files
    ]


def apply_scaffold_copy(template_dir: Path, target_dir: Path, *, overwrite: bool = False) -> list[ScaffoldFile]:
    planned = plan_scaffold_copy(template_dir, target_dir)
    conflicts = [item.destination for item in planned if item.exists and not overwrite]
    if conflicts:
        joined = ", ".join(str(path) for path in conflicts[:5])
        raise ScaffoldError(f"target files already exist; pass overwrite=True to replace them: {joined}")

    for item in planned:
        item.destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item.source, item.destination)

    return planned
