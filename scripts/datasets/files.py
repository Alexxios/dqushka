"""Build and compare typed CSV/JSON fixtures without application dependencies."""

import csv
import hashlib
import io
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/datasets"
CACHE = FIXTURES / ".cache"
DATASETS = ("tiny",)
VARIANTS = ("baseline", "defects")
NULL = "\\N"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)


def spec(name: str):
    if name not in DATASETS:
        raise ValueError(f"Unknown dataset: {name}")
    return read_json(FIXTURES / name / "schema.json")


def normalize(value, kind: str):
    if value is None:
        return None
    if kind == "text":
        if not isinstance(value, str) or value == NULL:
            raise ValueError("Text must be a string; the CSV NULL marker is reserved")
        return value
    if kind == "decimal":
        result = Decimal(str(value))
        if not result.is_finite():
            raise ValueError("Non-finite decimal")
        return result
    if kind == "integer":
        if isinstance(value, bool) or str(int(value)) != str(value):
            raise ValueError(f"Invalid integer: {value}")
        return int(value)
    if kind == "boolean":
        if value is True or value in ("true", "t"):
            return True
        if value is False or value in ("false", "f"):
            return False
        raise ValueError(f"Invalid boolean: {value}")
    if kind == "timestamp":
        result = datetime.fromisoformat(str(value))
        if result.tzinfo is not None:
            raise ValueError("Fixture timestamps have no timezone")
        return result
    raise ValueError(f"Unsupported logical type: {kind}")


def rows_for(name: str, variant: str):
    schema = spec(name)
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant: {variant}")
    tables = read_json(FIXTURES / name / "baseline.json")
    if variant == "defects":
        recipe = read_json(FIXTURES / name / "defects.json")
        for change in recipe["changes"]:
            tables[change["table"]][change["row"] - 1][change["column"]] = change["value"]
        for duplicate in recipe["duplicates"]:
            rows = tables[duplicate["table"]]
            rows.append(rows[duplicate["row"] - 1].copy())
    return {
        table: [
            {column: normalize(row[column], kind) for column, kind in info["columns"].items()}
            for row in tables[table]
        ]
        for table, info in schema["tables"].items()
    }


def cell_text(value) -> str:
    if value is None:
        return NULL
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return str(value)


def csv_text(rows, columns) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows([cell_text(row[column]) for column in columns] for row in rows)
    return output.getvalue()


def json_cell(value) -> str:
    # Emit exact JSON numbers, without routing Decimal through binary float.
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        value = cell_text(value)
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def json_text(rows) -> str:
    return (
        "[\n"
        + ",\n".join(
            "  {"
            + ", ".join(f"{json.dumps(key)}: {json_cell(value)}" for key, value in row.items())
            + "}"
            for row in rows
        )
        + "\n]\n"
    )


def multiset(rows, columns) -> Counter:
    result = Counter()
    for row in rows:
        if set(row) != set(columns):
            raise ValueError("Column set differs from the declared schema")
        result[tuple(normalize(row[column], kind) for column, kind in columns.items())] += 1
    return result


def read_csv(text: str, columns):
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames != list(columns):
        raise ValueError("CSV header differs from the declared schema")
    rows = []
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("CSV row length differs from its header")
        rows.append({key: None if value == NULL else value for key, value in row.items()})
    return rows


def source_checksum(name: str) -> str:
    digest = hashlib.sha256()
    for filename in ("schema.json", "baseline.json", "defects.json", "expected.json"):
        digest.update(filename.encode())
        digest.update((FIXTURES / name / filename).read_bytes())
    return digest.hexdigest()


def build(name: str, cache: Path = CACHE) -> Path:
    schema = spec(name)
    expected = read_json(FIXTURES / name / "expected.json")
    for variant in VARIANTS:
        directory = cache / name / variant
        directory.mkdir(parents=True, exist_ok=True)
        contents = {"schema.json": (FIXTURES / name / "schema.json").read_text(encoding="utf-8")}
        # The expectation sidecar is copied verbatim; it is not derived by the implementation.
        contents["expected.json"] = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
        tables = rows_for(name, variant)
        counts = {table: len(rows) for table, rows in tables.items()}
        if counts != expected[variant]["row_counts"]:
            raise ValueError(f"Unexpected row counts for {variant}")
        for table, rows in tables.items():
            contents[f"{table}.csv"] = csv_text(rows, schema["tables"][table]["columns"])
            contents[f"{table}.json"] = json_text(rows)
        checksums = {}
        for filename, content in contents.items():
            payload = content.encode("utf-8")
            (directory / filename).write_bytes(payload)
            checksums[filename] = hashlib.sha256(payload).hexdigest()
        manifest = {
            "profile": name,
            "variant": variant,
            "version": schema["version"],
            "source_sha256": source_checksum(name),
            "row_counts": counts,
            "sha256": checksums,
        }
        (directory / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
    return cache / name


def verify_files(name: str, cache: Path = CACHE) -> None:
    schema = spec(name)
    for variant in VARIANTS:
        directory = cache / name / variant
        manifest = read_json(directory / "manifest.json")
        expected = rows_for(name, variant)
        expected_files = {"schema.json", "expected.json"} | {
            f"{table}.{extension}" for table in expected for extension in ("csv", "json")
        }
        if (
            manifest["profile"] != name
            or manifest["variant"] != variant
            or manifest["version"] != schema["version"]
            or manifest["source_sha256"] != source_checksum(name)
            or manifest["row_counts"] != {table: len(rows) for table, rows in expected.items()}
            or set(manifest["sha256"]) != expected_files
        ):
            raise ValueError("Stale or invalid manifest; rebuild the dataset")
        for filename, checksum in manifest["sha256"].items():
            if hashlib.sha256((directory / filename).read_bytes()).hexdigest() != checksum:
                raise ValueError(f"Checksum mismatch: {directory / filename}")
        for table, info in schema["tables"].items():
            columns = info["columns"]
            csv_rows = read_csv((directory / f"{table}.csv").read_text(encoding="utf-8"), columns)
            json_rows = read_json(directory / f"{table}.json")
            wanted = multiset(expected[table], columns)
            if multiset(csv_rows, columns) != wanted or multiset(json_rows, columns) != wanted:
                raise ValueError(f"File values differ: {name}/{variant}/{table}")
