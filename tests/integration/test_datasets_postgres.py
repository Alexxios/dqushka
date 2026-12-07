"""Exercise the same seed SQL against an isolated real PostgreSQL container."""

import os
import re
import shutil
import subprocess
import time
from functools import partial

import pytest
from scripts.datasets.files import ROOT, build
from scripts.datasets.postgres import execute, seed_sql, verify_database
from testcontainers.core.container import DockerContainer


@pytest.fixture(scope="module")
def postgres():
    available = shutil.which("docker") is not None
    if available:
        available = (
            subprocess.run(
                ["docker", "info"],
                capture_output=True,
                timeout=15,
            ).returncode
            == 0
        )
    if not available:
        if os.getenv("CI"):
            pytest.fail("Docker is required for dataset integration tests in CI")
        pytest.skip("Docker daemon is required for dataset integration tests")
    compose = (ROOT / "infra/docker-compose.datasets.yml").read_text()
    image_match = re.search(r"image: (\S+)", compose)
    assert image_match is not None
    with (
        DockerContainer(image_match.group(1))
        .with_env("POSTGRES_USER", "dataset_admin")
        .with_env("POSTGRES_DB", "datasets")
        .with_env("POSTGRES_PASSWORD", "test-admin")
        .with_env("SOURCE_POSTGRES_READER_PASSWORD", "test-reader'quoted")
    ) as container:
        wrapped = container.get_wrapped_container()
        assert wrapped.id is not None
        run = partial(execute, prefix=["docker", "exec", "-i", wrapped.id])
        deadline = time.monotonic() + 60
        while container.exec(
            ["pg_isready", "-h", "127.0.0.1", "-U", "dataset_admin", "-d", "datasets"]
        ).exit_code:
            if time.monotonic() >= deadline:
                pytest.fail("PostgreSQL did not become ready")
            time.sleep(0.2)
        yield run


@pytest.fixture
def seeded(postgres, tmp_path):
    build("tiny", tmp_path)
    sql = seed_sql("tiny", tmp_path)
    postgres(sql)
    return postgres, sql


def test_empty_database_seed_and_typed_equivalence(seeded):
    run, _ = seeded
    verify_database("tiny", run)
    assert run("SELECT count(*) FROM tiny_defects.orders", True).strip() == "4"
    assert (
        run("SELECT amount FROM tiny_baseline.orders WHERE order_id = 'o3'", True).strip()
        == "123456789012345.67"
    )
    assert (
        run("SELECT count(*) FROM tiny_defects.orders WHERE order_id IS NULL", True).strip() == "1"
    )


def test_reseed_upgrades_owned_schema_and_preserves_unrelated_data(seeded):
    run, sql = seeded
    run("""
        CREATE SCHEMA other;
        CREATE TABLE other.sentinel (value text);
        INSERT INTO other.sentinel VALUES ('keep');
        ALTER TABLE tiny_baseline.orders ADD COLUMN obsolete text;
        CREATE TABLE tiny_baseline.obsolete_table (id integer);
        DELETE FROM tiny_defects.orders;
    """)
    try:
        run(sql)
        run(sql)
        verify_database("tiny", run)
        assert run("SELECT value FROM other.sentinel").strip() == "keep"
        assert run("SELECT to_regclass('tiny_baseline.obsolete_table') IS NULL").strip() == "t"
        assert (
            run(
                "SELECT count(*) FROM information_schema.columns WHERE table_schema='tiny_baseline' AND column_name='obsolete'"
            ).strip()
            == "0"
        )
    finally:
        run("DROP TABLE other.sentinel; DROP SCHEMA other;")


def test_reader_cannot_write_even_when_disabling_default_read_only(seeded):
    run, _ = seeded
    assert run("SHOW default_transaction_read_only", True).strip() == "on"
    for operation in (
        "INSERT INTO tiny_baseline.customers VALUES ('x', 'x', 'x')",
        "UPDATE tiny_baseline.orders SET amount = 0",
        "DELETE FROM tiny_baseline.orders",
        "TRUNCATE tiny_baseline.orders",
        "CREATE TABLE tiny_baseline.forbidden (id integer)",
        "CREATE TABLE public.forbidden (id integer)",
        "CREATE SCHEMA forbidden",
    ):
        with pytest.raises(RuntimeError, match="permission denied"):
            run(f"SET default_transaction_read_only = off; {operation};", True)
    verify_database("tiny", run)


def test_verifier_ignores_order_but_detects_missing_duplicate(seeded):
    run, _ = seeded
    run("""
        CREATE TEMP TABLE reordered AS SELECT * FROM tiny_defects.orders ORDER BY order_id DESC NULLS FIRST;
        TRUNCATE tiny_defects.orders;
        INSERT INTO tiny_defects.orders SELECT * FROM reordered;
    """)
    verify_database("tiny", run)
    run(
        "DELETE FROM tiny_defects.orders WHERE ctid = (SELECT ctid FROM tiny_defects.orders WHERE order_id = 'o1' LIMIT 1)"
    )
    with pytest.raises(ValueError, match="Database values differ"):
        verify_database("tiny", run)


def test_failed_reseed_rolls_back_without_removing_external_dependents(seeded):
    run, sql = seeded
    run("CREATE VIEW public.fixture_reference AS SELECT * FROM tiny_baseline.orders")
    try:
        with pytest.raises(RuntimeError, match="depend"):
            run(sql)
        verify_database("tiny", run)
        assert run("SELECT count(*) FROM public.fixture_reference").strip() == "3"
    finally:
        run("DROP VIEW public.fixture_reference")


def test_verifier_detects_type_changes_even_if_values_are_equivalent(seeded):
    run, _ = seeded
    run("ALTER TABLE tiny_baseline.orders ALTER COLUMN amount TYPE text USING amount::text")
    with pytest.raises(ValueError, match="Database schema differs"):
        verify_database("tiny", run)
