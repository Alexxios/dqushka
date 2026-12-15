from decimal import Decimal

import pytest

from dq_profile.profile import profile_table


def column(kind, values):
    return profile_table({"x": kind}, [{"x": value} for value in values])["columns"]["x"]


def test_categories_count_duplicates_and_distinguish_strings_from_missing():
    values = ["NA", "", "?", "0", "False", None, "NA"]
    result = column("text", values)
    assert result == {
        "logical_type": "text",
        "missing_count": 1,
        "missing_fraction": 1 / 7,
        "distinct_count": 5,
        "frequencies": [
            {"value": value, "count": 2 if value == "NA" else 1}
            for value in ["", "0", "?", "False", "NA"]
        ],
    }
    assert column("boolean", [False, True, False, None])["frequencies"] == [
        {"value": False, "count": 2},
        {"value": True, "count": 1},
    ]


def test_decimal_distinctness_statistics_and_interpolation_preserve_precision():
    values = [Decimal("9007199254740993.01"), Decimal("9007199254740993.010"), 0, None]
    result = column("decimal", values)
    assert result["distinct_count"] == 2
    assert result["numeric"] == {
        "min": 0,
        "max": values[0],
        "mean": Decimal("6004799503160662.006666666666666667"),
        "median": values[0],
        "q1": Decimal("4503599627370496.505"),
        "q3": values[0],
    }


def test_timestamps_use_typed_distinctness():
    assert column("timestamp", ["2026-01-02T03:04:05", "2026-01-02 03:04:05.000", None]) == {
        "logical_type": "timestamp",
        "missing_count": 1,
        "missing_fraction": 1 / 3,
        "distinct_count": 1,
    }


@pytest.mark.parametrize(("values", "fraction"), [([], None), ([None, None], 1)])
def test_empty_and_all_missing(values, fraction):
    assert column("integer", values) == {
        "logical_type": "integer",
        "missing_count": len(values),
        "missing_fraction": fraction,
        "distinct_count": 0,
        "numeric": None,
    }
    assert column("text", values)["frequencies"] == []


@pytest.mark.parametrize("number", [-7, 10**39 + 1])
def test_single_number(number):
    assert column("integer", [number, None])["numeric"] == dict.fromkeys(
        ["min", "max", "mean", "median", "q1", "q3"], number
    )


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("integer", True),
        ("integer", "1"),
        ("integer", Decimal("1.0")),
        ("decimal", True),
        ("decimal", "0.5"),
        ("decimal", Decimal("Infinity")),
        ("boolean", 1),
        ("boolean", "false"),
        ("text", 0),
        ("timestamp", "2026-02-31T12:00:00"),
        ("timestamp", "2026-01-01T00:00:00Z"),
    ],
)
def test_invalid_values_rejected_with_location(kind, value):
    with pytest.raises(ValueError, match=f"Row 2, column 'x': expected {kind}"):
        column(kind, [None, value])


@pytest.mark.parametrize("row", [{}, {"x": 1, "extra": 0}, []])
def test_row_must_have_exact_schema(row):
    with pytest.raises(ValueError, match="Row 1: fields differ"):
        profile_table({"x": "integer"}, [row])


def test_schema_checked_with_no_rows():
    with pytest.raises(ValueError, match="Unsupported logical type"):
        profile_table({"x": "number-ish"}, [])
