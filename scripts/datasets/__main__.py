"""Prepare the local test source without starting application infrastructure."""

import argparse
import subprocess

from scripts.datasets.files import DATASETS, build, verify_files
from scripts.datasets.postgres import compose, execute, seed_sql, verify_database


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("build", "seed", "verify"):
        child = commands.add_parser(command)
        child.add_argument("dataset", choices=DATASETS, nargs="?", default="tiny")
        if command == "verify":
            child.add_argument(
                "--files-only", action="store_true", help="Verify exports without Docker"
            )
    commands.add_parser("up")
    commands.add_parser("down")
    args = parser.parse_args()
    try:
        match args.command:
            case "build":
                print(build(args.dataset))
            case "up":
                subprocess.run([*compose(), "up", "-d", "--wait"], check=True, timeout=180)
            case "down":
                subprocess.run([*compose(), "down"], check=True, timeout=60)
            case "seed":
                execute(seed_sql(args.dataset))
                print(f"Seeded {args.dataset}: baseline and defects")
            case "verify":
                verify_files(args.dataset)
                if not args.files_only:
                    verify_database(args.dataset)
                print(
                    f"Verified {args.dataset}: files"
                    + ("" if args.files_only else " and PostgreSQL")
                )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
