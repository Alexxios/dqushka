"""PostgreSQL transactions for first-administrator provisioning and opaque sessions."""

import hashlib
import re
import secrets
from ipaddress import IPv4Address, IPv6Address
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from pydantic import SecretStr

from iam.database import DatabaseUnavailableError, connect

USERNAME_PATTERN = r"^[A-Za-z0-9._-]{1,128}$"
MAX_PASSWORD_LENGTH = 1024
HASHER = PasswordHasher(type=Type.ID)
# An unknown account still incurs one password verification.
_DUMMY_HASH = HASHER.hash(secrets.token_bytes(32))
# Bound Argon2 memory usage per API worker.
_VERIFY_SLOTS = BoundedSemaphore(2)


class AlreadyInitializedError(Exception):
    pass


class LoginLimitedError(Exception):
    pass


def bootstrap(username: str, password: SecretStr) -> None:
    if re.fullmatch(USERNAME_PATTERN, username) is None:
        raise ValueError("Use 1–128 ASCII letters, digits, dots, underscores or hyphens.")
    if not 12 <= len(password.get_secret_value()) <= MAX_PASSWORD_LENGTH:
        raise ValueError("Use a password of 12–1024 characters.")
    with connect() as conn:
        conn.execute("LOCK TABLE iam_accounts IN SHARE ROW EXCLUSIVE MODE")
        if conn.execute("SELECT 1 FROM iam_accounts LIMIT 1").fetchone():
            raise AlreadyInitializedError("The first account has already been provisioned.")
        conn.execute(
            "INSERT INTO iam_accounts (username, password_hash, role) VALUES (%s, %s, 'administrator')",
            (username, HASHER.hash(password.get_secret_value())),
        )


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("ascii")).digest()


def login(
    username: str, password: SecretStr, address: IPv4Address | IPv6Address
) -> SecretStr | None:
    with _VERIFY_SLOTS, connect() as conn:
        # Fixed lock order and distinct namespaces serialize each independent quota
        # across processes. At READ COMMITTED the next statement sees the prior commit.
        conn.execute("SELECT pg_advisory_xact_lock(1, hashtext(%s))", (username,))
        conn.execute("SELECT pg_advisory_xact_lock(2, hashtext(%s))", (str(address),))
        limited = conn.execute(
            """
            SELECT EXISTS (SELECT 1 FROM iam_login_failures
                           WHERE username = %s AND failed_at > statement_timestamp() - interval '60 seconds'
                           OFFSET 4)
                OR EXISTS (SELECT 1 FROM iam_login_failures
                           WHERE address = %s AND failed_at > statement_timestamp() - interval '60 seconds'
                           OFFSET 4)
            """,
            (username, address),
        ).fetchone()
        if limited == (True,):
            raise LoginLimitedError()
        account = conn.execute(
            "SELECT subject_id, password_hash FROM iam_accounts WHERE username = %s", (username,)
        ).fetchone()
        try:
            HASHER.verify(account[1] if account else _DUMMY_HASH, password.get_secret_value())
        except VerifyMismatchError:
            account = None
        except InvalidHashError, VerificationError:
            raise DatabaseUnavailableError("Stored password hash cannot be verified") from None
        if account is None:
            conn.execute(
                """DELETE FROM iam_login_failures WHERE failure_id IN (
                       SELECT failure_id FROM iam_login_failures
                       WHERE failed_at <= statement_timestamp() - interval '60 seconds'
                       ORDER BY failed_at LIMIT 100 FOR UPDATE SKIP LOCKED
                   )"""
            )
            conn.execute(
                "INSERT INTO iam_login_failures (username, address) VALUES (%s, %s)",
                (username, address),
            )
            # Exiting normally commits this failed attempt before the caller returns 401.
            return None
        token = SecretStr(secrets.token_urlsafe(32))
        conn.execute(
            """INSERT INTO iam_sessions (token_hash, subject_id, expires_at)
               VALUES (%s, %s, clock_timestamp() + interval '8 hours')""",
            (token_digest(token.get_secret_value()), account[0]),
        )
        return token


def logout(token: str) -> bool:
    if re.fullmatch(r"[a-zA-Z0-9_-]{43}", token) is None:
        return False
    with connect() as conn:
        row = conn.execute(
            """UPDATE iam_sessions SET revoked_at = clock_timestamp()
               WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > clock_timestamp()
               RETURNING subject_id""",
            (token_digest(token),),
        ).fetchone()
        return row is not None
