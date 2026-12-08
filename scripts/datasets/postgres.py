"""Seed only the dedicated local source; execute psql inside its container."""

import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from scripts.datasets.files import (
    CACHE,
    ROOT,
    VARIANTS,
    multiset,
    read_csv,
    rows_for,
    spec,
    verify_files,
)

SQL_TYPES = {
    "text": "text",
    "integer": "bigint",
    "decimal": "numeric",
    "timestamp": "timestamp without time zone",
    "boolean": "boolean",
}
ADMIN_COMMAND = 'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
READER_COMMAND = (
    'export PGPASSWORD="$SOURCE_POSTGRES_READER_PASSWORD"; '
    'exec psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U dataset_reader -d "$POSTGRES_DB"'
)


def identifier(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_]*", value):
        raise ValueError(f"Invalid fixture SQL identifier: {value}")
    return f'"{value}"'


def compose() -> list[str]:
    env_file = ROOT / (".env" if (ROOT / ".env").exists() else ".env.example")
    return [
        "docker",
        "compose",
        "--project-name",
        "dqushka-datasets",
        "--env-file",
        str(env_file),
        "-f",
        str(ROOT / "infra/docker-compose.datasets.yml"),
    ]


def execute(sql: str, reader: bool = False, *, prefix: list[str] | None = None) -> str:
    command = prefix if prefix is not None else [*compose(), "exec", "-T", "source-postgres"]
    result = subprocess.run(
        [*command, "sh", "-c", READER_COMMAND if reader else ADMIN_COMMAND],
        input=sql,
        text=True,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError(f"PostgreSQL command failed: {result.stderr.strip()}")
    return result.stdout


def seed_sql(name: str, cache: Path = CACHE) -> str:
    verify_files(name, cache)
    schema = spec(name)
    schemas = [f"{name}_{variant}" for variant in VARIANTS]
    for namespace in schemas:
        identifier(namespace)
    # psql quotes the environment value as an SQL literal; never interpolate a password in Python.
    statements = [
        "BEGIN;",
        f"SELECT pg_advisory_xact_lock(hashtext('dqushka-datasets:{name}'));",
        "\\getenv reader_password SOURCE_POSTGRES_READER_PASSWORD",
        "SELECT 'CREATE ROLE dataset_reader LOGIN' WHERE NOT EXISTS "
        "(SELECT FROM pg_roles WHERE rolname = 'dataset_reader') \\gexec",
        "ALTER ROLE dataset_reader NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;",
        "SELECT format('ALTER ROLE dataset_reader PASSWORD %L', :'reader_password') \\gexec",
        "ALTER ROLE dataset_reader SET default_transaction_read_only = on;",
        "SELECT format('REVOKE CREATE, TEMPORARY ON DATABASE %I FROM PUBLIC', current_database()) \\gexec",
        "REVOKE CREATE ON SCHEMA public FROM PUBLIC;",
    ]
    for variant, namespace in zip(VARIANTS, schemas, strict=True):
        quoted = identifier(namespace)
        # RESTRICT (the default) deliberately fails on external dependencies instead of deleting them.
        statements.extend(
            [
                "SELECT format('DROP TABLE %I.%I', schemaname, tablename) FROM pg_tables "
                f"WHERE schemaname = '{namespace}' ORDER BY tablename \\gexec",
                f"DROP SCHEMA IF EXISTS {quoted};",
                f"CREATE SCHEMA {quoted};",
                f"COMMENT ON SCHEMA {quoted} IS 'dqushka fixture {name} version {int(schema['version'])}';",
                f"GRANT USAGE ON SCHEMA {quoted} TO dataset_reader;",
            ]
        )
        for table, info in schema["tables"].items():
            target = f"{quoted}.{identifier(table)}"
            columns = info["columns"]
            definitions = ", ".join(
                f"{identifier(col)} {SQL_TYPES[kind]}" for col, kind in columns.items()
            )
            statements.extend(
                [
                    f"CREATE TABLE {target} ({definitions});",
                    f"COPY {target} FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '\\N');",
                    (cache / name / variant / f"{table}.csv")
                    .read_text(encoding="utf-8")
                    .rstrip("\n"),
                    "\\.",
                    f"GRANT SELECT ON {target} TO dataset_reader;",
                ]
            )
    statements.append("COMMIT;")
    return "\n".join(statements) + "\n"


def verify_database(name: str, run: Callable[[str, bool], str] = execute) -> None:
    for variant in VARIANTS:
        expected = rows_for(name, variant)
        for table, info in spec(name)["tables"].items():
            columns = info["columns"]
            target = f"{identifier(f'{name}_{variant}')}.{identifier(table)}"
            actual_columns = json.loads(
                run(
                    "SELECT COALESCE(json_object_agg(column_name, data_type ORDER BY ordinal_position), '{}'::json) "
                    "FROM information_schema.columns "
                    f"WHERE table_schema = '{name}_{variant}' AND table_name = '{table}';\n",
                    True,
                )
            )
            if list(actual_columns.items()) != [
                (col, SQL_TYPES[kind]) for col, kind in columns.items()
            ]:
                raise ValueError(f"Database schema differs: {name}/{variant}/{table}")
            selection = ", ".join(identifier(column) for column in columns)
            output = run(
                f"COPY (SELECT {selection} FROM {target}) TO STDOUT "
                "WITH (FORMAT CSV, HEADER TRUE, NULL '\\N');\n",
                True,
            )
            actual = multiset(read_csv(output, columns), columns)
            if actual != multiset(expected[table], columns):
                raise ValueError(f"Database values differ: {name}/{variant}/{table}")
