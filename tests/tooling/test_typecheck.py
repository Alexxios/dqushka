"""Exercise type checks in disposable workspaces with real uv environments."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from scripts.reports.summary import summarize

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def workspace(tmp_path):
    for name in (
        "justfile",
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "README.md",
        "TEAM.md",
        "conftest.py",
    ):
        shutil.copyfile(ROOT / name, tmp_path / name)
    for name in ("scripts", "templates"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_smoke.py").write_text("def test_smoke():\n    assert True\n")
    (tmp_path / "cookiecutter.json").write_text(
        json.dumps(
            {
                "cookiecutters_dir": str(tmp_path / ".cookiecutters"),
                "replay_dir": str(tmp_path / ".cookiecutter_replay"),
            }
        )
    )
    return tmp_path


def run_just(workspace, *args):
    just = shutil.which("just")
    if just is None:
        pytest.skip("Just is required; install it with uv tool install rust-just")
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC", "VIRTUAL_ENV", "PYTHONPATH"}
    }
    env["UV_EXECUTABLE"] = str(Path(sys.prefix) / "bin/uv")
    env["COOKIECUTTER_CONFIG"] = str(workspace / "cookiecutter.json")
    result = subprocess.run(
        [just, *args], cwd=workspace, env=env, capture_output=True, text=True, timeout=180
    )
    return result


def create_member(workspace, kind, name):
    result = run_just(workspace, f"new-{kind}", name)
    assert result.returncode == 0, result.stdout + result.stderr


def test_type_errors_fail_check_without_preventing_tests(workspace):
    create_member(workspace, "lib", "common")
    result = run_just(workspace, "check", "libs/common")
    assert result.returncode == 0, result.stdout + result.stderr
    (workspace / "libs/common/src/common/example.py").write_text(
        'def answer() -> int:\n    return "wrong type"\n'
    )
    result = run_just(workspace, "check", "libs/common")
    assert result.returncode != 0
    assert "invalid-explicit-return" in result.stdout + result.stderr
    assert (workspace / "reports/libs/common/lint.exit").read_text() == "0\n"
    assert (workspace / "reports/libs/common/test.exit").read_text() == "0\n"


def test_typecheck_limits_scope_and_continues_after_errors(workspace):
    for name in ("common", "broken"):
        create_member(workspace, "lib", name)
    (workspace / "libs/broken/src/broken/example.py").write_text('value: int = "wrong"\n')
    (workspace / "scripts/reports/broken.py").write_text('value: int = "wrong"\n')
    result = run_just(workspace, "typecheck", "libs/common")
    assert result.returncode == 0, result.stdout + result.stderr
    result = run_just(workspace, "typecheck")
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "src/broken/example.py" in output
    assert "scripts/reports/broken.py" in output


def test_typecheck_requires_declared_workspace_dependencies(workspace):
    create_member(workspace, "service", "api")
    for name in ("provider", "unrelated"):
        create_member(workspace, "lib", name)
    result = run_just(workspace, "typecheck")
    assert result.returncode == 0, result.stdout + result.stderr
    (workspace / "services/api/src/api/dependency.py").write_text("import provider\n")
    result = run_just(workspace, "typecheck", "services/api")
    assert result.returncode != 0
    assert "import-not-found" in result.stdout + result.stderr
    manifest = workspace / "services/api/pyproject.toml"
    manifest.write_text(
        manifest.read_text().replace(
            'dependencies = ["fastapi", "uvicorn"]',
            'dependencies = ["fastapi", "uvicorn", "provider"]',
        )
        + "\n[tool.uv.sources]\nprovider = { workspace = true }\n"
    )
    result = run_just(workspace, "typecheck", "services/api")
    assert result.returncode == 0, result.stdout + result.stderr
    (workspace / "services/api/src/api/dependency.py").write_text("import unrelated\n")
    result = run_just(workspace, "typecheck", "services/api")
    assert result.returncode != 0
    assert "import-not-found" in result.stdout + result.stderr


def test_monorepo_checks_and_reports_use_root_scope(workspace):
    create_member(workspace, "lib", "common")
    result = run_just(workspace, "check", "monorepo")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (workspace / ".venvs/monorepo").is_dir()
    assert not (workspace / ".venvs/integration").exists()
    reports = workspace / "reports"
    assert (reports / "monorepo/test.exit").read_text() == "0\n"
    assert (reports / "monorepo/junit.xml").is_file()
    assert (reports / "monorepo/allure-results").is_dir()
    # Old local output must not leak into the new scope's generated summary.
    legacy = reports / "integration"
    legacy.mkdir()
    (legacy / "summary.json").write_text(
        json.dumps(
            {
                "badges": {"tests": {"message": "old tests"}, "lint": {"message": "passing"}},
            }
        )
    )
    result = run_just(workspace, "reports")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "monorepo | 1 passed | passing" in summarize(reports)
    assert "integration |" not in summarize(reports)
    assert 'href="monorepo/"' in (reports / "index.html").read_text()
    assert "Results come only from this member" not in (reports / "monorepo/index.html").read_text()


@pytest.mark.parametrize("scope", ["libs/missing", "../outside", "integration"])
def test_typecheck_rejects_unknown_scope(workspace, scope):
    result = run_just(workspace, "typecheck", scope)
    assert result.returncode != 0
    assert f"Unknown scope: {scope}" in result.stderr
    assert not (workspace / ".venvs").exists()
