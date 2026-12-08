# CI and GitHub Pages reports

## Checks

`checks.yml` is shared by default-branch and pull-request workflows. It discovers
`services/*/pyproject.toml` and `libs/*/pyproject.toml` for a dynamic job matrix,
including an independent `monorepo` job even when there are no members.
`fail-fast: false` lets healthy members finish when another fails collection.
A separate tooling job checks the generated README and builds documentation.

The root scope is named `monorepo` because it includes tooling and infrastructure
checks as well as cross-member integration tests. Use `just check monorepo`;
the former scope name `integration` is no longer accepted. New environments and
outputs use `.venvs/monorepo/` and `reports/monorepo/`. Old ignored directories
are not reused or silently presented as new check results. Allure history uses
`.allure-history/monorepo.jsonl`; it starts independently of the old scope's history.

Historical audit/AI records retain the commands that were actually run.
The `tests/integration/` directory still describes a kind of test, not a scope.

Pants owns the dependency graph and CI target selection. Each member scaffold
includes a `BUILD` file covering its Python sources, tests, and other files.
Pants infers first-party dependencies from Python imports. uv continues to own
package installation and its lockfile; Just runs lint, type checks, and tests.
For runtime relationships that cannot be inferred from imports, add an explicit
dependency such as `libs/common:member` to the consumer's `python_sources` target
in its `BUILD` file. Manifest declarations alone do not create Pants graph edges.

PR discovery runs `pants --changed-since=<merge-base> --changed-dependents=transitive list`
and converts its target addresses into unique member paths with `jq`. Monorepo
always runs. Member metadata/assets are dependencies of that member's Python
targets; shared configuration, lockfiles, and tooling are dependencies of all
members. Deletions and renames run the full matrix because a removed import may
no longer have an owner in the current graph. Default-branch publication also
checks every member, keeping published reports and Allure history complete.

