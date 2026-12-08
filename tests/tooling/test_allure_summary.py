"""Exercise the native report inputs supplied to the official Allure action."""

import json
import subprocess
from pathlib import Path

import pytest
import yaml
from scripts.reports import publish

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
    assert summary["needs"] == ["checks", "publish"]
    assert "!cancelled()" in summary["if"]
    assert "needs.checks.outputs.reports-ready == 'true'" in summary["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in summary["if"]
    assert "github.actor != 'dependabot[bot]'" in summary["if"]
    assert summary["permissions"]["pull-requests"] == summary["permissions"]["checks"] == "write"
    assert summary["steps"][-1]["uses"] == "allure-framework/allure-action@v0.9.0"
    assert summary["steps"][-1]["with"] == {
        "report-directory": "allure-reports/",
        "remote-href": "${{ needs.publish.result == 'success' && needs.publish.outputs.preview-url || '' }}",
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


def test_template_preview_workflow_uses_trusted_code_and_deployed_url():
    pr = workflow("pull-request")
    assert pr["jobs"]["publish"]["uses"] == "./.github/workflows/publish-previews.yml"
    assert pr["jobs"]["publish"]["permissions"]["contents"] == "read"
    assert "deploy" not in workflow("ci")["jobs"]
    publisher = workflow("publish-previews")
    assert publisher["concurrency"]["group"] == "default-branch-pages"
    assert publisher["concurrency"]["group"] != workflow("ci")["concurrency"]["group"]
    assert publisher["permissions"]["contents"] == "read"
    steps = publisher["jobs"]["publish"]["steps"]
    assert steps[0]["with"]["ref"] == "${{ github.event.repository.default_branch }}"
    assert steps[1]["with"]["repository"] == "Alexxios/template"
    assert steps[1]["with"]["ref"] == "9b11d26c2859a336f78cff61116754b82efe8707"
    url = next(step for step in steps if step.get("id") == "preview")
    assert "steps.deploy.outcome == 'success'" in url["if"]
    assert url["env"]["PAGE_URL"] == "${{ steps.deploy.outputs.page_url }}"
    assert "default-site-published" in (ROOT / ".github/workflows/bootstrap-badges.yml").read_text()


def test_preview_url_uses_successful_deployment_base(tmp_path):
    step = next(
        step
        for step in workflow("publish-previews")["jobs"]["publish"]["steps"]
        if step.get("id") == "preview"
    )
    output = tmp_path / "output"
    import os

    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", step["run"]],
        env={
            **os.environ,
            "PAGE_URL": "https://reports.example/team/project/",
            "PREVIEW": "pr/19/",
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert output.read_text() == "url=https://reports.example/team/project/pr/19/\n"


def test_preview_retention_closes_expires_and_caps(tmp_path, monkeypatch):
    # This script has no Cookiecutter substitutions; load its source directly.
    module = publish
    now = 2_000_000
    for number in range(1, 25):
        directory = tmp_path / "pr" / str(number)
        directory.mkdir(parents=True)
        created = 0 if number == 1 else now - number
        (directory / "preview.json").write_text(json.dumps({"created": created}))
    module.prune(tmp_path, set(range(1, 24)), now)
    remaining = {int(path.name) for path in (tmp_path / "pr").iterdir()}
    assert remaining == set(range(2, 22))


@pytest.mark.parametrize("event_kind", ["push", "pull_request", "call", "fork", "missing_reports"])
def test_preview_assembly_preserves_default_and_only_publishes_current_local_pr(
    tmp_path, monkeypatch, event_kind
):
    module = publish
    monkeypatch.setattr(module, "REPOSITORY", "owner/repo")
    site = tmp_path / "site"
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    run = {
        "id": 2,
        "run_attempt": 3,
        "head_sha": "a" * 40,
        "event": "push" if event_kind == "push" else "pull_request",
        "head_branch": "main",
        "head_repository": {"full_name": "other/fork" if event_kind == "fork" else "owner/repo"},
    }
    calls = []

    def api(path):
        return run if "/runs/" in path else {"default_branch": "main"}

    def pages(path, key=None):
        if not key:
            return [{"number": 7}]
        assert path.endswith("/actions/artifacts?name=hosted-site")
        return [
            {
                "id": number,
                "expired": number == 2,
                "workflow_run": {
                    "id": number,
                    "repository_id": 1,
                    "head_repository_id": 3 if number == 3 else 1,
                },
            }
            for number in (1, 2, 3)
        ]

    def download(run_id, name, destination, **kwargs):
        calls.append((run_id, name))
        if run_id == 1:
            (destination / "reports").mkdir(parents=True)
            (destination / "index.html").write_text("old docs")
            (destination / "reports/index.html").write_text("old default reports")
            preview = destination / "pr/7"
            preview.mkdir(parents=True)
            (preview / "index.html").write_text("old preview")
            (preview / "preview.json").write_text(
                json.dumps({"created": module.time.time(), "sha": "b" * 40})
            )
            return True
        if event_kind == "missing_reports":
            return False
        destination.mkdir(parents=True)
        (destination / "index.html").write_text(
            "new docs" if name == "site-bundle" else "new preview"
        )
        return True

    monkeypatch.setattr(module, "api", api)
    monkeypatch.setattr(module, "attempt_started", lambda run: "2026-12-04T00:00:00Z")
    monkeypatch.setattr(module, "pages", pages)
    monkeypatch.setattr(module, "download", download)
    monkeypatch.setattr(
        module,
        "current_pr",
        lambda run: {"number": 7, "head": {"repo": {"full_name": "owner/repo"}}},
    )
    if event_kind == "call":
        monkeypatch.setenv("CHECK_RUN_ID", "2")
        module.prepare(site, {"pull_request": {"number": 7}})
    else:
        module.prepare(site, {"workflow_run": {"id": 2}})
    assert (site / "index.html").read_text() == ("new docs" if event_kind == "push" else "old docs")
    assert (site / "pr/7/index.html").read_text() == (
        "new preview" if event_kind in ("pull_request", "call") else "old preview"
    )
    assert ("preview=pr/7/" in output.read_text()) == (event_kind in ("pull_request", "call"))
    if event_kind == "fork":
        assert calls == [(1, "hosted-site")]
