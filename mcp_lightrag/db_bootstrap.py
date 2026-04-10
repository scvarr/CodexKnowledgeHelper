from __future__ import annotations

import argparse
import json
from pathlib import Path

from .db.repositories import DBSettings, bootstrap_schema, database_health


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bootstrap and validate KnowledgeHelper project_memory schema.")
    parser.add_argument(
        "--sql-file",
        type=Path,
        default=None,
        help="Optional SQL file to execute instead of the generated schema bootstrap.",
    )
    parser.add_argument(
        "--health-only",
        action="store_true",
        help="Only run the DB health check and skip schema bootstrap.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    settings = DBSettings.from_env()

    if args.health_only:
        result = database_health(settings)
    else:
        result = bootstrap_schema(settings, sql_path=args.sql_file)
        result["health"] = database_health(settings)

    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
