"""Deterministic user profile service backed by AsyncSession."""

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.user_profiles import UserProfileModel
from src.modules.profile.profile_dto import UpdateUserProfileRequest, UserProfileResponse

_REDACTED = "[REDACTED]"
_SENSITIVE_KEY_EXACT = frozenset({"lat", "lon", "lng", "auth"})
_SENSITIVE_KEY_FRAGMENTS = (
    "authorization",
    "auth_header",
    "token",
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "credential",
    "approval_id",
    "email",
    "phone",
    "mobile",
    "latitude",
    "longitude",
    "coordinates",
    "exact_location",
)
_TEXT_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?i)(authorization\s*[:=]\s*)(?:bearer\s+)?['\"]?[^\s'\",;]+['\"]?"),
        rf"\1{_REDACTED}",
    ),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{6,}"), rf"\1{_REDACTED}"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        _REDACTED,
    ),
    (
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|"
            r"jwt[_-]?secret|password|passwd|secret|token|approval_id)(\s*[:=]\s*)"
            r"(['\"]?)([^\s'\",;&]+)\3"
        ),
        rf"\1\2{_REDACTED}",
    ),
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,}|"
            r"ghp_[A-Za-z0-9]{20,}|sb_secret_[A-Za-z0-9_-]{10,})\b"
        ),
        _REDACTED,
    ),
    (re.compile(r"://([^/\s@]+)@"), rf"://{_REDACTED}@"),
    (re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE), _REDACTED),
    (re.compile(r"(?<!\d)(?:\+?84|0)(?:[ .-]?\d){9}(?!\d)"), _REDACTED),
    (re.compile(r"(?<!\d)0\d{11}(?!\d)"), _REDACTED),
    (
        re.compile(r"(?<!\d)[+-]?\d{1,2}\.\d{4,}\s*,\s*[+-]?\d{1,3}\.\d{4,}(?!\d)"),
        _REDACTED,
    ),
)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower()
    if normalized in _SENSITIVE_KEY_EXACT:
        return True
    return any(fragment in normalized for fragment in _SENSITIVE_KEY_FRAGMENTS)


def _redact_text(value: str) -> str:
    redacted = value
    for pattern, replacement in _TEXT_REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, dict):
        return _sanitize_mapping(value)
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def _sanitize_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in mapping.items():
        key_str = str(key)
        if _is_sensitive_key(key_str):
            sanitized[key_str] = _REDACTED
        else:
            sanitized[key_str] = _sanitize_value(value)
    return sanitized


class ProfileService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_profile(self, subject: str) -> UserProfileResponse:
        row = await self._fetch_profile(subject)
        if row is not None:
            return self._to_response(row)

        now = datetime.now(UTC)
        row = UserProfileModel(
            user_id=subject,
            display_name=None,
            preferences_json={},
            default_budget_vnd=None,
            locale=None,
            created_at=now,
            updated_at=now,
        )
        self.db.add(row)
        try:
            await self.db.flush()
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            existing = await self._fetch_profile(subject)
            if existing is not None:
                return self._to_response(existing)
            raise
        except Exception:
            await self.db.rollback()
            raise
        return self._to_response(row)

    async def update_profile(
        self, body: UpdateUserProfileRequest, subject: str
    ) -> UserProfileResponse:
        now = datetime.now(UTC)
        row = await self._fetch_profile(subject)
        created = row is None
        if row is None:
            row = UserProfileModel(
                user_id=subject,
                display_name=None,
                preferences_json={},
                default_budget_vnd=None,
                locale=None,
                created_at=now,
                updated_at=now,
            )
            self.db.add(row)

        self._apply_patch(row, body, now)
        try:
            await self.db.flush()
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            if created:
                existing = await self._fetch_profile(subject)
                if existing is not None:
                    self._apply_patch(existing, body, now)
                    try:
                        await self.db.flush()
                        await self.db.commit()
                    except Exception:
                        await self.db.rollback()
                        raise
                    return self._to_response(existing)
            raise
        except Exception:
            await self.db.rollback()
            raise
        return self._to_response(row)

    async def _fetch_profile(self, subject: str) -> UserProfileModel | None:
        result = await self.db.execute(
            select(UserProfileModel).where(UserProfileModel.user_id == subject)
        )
        return result.scalar_one_or_none()

    @staticmethod
    def _apply_patch(row: UserProfileModel, body: UpdateUserProfileRequest, now: datetime) -> None:
        if "display_name" in body.model_fields_set:
            row.display_name = body.display_name
        if "preferences_json" in body.model_fields_set:
            row.preferences_json = (
                _sanitize_mapping(body.preferences_json)
                if body.preferences_json is not None
                else {}
            )
        if "default_budget_vnd" in body.model_fields_set:
            row.default_budget_vnd = body.default_budget_vnd
        if "locale" in body.model_fields_set:
            row.locale = body.locale
        row.updated_at = now

    @staticmethod
    def _to_response(row: UserProfileModel) -> UserProfileResponse:
        return UserProfileResponse(
            display_name=row.display_name,
            preferences_json=dict(row.preferences_json or {}),
            default_budget_vnd=row.default_budget_vnd,
            locale=row.locale,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
