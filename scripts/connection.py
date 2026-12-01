"""Open Snowflake connections for the project's scripts, using key-pair login.

Settings come from environment variables, normally loaded from the .env file in
the project root (.env.example lists the names). The private key lives outside
the repo; it is decrypted in memory here and never printed or written anywhere.

Usage:
    from scripts.connection import connect

    with connect(query_tag="telco-hub:load_raw") as conn:
        ...
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

import snowflake.connector
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.types import PrivateKeyTypes
from dotenv import load_dotenv
from snowflake.connector import SnowflakeConnection

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"

# The passphrase is not listed: it is optional, since an unencrypted key needs none.
REQUIRED_SETTINGS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_ROLE",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_DATABASE",
    "SNOWFLAKE_PRIVATE_KEY_PATH",
)


class SettingsError(RuntimeError):
    """A connection setting is missing, wrong or unsafe."""


@dataclass(frozen=True)
class Settings:
    """Connection settings. The passphrase is left out of repr so it can't leak into logs."""

    account: str
    user: str
    role: str
    warehouse: str
    database: str
    private_key_path: Path
    private_key_passphrase: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> Settings:
        """Read the settings, loading .env first. Variables already set in the shell win."""
        load_dotenv(ENV_FILE)
        missing = [name for name in REQUIRED_SETTINGS if not os.getenv(name, "").strip()]
        if missing:
            hint = "" if ENV_FILE.is_file() else " Copy .env.example to .env and fill it in."
            raise SettingsError(f"Missing settings: {', '.join(missing)}.{hint}")

        return cls(
            account=os.environ["SNOWFLAKE_ACCOUNT"].strip(),
            user=os.environ["SNOWFLAKE_USER"].strip(),
            role=os.environ["SNOWFLAKE_ROLE"].strip(),
            warehouse=os.environ["SNOWFLAKE_WAREHOUSE"].strip(),
            database=os.environ["SNOWFLAKE_DATABASE"].strip(),
            private_key_path=_resolve_key_path(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"]),
            private_key_passphrase=os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE") or None,
        )

    def load_private_key(self) -> PrivateKeyTypes:
        """Decrypt the private key file in memory."""
        password = self.private_key_passphrase.encode() if self.private_key_passphrase else None
        try:
            return serialization.load_pem_private_key(
                self.private_key_path.read_bytes(), password=password
            )
        except TypeError as exc:
            # A passphrase is missing for an encrypted key, or given for a plain one.
            raise SettingsError(f"Passphrase setting does not fit the key file: {exc}") from exc
        except ValueError as exc:
            raise SettingsError(
                "Could not read the private key: wrong passphrase, or not a PEM key file."
            ) from exc


def _resolve_key_path(raw: str) -> Path:
    """Expand ~ and %USERPROFILE%, check the file exists, and refuse keys inside the repo."""
    path = Path(os.path.expandvars(raw.strip())).expanduser().resolve()
    if not path.is_file():
        raise SettingsError(f"Private key file not found: {path}")
    if path.is_relative_to(PROJECT_ROOT):
        raise SettingsError(
            "The private key is inside the project folder. Move it to ~/.snowflake_keys/ "
            "so it can never be committed."
        )
    return path


def public_key_fingerprint(private_key: PrivateKeyTypes) -> str:
    """SHA-256 fingerprint of the public half, in the form Snowflake shows as RSA_PUBLIC_KEY_FP."""
    der = private_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return "SHA256:" + base64.b64encode(hashlib.sha256(der).digest()).decode("ascii")


def connect(settings: Settings | None = None, *, query_tag: str) -> SnowflakeConnection:
    """Open a key-pair connection as the configured service user.

    The query tag labels every statement in Snowsight's query history, so the
    work and cost of each script can be traced back to it.
    """
    settings = settings or Settings.from_env()
    return snowflake.connector.connect(
        account=settings.account,
        user=settings.user,
        role=settings.role,
        warehouse=settings.warehouse,
        database=settings.database,
        authenticator="SNOWFLAKE_JWT",
        private_key=settings.load_private_key(),
        query_tag=query_tag,
        login_timeout=60,
        # The scripts never leave async queries running, so always log out on close.
        enable_server_session_keep_alive_auto_detection=False,
    )
