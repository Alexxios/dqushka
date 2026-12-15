"""Profile one table from local JSON schema and data files."""

import argparse
from decimal import DecimalException
from pathlib import Path

import simplejson

from dq_profile.profile import profile_table


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def load_fixture(path: Path):
    with path.open(encoding="utf-8") as source:
        return simplejson.load(
            source, use_decimal=True, allow_nan=False, object_pairs_hook=unique_fields
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--schema", required=True, type=Path, help="JSON schema with tables and columns"
    )
    parser.add_argument("--table", required=True, help="Table name in the schema and data files")
    parser.add_argument("data", type=Path, help="JSON object mapping table names to arrays of rows")
    args = parser.parse_args(argv)
    try:
        schema = load_fixture(args.schema)
        data = load_fixture(args.data)
        columns = schema["tables"][args.table]["columns"]
        rows = data[args.table]
        profile = {"table": args.table, **profile_table(columns, rows)}
        output = simplejson.dumps(
            profile, use_decimal=True, allow_nan=False, ensure_ascii=False, indent=2
        )
    except KeyError, TypeError:
        parser.exit(
            2,
            f"Expected schema.tables and data entries for table {args.table!r}, with declared columns\n",
        )
    except (OSError, ValueError, DecimalException) as exc:
        parser.exit(2, f"Cannot profile fixture: {exc}\n")
    print(output)
