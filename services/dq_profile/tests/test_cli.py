import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from dq_profile.cli import main

CLI = Path(sys.executable).with_name("dq-profile")
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/tc12"


def test_tc12_installed_command():
    result = subprocess.run(
        [CLI, "--schema", EXAMPLE / "schema.json", "--table", "scores", EXAMPLE / "data.json"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "table": "scores",
        "row_count": 5,
        "column_count": 1,
        "columns": {
            "x": {
                "logical_type": "integer",
                "distinct_count": 4,
                "missing_count": 1,
                "missing_fraction": 0.2,
                "numeric": {"min": 1, "max": 4, "mean": 2.5, "median": 2.5, "q1": 1.75, "q3": 3.25},
            }
        },
    }


def test_decimal_json_numbers_round_trip(tmp_path, capsys):
    schema = tmp_path / "schema.json"
    schema.write_text('{"tables":{"scores":{"columns":{"x":"decimal"}}}}')
    data = tmp_path / "data.json"
    data.write_text('{"scores":[{"x":9007199254740993.01}]}')
    main(["--schema", str(schema), "--table", "scores", str(data)])
    output = capsys.readouterr().out
    assert json.loads(output, parse_float=Decimal)["columns"]["x"]["numeric"]["max"] == Decimal(
        "9007199254740993.01"
    )


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ('{"scores":[{"x":true}]}', "Row 1, column 'x'"),
        ('{"scores":[{"x":1,"x":2}]}', "Duplicate JSON field"),
        ('{"other":[]}', "scores"),
        ('{"scores":[{"x":NaN}]}', "Cannot profile fixture"),
        ("text", "Cannot profile fixture"),
    ],
)
def test_invalid_fixture_returns_diagnostic_and_no_profile(tmp_path, contents, message, capsys):
    data = tmp_path / "invalid.json"
    data.write_text(contents)
    with pytest.raises(SystemExit) as error:
        main(["--schema", str(EXAMPLE / "schema.json"), "--table", "scores", str(data)])
    captured = capsys.readouterr()
    assert error.value.code == 2
    assert message in captured.err
    assert captured.out == ""
