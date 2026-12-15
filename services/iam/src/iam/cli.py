"""Explicit operator commands. The administrator password is read only with echo disabled."""

import argparse
import getpass
import warnings

import psycopg
from pydantic import SecretStr

from iam.auth import AlreadyInitializedError, bootstrap
from iam.database import DatabaseUnavailableError, connect, current_revision, migrate


def main() -> None:
    parser = argparse.ArgumentParser(prog="dq-iam")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate")
    commands.add_parser("version")
    admin = commands.add_parser("bootstrap-admin")
    admin.add_argument("username")
    args = parser.parse_args()
    try:
        if args.command == "migrate":
            migrate()
        elif args.command == "version":
            with connect() as conn:
                print(current_revision(conn))
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = SecretStr(getpass.getpass("Administrator password: "))
                if password != SecretStr(getpass.getpass("Confirm password: ")):
                    raise ValueError("Passwords differ.")
            bootstrap(args.username, password)
            print("Administrator created.")
    except getpass.GetPassWarning, EOFError:
        parser.exit(1, "A terminal with hidden input is required.\n")
    except (AlreadyInitializedError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    except DatabaseUnavailableError, psycopg.Error:
        parser.exit(
            1, "IAM database unavailable. Check IAM_DATABASE_URL and the migration version.\n"
        )
