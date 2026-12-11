"""Database operations shared by the web API and local administrator."""

import argparse
import secrets
import warnings
from datetime import UTC, datetime, timedelta
from getpass import GetPassWarning, getpass
from hashlib import sha256

from argon2 import PasswordHasher
from pydantic import ValidationError
from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Integer,
    MetaData,
    RowMapping,
    Table,
    Text,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

from app import database

# The first release has a single owner, stored as owner_account.id = 1.
OWNER_ID = 1

metadata = MetaData()
stamp = DateTime(timezone=True)
access = Table(
    "owner_access",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("setup_digest", Text),
    Column("setup_expires_at", stamp),
    Column("failures", Integer),
    Column("blocked_until", stamp),
)
account = Table(
    "owner_account",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    *(
        Column(key, Text)
        for key in (
            "username",
            "password_hash",
            "display_name",
            "theme",
            "locale",
            "timezone",
        )
    ),
)
sessions = Table(
    "owner_session",
    metadata,
    Column("digest", Text, primary_key=True),
    Column("expires_at", stamp),
)
hasher = PasswordHasher()
clear = {"failures": 0, "blocked_until": None}


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def lock(conn: Connection) -> RowMapping:
    # Serialize credentials, revocations and session changes for the sole owner.
    return conn.execute(select(access).with_for_update()).mappings().one()


def setup_code() -> str:
    token = secrets.token_urlsafe(24)
    with database.engine().begin() as conn:
        lock(conn)
        if conn.scalar(select(account.c.id)):
            raise ValueError("Owner already configured.")
        conn.execute(
            access.update().values(
                setup_digest=digest(token),
                setup_expires_at=datetime.now(UTC) + timedelta(minutes=15),
                **clear,
            )
        )
    return token


def reset_password(password: str) -> None:
    if not password:
        raise ValueError("Enter a password.")
    with database.engine().begin() as conn:
        lock(conn)
        if not conn.scalar(select(account.c.id)):
            raise ValueError("Set up the owner first.")
        conn.execute(account.update().values(password_hash=hasher.hash(password)))
        conn.execute(sessions.delete())
        conn.execute(access.update().values(**clear))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup-code", "reset-password"])
    args = parser.parse_args()
    warnings.simplefilter("error", GetPassWarning)
    try:
        if args.action == "setup-code":
            print(setup_code())
        else:
            password = getpass("New password: ")
            if password != getpass("Confirm new password: "):
                raise ValueError("Passwords differ.")
            reset_password(password)
            print("Password changed. All sessions revoked.")
    except (ValidationError, SQLAlchemyError):
        parser.error("Owner database unavailable.")
    except (GetPassWarning, EOFError):
        parser.error("Use an interactive terminal with hidden input.")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
