from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
import re
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row


_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_ALLOWED_WRITE_MODES = {"db_primary"}
_ALLOWED_PROJECTION_MODES = {"generated_only"}
_ALLOWED_READ_POLICIES = {"exact_first"}
_ENV_KEYS = {
    "KNOWLEDGEHELPER_DB_DSN",
    "KNOWLEDGEHELPER_DB_SCHEMA",
    "KNOWLEDGEHELPER_WRITE_MODE",
    "KNOWLEDGEHELPER_PROJECTION_MODE",
    "KNOWLEDGEHELPER_READ_POLICY",
    "KNOWLEDGEHELPER_DB_CONNECT_TIMEOUT",
}


class DBConfigError(ValueError):
    """Raised when the DB configuration is invalid."""


class DBOperationError(RuntimeError):
    """Raised when a DB operation cannot be completed."""


@dataclass(frozen=True)
class DBSettings:
    dsn: str
    schema: str
    write_mode: str
    projection_mode: str
    read_policy: str
    connect_timeout_seconds: int

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "DBSettings":
        if environ is None:
            env = dict(os.environ)
            env = _merge_env_file_defaults(env)
        else:
            env = dict(environ)
        dsn = (env.get("KNOWLEDGEHELPER_DB_DSN") or "").strip()
        if not dsn:
            raise DBConfigError(
                "KNOWLEDGEHELPER_DB_DSN must be set (env var or .env file with KNOWLEDGEHELPER_DB_DSN=...)"
            )

        schema = (env.get("KNOWLEDGEHELPER_DB_SCHEMA") or "project_memory").strip()
        write_mode = (env.get("KNOWLEDGEHELPER_WRITE_MODE") or "db_primary").strip()
        projection_mode = (env.get("KNOWLEDGEHELPER_PROJECTION_MODE") or "generated_only").strip()
        read_policy = (env.get("KNOWLEDGEHELPER_READ_POLICY") or "exact_first").strip()
        connect_timeout = int((env.get("KNOWLEDGEHELPER_DB_CONNECT_TIMEOUT") or "10").strip())

        if not _IDENTIFIER_RE.match(schema):
            raise DBConfigError(f"Invalid KNOWLEDGEHELPER_DB_SCHEMA: {schema}")
        if write_mode not in _ALLOWED_WRITE_MODES:
            raise DBConfigError(f"Unsupported KNOWLEDGEHELPER_WRITE_MODE: {write_mode}")
        if projection_mode not in _ALLOWED_PROJECTION_MODES:
            raise DBConfigError(f"Unsupported KNOWLEDGEHELPER_PROJECTION_MODE: {projection_mode}")
        if read_policy not in _ALLOWED_READ_POLICIES:
            raise DBConfigError(f"Unsupported KNOWLEDGEHELPER_READ_POLICY: {read_policy}")
        if connect_timeout <= 0:
            raise DBConfigError("KNOWLEDGEHELPER_DB_CONNECT_TIMEOUT must be > 0")

        return cls(
            dsn=dsn,
            schema=schema,
            write_mode=write_mode,
            projection_mode=projection_mode,
            read_policy=read_policy,
            connect_timeout_seconds=connect_timeout,
        )

    def masked_dsn(self) -> str:
        return re.sub(r":([^:@/]+)@", ":***@", self.dsn)

    def bootstrap_sql(self) -> str:
        return build_schema_bootstrap_sql(self.schema)


def _merge_env_file_defaults(env: dict[str, str]) -> dict[str, str]:
    merged = dict(env)
    for candidate in _candidate_env_paths(env):
        values = _read_env_file(candidate)
        if not values:
            continue
        for key, value in values.items():
            if key in _ENV_KEYS and not (merged.get(key) or "").strip():
                merged[key] = value
    return merged


def _candidate_env_paths(env: dict[str, str]) -> list[Path]:
    paths: list[Path] = []
    explicit = (env.get("KNOWLEDGEHELPER_ENV_FILE") or "").strip()
    if explicit:
        paths.append(Path(explicit).expanduser())

    project_root = Path(__file__).resolve().parents[2]
    paths.extend(
        [
            Path.cwd() / ".env",
            project_root / ".env",
            Path.home() / ".knowledgehelper.env",
        ]
    )
    return paths


