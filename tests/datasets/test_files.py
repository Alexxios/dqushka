"""Independent checks of the published fixture contract and file formats."""

import hashlib
import json
import subprocess
import sys
from collections import Counter
from decimal import Decimal

import pytest
from scripts.datasets.files import ROOT, build, read_csv, read_json, rows_for, spec, verify_files


def test_exports_are_deterministic_and_preserve_values(tmp_path):
    output = build("tiny", tmp_path)
    before = {
        path.relative_to(output): path.read_bytes() for path in output.rglob("*") if path.is_file()
    }
    build("tiny", tmp_path)
    assert before == {
        path.relative_to(output): path.read_bytes() for path in output.rglob("*") if path.is_file()
    }
    verify_files("tiny", tmp_path)

    customers = read_json(output / "baseline/customers.json")
    assert [row["postal_code"] for row in customers] == ["00123", "", None]
    assert [row["name"] for row in customers] == ['Анна, "А"', "NA", "Две\nстроки"]
    orders = read_json(output / "baseline/orders.json")
    assert [row["amount"] for row in orders] == [
        Decimal("12.50"),
        Decimal("0.00"),
        Decimal("123456789012345.67"),
    ]
    assert orders[1]["paid"] is False
    assert orders[1]["item_count"] == 0
    assert orders[2]["created_at"] is None
    csv_rows = read_csv(
        (output / "baseline/customers.csv").read_text(),
        spec("tiny")["tables"]["customers"]["columns"],
    )
    assert csv_rows == customers


def test_expected_defects_are_independent_and_address_exact_records():
    for variant in ("baseline", "defects"):
        tables = rows_for("tiny", variant)
        orders = tables["orders"]
        customers = {row["customer_id"] for row in tables["customers"]}
        counts = Counter(row["order_id"] for row in orders if row["order_id"] is not None)
        actual = {
            "orders.order_id.unique": [
                i for i, row in enumerate(orders, 1) if counts[row["order_id"]] > 1
            ],
            "orders.order_id.required": [
                i for i, row in enumerate(orders, 1) if row["order_id"] is None
            ],
            "orders.customer_id.reference": [
                i for i, row in enumerate(orders, 1) if row["customer_id"] not in customers
            ],
            "orders.amount.nonnegative": [
                i for i, row in enumerate(orders, 1) if row["amount"] < 0
            ],
        }
        expected = read_json(ROOT / "tests/datasets/tiny/expected.json")[variant]
        assert {rule: rows for rule, rows in actual.items() if rows} == {
            violation["rule"]: violation["rows"] for violation in expected["violations"]
        }
        assert expected["row_counts"] == {name: len(rows) for name, rows in tables.items()}


def test_verification_detects_corruption_and_stale_manifests(tmp_path):
    output = build("tiny", tmp_path)
    table = output / "baseline/orders.csv"
    table.write_bytes(table.read_bytes().replace(b"12.50", b"12.51"))
    with pytest.raises(ValueError, match="Checksum mismatch"):
        verify_files("tiny", tmp_path)
    # Even a recomputed checksum cannot hide values differing from the fixture.
    path = output / "baseline/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["sha256"]["orders.csv"] = hashlib.sha256(table.read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="File values differ"):
        verify_files("tiny", tmp_path)
    manifest["source_sha256"] = "stale"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Stale or invalid manifest"):
        verify_files("tiny", tmp_path)


def test_unknown_dataset_does_not_create_output(tmp_path):
    with pytest.raises(ValueError, match="Unknown dataset"):
        build("../outside", tmp_path)
    assert list(tmp_path.iterdir()) == []
    result = subprocess.run(
        [sys.executable, "-m", "scripts.datasets", "seed", "../outside"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "invalid choice" in result.stderr


@pytest.mark.parametrize("text", ["a,a\nx,y\n", "a,b\nx\n", "a,b\nx,y,z\n"])
def test_malformed_csv_is_rejected(text):
    with pytest.raises(ValueError, match="CSV"):
        read_csv(text, {"a": "text", "b": "text"})
