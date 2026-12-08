"""Exercise the native report inputs supplied to the official Allure action."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from scripts.reports.cleanup import closed_previews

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
            json.dumps(
                {"name": scope, "stats": {"total": 0}, "remoteHref": "https://stale.example/"}
            )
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
        assert "remoteHref" not in json.loads((target / scope / "allure/summary.json").read_text())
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


def test_publication_preserves_main_and_serializes_deployment():
    pr = workflow("pull-request")
    assert pr["jobs"]["publish"]["uses"] == "./.github/workflows/publish-reports.yml"
    assert "github.event.pull_request.head.sha" in pr["jobs"]["publish"]["with"]["head-sha"]
    assert pr["jobs"]["required"]["needs"] == ["checks", "publish", "summary"]
    publisher = workflow("publish-reports")["jobs"]["publish"]
    assert publisher["concurrency"]["group"] == workflow("cleanup-previews")["concurrency"]["group"]
    assert workflow("ci")["concurrency"]["group"] != publisher["concurrency"]["group"]
    checkouts = [step for step in publisher["steps"] if "checkout@" in step.get("uses", "")]
    assert [step["with"]["ref"] for step in checkouts] == [
        "${{ github.event.repository.default_branch }}",
        "gh-pages",
    ]
    publish = next(
        step for step in publisher["steps"] if step.get("name") == "Update main site or PR preview"
    )
    assert publish["with"]["force"] is False
    assert publish["with"]["clean-exclude"] == "${{ inputs.pr-number == 0 && 'pr-preview/' || '' }}"
    url = next(step for step in publisher["steps"] if step.get("id") == "url")
    assert "steps.deploy.outcome == 'success'" in url["if"]
    cleanup = workflow("cleanup-previews")["jobs"]["cleanup"]
    assert cleanup["steps"][0]["with"]["ref"] == "${{ github.event.repository.default_branch }}"


@pytest.mark.parametrize(
    "state,sha,repo,ready",
    [
        ("open", "a" * 40, "owner/repo", True),
        ("closed", "a" * 40, "owner/repo", False),
        ("open", "b" * 40, "owner/repo", False),
        ("open", "a" * 40, "fork/repo", False),
    ],
)
def test_publisher_rechecks_current_local_pr(tmp_path, state, sha, repo, ready):
    assert shutil.which("jq"), "jq is required for workflow regression tests"
    step = workflow("publish-reports")["jobs"]["publish"]["steps"][0]
    response = tmp_path / "response.json"
    response.write_text(
        json.dumps({"state": state, "head": {"sha": sha, "repo": {"full_name": repo}}})
    )
    gh = tmp_path / "gh"
    gh.write_text('#!/bin/sh\ncat "$RESPONSE"\n')
    gh.chmod(0o755)
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", step["run"]],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "GH_REPO": "owner/repo",
            "PR_NUMBER": "19",
            "HEAD_SHA": "a" * 40,
            "RESPONSE": str(response),
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert output.exists() == ready
    if ready:
        assert output.read_text() == "ready=true\n"


def test_deployed_url_keeps_pages_project_or_custom_domain_path(tmp_path):
    step = next(
        step
        for step in workflow("publish-reports")["jobs"]["publish"]["steps"]
        if step.get("id") == "url"
    )
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", step["run"]],
        env={
            **os.environ,
            "PAGE_URL": "https://reports.example/team/project/",
            "PR_NUMBER": "19",
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert output.read_text() == "href=https://reports.example/team/project/pr-preview/pr-19/\n"


def test_cleanup_preserves_open_reopened_and_unrelated_paths(tmp_path):
    (tmp_path / "index.html").write_text("main site")
    root = tmp_path / "pr-preview"
    for name in ("pr-1", "pr-2", "pr-3", "assets", "pr-invalid"):
        (root / name).mkdir(parents=True)
    (root / "pr-4").symlink_to(tmp_path, target_is_directory=True)
    calls = []

    def state(number):
        calls.append(number)
        return "open" if number == 3 else "closed"

    assert closed_previews(tmp_path, {1}, state) == ["pr-preview/pr-2"]
    assert calls == [2, 3]
    assert (tmp_path / "index.html").read_text() == "main site"


def test_cleanup_rejects_symlinked_preview_root(tmp_path):
    (tmp_path / "pr-preview").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        closed_previews(tmp_path, set(), lambda number: "closed")
