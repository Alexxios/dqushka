"""Remove closed PR previews using only trusted default-branch code."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from scripts.reports.artifacts import REPOSITORY, api, pages


def closed_previews(site: Path, open_numbers: set[int], state) -> list[str]:
    root = site / "pr-preview"
    if root.is_symlink():
        raise ValueError("Preview root must not be a symlink")
    if not root.exists():
        return []
    if not root.is_dir():
        raise ValueError("Preview root must be a directory")
    result = []
    for child in sorted(root.iterdir()):
        match = re.fullmatch(r"pr-([1-9][0-9]*)", child.name)
        if not match or child.is_symlink() or not child.is_dir():
            continue
        number = int(match[1])
        # Recheck individually so a PR reopened during the listing is preserved.
        if number not in open_numbers and state(number) == "closed":
            result.append(f"pr-preview/{child.name}")
    return result


def main():
    site = Path(sys.argv[1]).resolve()
    open_numbers = {int(pr["number"]) for pr in pages(f"repos/{REPOSITORY}/pulls?state=open")}
    paths = closed_previews(
        site, open_numbers, lambda number: api(f"repos/{REPOSITORY}/pulls/{number}")["state"]
    )
    if not paths:
        return
    # Paths come only from the strict numeric directory pattern above.
    subprocess.run(["git", "rm", "-r", "--ignore-unmatch", "--", *paths], cwd=site, check=True)
    changed = subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=site)
    if not changed.strip():
        return
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=github-actions[bot]",
            "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit",
            "-m",
            "chore: remove closed PR previews",
        ],
        cwd=site,
        check=True,
    )
    subprocess.run(["git", "push", "origin", "HEAD:gh-pages"], cwd=site, check=True)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write("changed=true\n")
    print(json.dumps({"removed": paths}))


if __name__ == "__main__":
    main()
