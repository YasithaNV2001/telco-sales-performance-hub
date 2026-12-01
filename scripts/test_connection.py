"""Check that the service user can log in and reach the warehouse and the four layers.

Usage, from the project root:
    python -m scripts.test_connection

Exit codes: 0 all checks pass, 1 login failed or a check failed, 2 settings problem.
"""

from __future__ import annotations

import sys

from snowflake.connector.errors import Error as SnowflakeError

from scripts.connection import Settings, SettingsError, connect, public_key_fingerprint

EXPECTED_SCHEMAS = ("RAW", "CLEAN", "MART", "ML")

SESSION_SQL = """
SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_DATABASE(),
       CURRENT_REGION(), CURRENT_VERSION()
"""

# Reading INFORMATION_SCHEMA needs a running warehouse, so this also proves the role
# can resume TELCO_WH. It lists only the schemas the role is allowed to use.
SCHEMAS_SQL = "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA"


def report(label: str, value: str, problem: str | None) -> bool:
    """Print one check line and return True if it passed."""
    print(f"  {label:<10} {value:<26} {problem or 'ok'}")
    return problem is None


def main() -> int:
    try:
        settings = Settings.from_env()
        fingerprint = public_key_fingerprint(settings.load_private_key())
    except SettingsError as exc:
        print(f"Settings problem: {exc}", file=sys.stderr)
        return 2

    try:
        with connect(settings, query_tag="telco-hub:test_connection") as conn:
            with conn.cursor() as cur:
                cur.execute(SESSION_SQL)
                user, role, warehouse, database, region, version = cur.fetchone()
                cur.execute(SCHEMAS_SQL)
                schemas = {row[0] for row in cur.fetchall()}
    except SnowflakeError as exc:
        print(f"Login or query failed: {exc}", file=sys.stderr)
        print(f"Local key fingerprint: {fingerprint}", file=sys.stderr)
        print(f"It must equal RSA_PUBLIC_KEY_FP in DESC USER {settings.user}.", file=sys.stderr)
        return 1

    print(f"Connected to Snowflake {version} in {region}")
    results = []
    for label, actual, expected in (
        ("user", user, settings.user),
        ("role", role, settings.role),
        ("warehouse", warehouse, settings.warehouse),
        ("database", database, settings.database),
    ):
        # A NULL warehouse or database means the role lacks USAGE on it.
        matches = (actual or "").upper() == expected.upper()
        results.append(report(label, actual or "(none)", None if matches else f"expected {expected.upper()}"))

    missing = [name for name in EXPECTED_SCHEMAS if name not in schemas]
    found = ", ".join(name for name in EXPECTED_SCHEMAS if name in schemas) or "(none)"
    results.append(report("schemas", found, f"missing {', '.join(missing)}" if missing else None))

    print(f"  key        {fingerprint}")
    if all(results):
        print("All checks passed.")
        return 0
    print("Some checks failed.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
