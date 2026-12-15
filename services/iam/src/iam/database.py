"""Access only the service's own database. Migrations run explicitly via the CLI."""

import os
from importlib.resources import files
from typing import LiteralString, cast

import psycopg
from psycopg.conninfo import conninfo_to_dict

REVISIONS = ("001_accounts.sql", "002_sessions.sql")


class DatabaseUnavailableError(Exception):
    pass


def connect() -> psycopg.Connection:
    dsn = os.getenv("IAM_DATABASE_URL", "")
    if not dsn or conninfo_to_dict(dsn).get("dbname") != "dq_iam":
        raise DatabaseUnavailableError("IAM_DATABASE_URL must specify the dq_iam database")
    return psycopg.connect(dsn, connect_timeout=3, options="-c statement_timeout=5000")


def current_revision(conn: psycopg.Connection) -> int:
    exists = conn.execute("SELECT to_regclass('iam_schema_versions')").fetchone()
    if exists == (None,):
        return 0
    revisions = [
        row[0] for row in conn.execute("SELECT version FROM iam_schema_versions ORDER BY version")
    ]
    if revisions != list(range(1, len(revisions) + 1)) or len(revisions) > len(REVISIONS):
        raise DatabaseUnavailableError("Unsupported IAM schema revision")
    return len(revisions)


def migrate(target: int = len(REVISIONS)) -> None:
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(0, 1)")
        current = current_revision(conn)
        if not current <= target <= len(REVISIONS):
            raise ValueError("Invalid target revision")
        conn.execute("CREATE TABLE IF NOT EXISTS iam_schema_versions (version integer PRIMARY KEY)")
        for index in range(current, target):
            # Only SQL bundled with this release can be applied.
            sql = files("iam").joinpath("migrations", REVISIONS[index]).read_text()
            conn.execute(cast(LiteralString, sql))
            conn.execute("INSERT INTO iam_schema_versions VALUES (%s)", (index + 1,))