Install the [Pants launcher](https://www.pantsbuild.org/stable/docs/getting-started/installing-pants)
for local queries; `pants.toml` pins the engine version. CI installs it in discovery.
There is no generated dependency graph or dependency regeneration command:

```bash
pants dependencies --transitive services/api:member
pants dependents --transitive libs/common::
pants --changed-since=HEAD --changed-dependents=transitive list
```

See [Pants target selection](https://www.pantsbuild.org/stable/docs/using-pants/advanced-target-selection)
for native filters and changed-file options. PRs build Allure reports for selected
scopes only; unselected members have unavailable results in the combined artifact.

The same Just commands run locally and in CI:

```bash
just check services/api
just test libs/common
just lint monorepo
just typecheck services/api
just check
just reports
```

Each member's pytest invocation runs from its directory, installs its declared
workspace/runtime dependencies and shared dev tools into `.venvs/<group>/<name>`,
and measures only its own `src/`. The shared uv lockfile still resolves the whole
workspace. Separate environments expose imports of unrelated workspace packages;
they do not prevent access to transitive or tooling dependencies.

Monorepo tests use a separate environment with all members installed. Their
coverage does not contribute to member badges. Empty monorepo suites are
allowed; empty member suites fail. Root scripts and all root tests are linted
under the monorepo scope, along with the shared root `conftest.py`. Members
run their own lint and formatting checks.

ty runs in the same scope environments as pytest: `src/` and `tests/` for a member,
or `conftest.py`, `scripts/`, and `tests/` for monorepo. `just typecheck [scope]`
is included in `just check` and each CI matrix job. Type errors fail the check;
diagnostics appear in the command output and CI logs.

Native Ruff, pytest, coverage, and Allure outputs go directly to each scope's
report directory. `scripts/reports/build.py` only summarizes those outputs; it neither
runs checks nor partitions workspace-wide results. Missing results/tool errors
show unavailable, empty suites show no tests, and skipped suites show skipped.
Reports are published after failing checks when report generation succeeds;
the checks keep their failure status. PRs retain artifacts; eligible PRs receive the official Allure summary described below.

## Browser failure videos

Monorepo, service, and library pytest configurations enable
`--video=retain-on-failure`. Tests using pytest-playwright's managed browser
fixtures record videos; passing-test recordings are discarded. Install the
browser before running UI tests, for example
`uv run --group dev python -m playwright install chromium`. Linux CI also needs
`playwright install --with-deps chromium` and the application under test running.
Tests that do not use a browser do not launch one.

Raw videos live under `reports/<scope>/playwright/<test>/`. The root `conftest.py`
attaches finalized WebM files to the corresponding failed Allure test, including
setup or teardown failures when a recording exists. Member pytest configurations
set `--confcutdir=../..` to load this shared hook while retaining their own test
and coverage settings. No per-test attachment code is needed.

Allure copies attachments into `reports/<scope>/allure-results/`; the existing
artifact and Allure report jobs retain them. `just test <scope>` clears that
scope's old videos and Allure results before running. Override recording when
needed with `PYTEST_ADDOPTS='--video=off' just test <scope>`. Contexts created
manually outside the pytest-playwright fixtures need their own recording setup.

This follows the [Allure pytest-playwright video guide](https://allurereport.org/docs/guides/pytest-playwright-video/),
with attachment after the teardown report so pytest-playwright has finished
retaining its artifacts. Attachment errors are logged without replacing the
test's original failure.

## One-time badge setup

Cookiecutter and local scaffolding require no repository name or URL. READMEs
initially contain neutral **not published** Shields badges.

1. Create the GitHub repository and select **GitHub Actions** as its Pages source.
2. Under Settings → Actions → General → Workflow permissions, enable **Allow
   GitHub Actions to create and approve pull requests**. Organization policy must
   permit this setting.
3. Create a maintenance Issue and set the Actions repository variable
   `REPOSITORY_MAINTENANCE_ISSUE` to its number; see [repository setup](repository-setup.md).
4. Push the project. After a successful Pages deployment, `bootstrap-badges.yml`
   reads the actual Pages URL from GitHub (including custom domains) and opens
   a `docs/bootstrap-badges-<run>-<attempt>` PR. If PR creation was disabled, enable it
   and rerun the failed setup workflow from Actions.
5. If the PR's checks await approval, select **Approve workflows to run**. Review
   and merge the PR. It binds badge links in existing member READMEs and in the
   service, library, and workspace README templates, then regenerates the workspace
   README. It deletes both its workflow and `scripts/codegen/bind_badges.py` in that PR.

The setup uses the built-in `GITHUB_TOKEN` with `contents: write` and
`pull-requests: write`; no custom token or secret is required. The workflow file
change is a deletion only. The PR does not create or modify workflow YAML.
GitHub can require approval before running checks on token-created PRs; see
[GitHub's workflow-triggering rules](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#triggering-a-workflow-from-a-workflow).

Reruns leave an existing open proposal unchanged to preserve its history during
review. If it needs updating from `main`, use a merge commit; after closing it,
rerunning may create a fresh proposal. Automated commits use the GitHub Actions
bot identity. The workflow only responds to default-branch
publication from this repository and checks that the deployment job succeeded,
even when some member checks failed. It never uses PR artifacts or code.

Future `just new-service` and `just new-lib` commands render direct links from
the bound templates without Git/network access or a saved URL configuration.
Running Cookiecutter directly on either member template works the same way.
The setup preserves member prose and updates only standalone Shields lint,
tests, and coverage badge lines. Normal codegen never rewrites member READMEs.

After a Pages/domain move, update the plain report URLs and URL-encoded Shields
endpoints in existing member READMEs, `templates/service/*/README.md`,
`templates/lib/*/README.md`, and `templates/readme/header.md.jinja`, then run
`just codegen`. Shields needs public access to the endpoint JSON.

## Published layout

```text
/
├── index.html                         MkDocs documentation
├── ci-reports/                        This guide
└── reports/
    ├── index.html                     Links and status for every scope
    ├── services/<name>/
    │   ├── index.html                 Only this service's check results
    │   ├── badges/{lint,tests,coverage}.json
    │   ├── coverage/                  Only its source, from its tests
    │   ├── allure/                    Its Allure report and trends
    │   ├── allure-results/            Native results and attachments
    │   ├── playwright/                Retained browser failure videos
    │   ├── history.jsonl              Published Allure history snapshot
    │   ├── junit.xml
    │   ├── coverage.xml, coverage.json
    │   ├── ruff.json, ruff-format.json
    │   ├── lint.exit, format.exit, test.exit
    │   └── summary.json
    ├── libs/<name>/                   Same layout for each library
    └── monorepo/                      Shared tooling, infrastructure and cross-member results
```

The `gh-pages` branch stores the default site and PR previews. Deployment uploads
an Actions Pages artifact from that branch; Pages keeps **GitHub Actions** as its source.
Coverage pages exist only when data is available. Every badge opens its own
member's report, which links to its coverage and Allure pages.

## Allure history

The reporting job restores `.allure-history/` from a default-branch cache and
builds an Allure report for each scope using a separate `<scope>.jsonl` history
file. It then saves the histories using a unique run/attempt key. Failed test
runs still enter history. Default-branch workflows are serialized to avoid
competing history updates. Cache eviction starts new history.

PRs restore history from their base branch (`github.base_ref`) but never save it back. Each scope's
artifact is uploaded even if its checks fail; the reporting job collects them
into `check-reports` and, on the default branch, the Pages artifact.


## PR summaries

[The official Allure action](https://github.com/allure-framework/allure-action/tree/v0.9.0)
(`allure-framework/allure-action@v0.9.0`) creates and updates the PR's
**Allure Report Summary** comment directly from `pull-request.yml`, following the
[web template](https://github.com/Alexxios/template/tree/9b11d26c2859a336f78cff61116754b82efe8707/src/web).
Allure owns the Markdown rendering, test statistics and comment updates. The table
has one row per scope, including empty suites, with Name, Duration, Stats, New,
Flaky, Retry and Report columns. Scope names come from `allure awesome --name`.
The existing Tests/Lint table and failed-test list remain in the checks job summary;
lint and type-check failures continue to fail **Repository checks**.

The summary job downloads `check-reports` from the current run and collects only
native `<scope>/allure/` directories into `allure-reports/`. This excludes the
workspace's custom `summary.json` files from the action's recursive scan.
Collection works with `integration`, `monorepo`, `services/*` and `libs/*` without
a hardcoded scope allowlist, so a root-scope rename does not hide the report.

The job runs once Allure generation and artifact upload succeed, including after
failed tests, and waits for the preview publication job. If report generation or upload fails, no new Allure comment is
posted; inspect the failed job and any retained artifacts. Runs for each PR share
a concurrency queue (`queue: max`, without cancelling an active run), so their
reporting jobs do not write comments concurrently. Allure updates its existing
comment on subsequent runs and retries.

Only same-repository PRs with a writable token run the summary job. Fork and
Dependabot PRs keep their artifacts and job summaries but skip the PR comment.
The summary job has `actions: read`, `contents: read`, `pull-requests: write` and
`checks: write`; it does not check out PR code, install project dependencies or
execute downloaded reports. The previous `workflow_run` comment publisher is
removed. Until that deletion reaches the default branch, GitHub can still run
the old publisher alongside the new action on this PR.

## Hosted PR reports and `remote-href`

The publication flow follows
[python-course-project](https://github.com/Alexxios/python-course-project/tree/1f8e4d7fdc706baaa0989b800844ddaaa4ccfc91/.github/workflows).
`publish-reports.yml` stores the current PR artifact under
`gh-pages:pr-preview/pr-<number>/`, uploads the complete site, and waits for
`actions/deploy-pages` to succeed. Its output uses the actual deployed Pages URL,
including a custom domain/project prefix. Only then does the summary job supply
`remote-href` to Allure action. **Report → View** opens the scope's Allure report;
New/Flaky/Retry links use the same hosted report with Allure filters.

Allure directory paths are preserved, so a preview root such as
`https://alexxios.github.io/dqushka/pr-preview/pr-19/` resolves the monorepo report
at `monorepo/allure/`. An embedded `remoteHref` is cleared before rendering to
avoid retaining an old link when publication fails. Failed publication still
allows the statistics summary, but fails **Repository checks** for an eligible
same-repository PR. Fork and Dependabot runs skip both publication and comments.

The publisher checks the PR's open state, repository and current head while holding
the shared `default-branch-pages` lock. It checks out only default-branch code;
reports and the `gh-pages` tree are never executed. It uses
`JamesIves/github-pages-deploy-action@v4` with `force: false` and the GitHub Actions
bot identity. Before the first preview, it seeds the root site from the latest
successful default-branch run's documentation and reports. Missing bootstrap
artifacts fail publication instead of replacing the root site with a placeholder.

Default-branch deployments update the root and preserve `pr-preview/`. Publishers
and cleanup hold the same concurrency lock through the Pages deployment, while
default-branch checks use a separate group to avoid nested lock deadlocks.
The badge setup workflow recognizes the reusable publisher's successful job.

`cleanup-previews.yml` runs on PR close, daily and on manual dispatch. It uses
trusted default-branch code, removes only closed numeric PR directories, rechecks
reopened PRs and preserves the main site, open previews and unrelated paths.
It redeploys after a removal. The live preview tree is cleaned; Git history is
preserved. Raw workflow artifacts retain their 14-day lifetime independently.

### Pages environment setup

Keep Pages source **GitHub Actions**. The `github-pages` environment must allow
`main` and the deployment branch pattern `refs/pull/*/merge`; this is the ref used
by the same-repository PR workflow. See
[GitHub deployment branch rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#deployment-branches-and-tags).
The workflow excludes fork and Dependabot PRs. Hosted reports are active HTML
from repository collaborators on the Pages origin; only trusted collaborators
should have repository write access. No custom secret is needed.

Publisher permissions are `contents: write` for `gh-pages`, `actions: read`,
`pull-requests: read`, `pages: write` and `id-token: write`. Test jobs retain read-only
permissions. Existing main-branch review and status-check protections are unchanged.
The new publisher runs during this PR without executing its application/scripts;
cleanup becomes active once its default-branch workflow and script are merged.
