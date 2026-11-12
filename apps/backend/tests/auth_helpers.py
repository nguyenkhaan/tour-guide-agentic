"""Synthetic JWT helpers shared by unit tests; never use real signing material here."""

import os
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import jwt

SYNTHETIC_ACCESS_MATERIAL = "synthetic-access-signing-material-for-unit-tests-only"
SYNTHETIC_REFRESH_MATERIAL = "synthetic-refresh-signing-material-for-unit-tests-only"
SYNTHETIC_AUTH_ENV = {
    "ACCESS_SECRET": SYNTHETIC_ACCESS_MATERIAL,
    "REFRESH_SECRET": SYNTHETIC_REFRESH_MATERIAL,
    "JWT_ALGORITHM": "HS256",
}


def make_token(
    subject: str,
    role: str | None = "user",
    *,
    token_type: str = "access",
    secret: str | None = None,
    lifetime: timedelta = timedelta(minutes=5),
    **overrides: Any,
) -> str:
    """Build a JWT with every claim the auth layer requires; `None` overrides drop a claim."""
    now = datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": subject,
        "jti": uuid.uuid4().hex,
        "type": token_type,
        "role": role if token_type == "access" else None,
        "iat": now,
        "exp": now + lifetime,
    }
    claims.update(overrides)
    claims = {key: value for key, value in claims.items() if value is not None}
    if secret is None:
        secret = SYNTHETIC_ACCESS_MATERIAL if token_type == "access" else SYNTHETIC_REFRESH_MATERIAL
    return jwt.encode(claims, secret, algorithm="HS256")


def make_access_token(subject: str, role: str = "user", **overrides: Any) -> str:
    return make_token(subject, role, **overrides)


def bearer_headers(subject: str, role: str = "user") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_access_token(subject, role)}"}


def use_synthetic_auth(test_case: unittest.TestCase) -> None:
    """Set synthetic ACCESS_SECRET/REFRESH_SECRET for the current test only."""
    env_patch = patch.dict(os.environ, SYNTHETIC_AUTH_ENV)
    env_patch.start()
    test_case.addCleanup(env_patch.stop)
