"""Thin wrapper around bootstrap_workspace rehydrate for file-first projection input."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

from bootstrap_workspace import validate_projection_payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rehydrate a local KB-first workspace from a BootstrapProjection JSON file."
    )
    parser.add_argument(
        "--projection-file",
        type=Path,
        required=True,
        help="Path to the BootstrapProjection JSON file.",
    )
    parser.add_argument(
        "--root",
        default=Path(__file__).resolve().parents[1],
        type=Path,
        help="Workspace root. Defaults to the parent of scripts/.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    projection_file = args.projection_file.resolve()
    root = args.root.resolve()

    if not projection_file.is_file():
        print(f"[ERROR] Projection file does not exist: {projection_file}")
        return 1

    try:
        projection = json.loads(projection_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[ERROR] Invalid projection JSON: {exc.msg}")
        return 1

    try:
        validate_projection_payload(projection, require_rehydrate_mode=True)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1

    command = [
        "python",
        str(Path(__file__).with_name("bootstrap_workspace.py")),
        "--root",
        str(root),
        "rehydrate",
        "--projection-file",
        str(projection_file),
    ]
    completed = subprocess.run(command, text=True, encoding="utf-8", capture_output=True)
    if completed.stdout:
        print(completed.stdout, end="")
    if completed.returncode != 0:
        if completed.stderr:
            print(completed.stderr, end="")
        elif not completed.stdout:
            print("[ERROR] Rehydrate command failed.")
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