def _read_env_file(path: Path) -> dict[str, str]:
    resolved = path.expanduser()
    if not resolved.exists() or not resolved.is_file():
        return {}

    values: dict[str, str] = {}
    for raw_line in resolved.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        value = value.strip().strip('"').strip("'")
        values[key] = value
    return values


def build_schema_bootstrap_sql(schema: str) -> str:
    if not _IDENTIFIER_RE.match(schema):
        raise DBConfigError(f"Invalid schema identifier: {schema}")
    return (
        f'CREATE SCHEMA IF NOT EXISTS "{schema}";\n'
        f'CREATE TABLE IF NOT EXISTS "{schema}"."schema_migrations" (\n'
        '    version TEXT PRIMARY KEY,\n'
        '    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),\n'
        '    description TEXT NOT NULL DEFAULT \'bootstrap\'\n'
        ");\n"
    )


def connect(settings: DBSettings) -> psycopg.Connection[Any]:
    return psycopg.connect(
        settings.dsn,
        connect_timeout=settings.connect_timeout_seconds,
        row_factory=dict_row,
    )


@contextmanager
def connection(settings: DBSettings) -> Iterator[psycopg.Connection[Any]]:
    conn = connect(settings)
    try:
        yield conn
    finally:
        conn.close()


class DBRepository:
    def __init__(self, settings: DBSettings) -> None:
        self.settings = settings

    @contextmanager
    def connect(self) -> Iterator[psycopg.Connection[Any]]:
        with connection(self.settings) as conn:
            yield conn

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection[Any]]:
        with self.connect() as conn:
            with conn.transaction():
                yield conn

    def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                return dict(row) if row is not None else None

    def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return [dict(row) for row in cur.fetchall()]

    def execute_script(self, sql: str) -> None:
        with self.transaction() as conn:
            with conn.cursor() as cur:
                for statement in split_sql_statements(sql):
                    cur.execute(statement)


def bootstrap_schema(settings: DBSettings, *, sql_path: Path | None = None) -> dict[str, Any]:
    sql = sql_path.read_text(encoding="utf-8") if sql_path is not None else settings.bootstrap_sql()
    repository = DBRepository(settings)
    repository.execute_script(sql)
    return {
        "dsn": settings.masked_dsn(),
        "schema": settings.schema,
        "write_mode": settings.write_mode,
        "projection_mode": settings.projection_mode,
        "read_policy": settings.read_policy,
        "bootstrap_source": str(sql_path) if sql_path is not None else "generated",
        "status": "ok",
    }


def database_health(settings: DBSettings) -> dict[str, Any]:
    repository = DBRepository(settings)
    row = repository.fetch_one("SELECT current_database() AS database_name, current_schema() AS current_schema, version() AS server_version")
    if row is None:
        raise DBOperationError("Database health query returned no rows")
    schema_exists = repository.fetch_one(
        "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = %s) AS schema_exists",
        (settings.schema,),
    )
    if schema_exists is None:
        raise DBOperationError("Schema existence query returned no rows")
    return {
        "status": "ok",
        "dsn": settings.masked_dsn(),
        "schema": settings.schema,
        "schema_exists": bool(schema_exists["schema_exists"]),
        "database_name": row["database_name"],
        "current_schema": row["current_schema"],
        "server_version": row["server_version"],
        "write_mode": settings.write_mode,
        "projection_mode": settings.projection_mode,
        "read_policy": settings.read_policy,
    }


def split_sql_statements(sql: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    in_single_quote = False
    in_double_quote = False
    previous = ""

    for char in sql:
        if char == "'" and not in_double_quote and previous != "\\":
            in_single_quote = not in_single_quote
        elif char == '"' and not in_single_quote and previous != "\\":
            in_double_quote = not in_double_quote

        if char == ";" and not in_single_quote and not in_double_quote:
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            previous = ""
            continue

        current.append(char)
        previous = char

    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements
