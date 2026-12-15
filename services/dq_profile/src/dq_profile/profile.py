"""Calculate FR-PRO-01 aggregates for one table with declared fixture types."""

import re
from collections import Counter
from datetime import datetime
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from statistics import mean, quantiles
from typing import TypedDict, cast

NUMERIC_TYPES = {"integer", "decimal"}
CATEGORY_TYPES = {"text", "boolean"}
LOGICAL_TYPES = NUMERIC_TYPES | CATEGORY_TYPES | {"timestamp"}
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?")


def typed_value(value: object, kind: str) -> Decimal | str | bool | datetime:
    if kind == "text" and isinstance(value, str):
        return value
    if kind == "boolean" and isinstance(value, bool):
        return value
    if kind in NUMERIC_TYPES and type(value) is int:
        return Decimal(value)
    if kind == "decimal" and isinstance(value, Decimal) and value.is_finite():
        return value
    if kind == "timestamp" and isinstance(value, str) and TIMESTAMP.fullmatch(value):
        return datetime.fromisoformat(value)
    raise ValueError(f"Expected {kind}")


def numeric_statistics(values: list[Decimal]) -> dict[str, Decimal] | None:
    if not values:
        return None
    minimum, maximum = min(values), max(values)
    if minimum == maximum:
        return dict.fromkeys(("min", "max", "mean", "median", "q1", "q3"), minimum)
    # Inclusive quartiles interpolate at (n - 1) * p. Round only the final ratios.
    exact = [Fraction(value) for value in values]
    q1, median, q3 = quantiles(exact, n=4, method="inclusive")
    with localcontext(Context(prec=34)):
        derived = {
            name: Decimal(ratio.numerator) / Decimal(ratio.denominator)
            for name, ratio in (("mean", mean(exact)), ("median", median), ("q1", q1), ("q3", q3))
        }
    return {"min": minimum, "max": maximum, **derived}


def profile_column(name: str, kind: str, rows: list[dict[str, object]]) -> dict[str, object]:
    values = []
    for index, row in enumerate(rows, start=1):
        if row[name] is None:
            continue
        try:
            values.append(typed_value(row[name], kind))
        except ValueError as exc:
            raise ValueError(f"Row {index}, column {name!r}: expected {kind}") from exc

    counts = Counter(values)
    missing = len(rows) - len(values)
    result: dict[str, object] = {
        "logical_type": kind,
        "missing_count": missing,
        "missing_fraction": missing / len(rows) if rows else None,
        "distinct_count": len(counts),
    }
    if kind in NUMERIC_TYPES:
        result["numeric"] = numeric_statistics(cast(list[Decimal], values))
    elif kind in CATEGORY_TYPES:
        result["frequencies"] = [
            {"value": value, "count": counts[value]} for value in sorted(counts, key=str)
        ]
    return result


class TableProfile(TypedDict):
    row_count: int
    column_count: int
    columns: dict[str, dict[str, object]]


def profile_table(columns: dict[str, str], rows: list[dict[str, object]]) -> TableProfile:
    if not isinstance(columns, dict) or not columns:
        raise ValueError("Expected a non-empty object of columns")
    for name, kind in columns.items():
        if not isinstance(name, str) or not name:
            raise ValueError("Expected a non-empty column name")
        if not isinstance(kind, str) or kind not in LOGICAL_TYPES:
            raise ValueError(f"Unsupported logical type for column {name!r}")
    if not isinstance(rows, list):
        raise ValueError("Expected an array of rows")
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or row.keys() != columns.keys():
            raise ValueError(f"Row {index}: fields differ from the declared schema")

    return {
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": {name: profile_column(name, kind, rows) for name, kind in columns.items()},
    }
