"""Exercise the native report inputs supplied to the official Allure action."""

import json
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    return yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())


def test_collects_native_allure_directories_without_workspace_summaries(tmp_path):
    summary = workflow("pull-request")["jobs"]["summary"]
    collect = next(
        step for step in summary["steps"] if step.get("name") == "Collect Allure reports"
    )
    # Collection is independent of root-scope naming, including PR #16's monorepo rename.
    scopes = ("integration", "monorepo", "services/api", "libs/common")
    for scope in scopes:
        directory = tmp_path / "incoming" / scope
        (directory / "allure").mkdir(parents=True)
        (directory / "summary.json").write_text('{"badges": {}}')
        (directory / "allure/summary.json").write_text(
            json.dumps({"name": scope, "stats": {"total": 0}})
        )
        (directory / "allure/index.html").write_text("<html>Allure report</html>")
    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", collect["run"]],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    target = tmp_path / "allure-reports"
    assert {path.relative_to(target).as_posix() for path in target.rglob("summary.json")} == {
        f"{scope}/allure/summary.json" for scope in scopes
    }
    for scope in scopes:
        assert (target / scope / "allure/index.html").is_file()
        assert (tmp_path / "incoming" / scope / "summary.json").is_file()


def test_uses_official_action_after_reports_are_ready():
    pr = workflow("pull-request")
    # PyYAML's YAML 1.1 loader parses the unquoted `on` key as True.
    assert set(pr[True]) == {"pull_request"}
    assert pr["concurrency"]["queue"] == "max"
    assert "github.event.pull_request.number" in pr["concurrency"]["group"]
    summary = pr["jobs"]["summary"]
    assert summary["needs"] == "checks"
    assert "!cancelled()" in summary["if"]
    assert "needs.checks.outputs.reports-ready == 'true'" in summary["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in summary["if"]
    assert "github.actor != 'dependabot[bot]'" in summary["if"]
    assert summary["permissions"]["pull-requests"] == summary["permissions"]["checks"] == "write"
    assert summary["steps"][-1]["uses"] == "allure-framework/allure-action@v0.9.0"
    assert summary["steps"][-1]["with"] == {
        "report-directory": "allure-reports/",
        "github-token": "${{ github.token }}",
    }
    assert all("checkout" not in step.get("uses", "") for step in summary["steps"])
    checks = workflow("checks")
    assert (
        checks[True]["workflow_call"]["outputs"]["reports-ready"]["value"]
        == "${{ jobs.reports.outputs.reports-ready }}"
    )
    reports = checks["jobs"]["reports"]
    assert "steps.allure.outcome == 'success'" in reports["outputs"]["reports-ready"]
    assert "steps.artifact.outcome == 'success'" in reports["outputs"]["reports-ready"]
    build = next(step for step in reports["steps"] if step.get("id") == "allure")
    assert '--name "$member"' in build["run"]
    assert not (ROOT / "scripts/reports/comment.py").exists()
    assert not (ROOT / ".github/workflows/report-summary.yml").exists()
