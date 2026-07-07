"""Host-only script: mint an AI access code.

Generates a random code, persists only its SHA-256 hash, and prints the
plaintext EXACTLY ONCE to stdout. The operator copies it and hands it to the
intended user through a side channel. The plaintext never appears in the DB,
logs, or any response body after minting.

Usage:
    cd backend
    ./.venv/Scripts/python.exe -m app.scripts.mint_access_code \\
        --label "Demo user" \\
        --daily-call-quota 50 \\
        --max-redemptions 1 \\
        --expires-in-days 30

If --expires-in-days is omitted, the code never expires.
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sys
from datetime import UTC, datetime, timedelta

from app.db.session import SessionLocal
from app.models.access_code import AccessCode


def _generate_code() -> str:
    return "CLF-" + secrets.token_hex(8).upper()


def main() -> None:
    parser = argparse.ArgumentParser(description="Mint an AI access code.")
    parser.add_argument("--label", required=True, help="Human-readable label for this code.")
    parser.add_argument(
        "--daily-call-quota", type=int, default=20,
        help="Per-user daily AI call quota granted by this code (default: 20).",
    )
    parser.add_argument(
        "--max-redemptions", type=int, default=None,
        help="Maximum times this code can be redeemed (default: unlimited).",
    )
    parser.add_argument(
        "--expires-in-days", type=int, default=None,
        help="Code validity in days from now (default: no expiry).",
    )
    args = parser.parse_args()

    plaintext = _generate_code()
    code_hash = hashlib.sha256(plaintext.encode()).hexdigest()

    expires_at = None
    if args.expires_in_days is not None:
        expires_at = datetime.now(UTC) + timedelta(days=args.expires_in_days)

    db = SessionLocal()
    try:
        access_code = AccessCode(
            code_hash=code_hash,
            label=args.label,
            daily_call_quota=args.daily_call_quota,
            active=True,
            expires_at=expires_at,
            max_redemptions=args.max_redemptions,
            times_redeemed=0,
        )
        db.add(access_code)
        db.commit()
    finally:
        db.close()

    print(plaintext)
    # The plaintext appears exactly once above and nowhere else after this.


if __name__ == "__main__":
    main()
