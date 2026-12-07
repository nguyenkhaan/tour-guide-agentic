import hashlib
import hmac
import logging
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.setting import Settings
from src.models.password_reset_challenges import PasswordResetChallengeModel
from src.models.users import UserModel
from src.modules.auth.auth_dto import (
    PasswordResetConfirmRequest,
    PasswordResetVerifyRequest,
    PasswordResetVerifyResponse,
)
from src.modules.auth.auth_service import _hash_password, get_jwt_secrets

OTP_LIFETIME = timedelta(minutes=10)
RESEND_DELAY = timedelta(seconds=60)
REQUEST_WINDOW = timedelta(hours=1)
MAX_REQUESTS = 5
MAX_ATTEMPTS = 5
logger = logging.getLogger(__name__)


def _invalid() -> HTTPException:
    return HTTPException(status_code=401, detail="Invalid or expired password reset credential")


def _digest(user_id: str, purpose: str, value: str) -> str:
    key = get_jwt_secrets().refresh_secret.encode()
    return hmac.new(
        key, f"password-reset:{purpose}:{user_id}:{value}".encode(), hashlib.sha256
    ).hexdigest()


class PasswordResetMailer:
    def __init__(self, settings: Settings) -> None:
        development = settings.app_env.lower() in {"development", "local", "test"}
        self.host = settings.smtp_host or ("127.0.0.1" if development else "")
        self.security = settings.smtp_security or ("none" if development else "starttls")
        self.port = settings.smtp_port or (
            1025
            if development and self.security == "none"
            else 465
            if self.security == "ssl"
            else 587
        )
        self.sender = settings.smtp_from or ("no-reply@tourguide.test" if development else None)
        self.username = settings.smtp_username
        self.password = settings.smtp_password
        if (
            not self.host
            or not self.sender
            or self.security not in {"none", "starttls", "ssl"}
            or (not development and self.security == "none")
            or bool(self.username) != bool(self.password)
            or (self.username and self.security == "none")
        ):
            raise HTTPException(status_code=503, detail="Password reset email is not configured")

    def send(self, email: str, otp: str) -> None:
        try:
            message = EmailMessage()
            message["Subject"] = "TourGuide Agent - Password reset code"
            message["From"] = self.sender
            message["To"] = email
            message.set_content(
                f"Your TourGuide Agent password reset code is {otp}.\n"
                "It expires in 10 minutes. If you did not request it, ignore this email."
            )
            context = ssl.create_default_context()
            connection = (
                smtplib.SMTP_SSL(self.host, self.port, timeout=8, context=context)
                if self.security == "ssl"
                else smtplib.SMTP(self.host, self.port, timeout=8)
            )
            with connection as smtp:
                if self.security == "starttls":
                    smtp.starttls(context=context)
                if self.username and self.password:
                    smtp.login(self.username, self.password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException, ValueError):
            # SMTP exceptions may contain addresses or credentials.
            logger.warning("Password reset email delivery failed")


class PasswordResetService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _lock_user(self, email: str) -> UserModel | None:
        user = (
            await self.db.execute(
                select(UserModel).where(UserModel.email == email.strip().lower()).with_for_update()
            )
        ).scalar_one_or_none()
        return user if user is not None and user.status == "active" else None

    async def request(self, email: str) -> tuple[str, str] | None:
        user = await self._lock_user(email)
        if user is None:
            return None
        now = datetime.now(UTC)
        challenge = await self.db.get(PasswordResetChallengeModel, user.user_id)
        if challenge is None:
            challenge = PasswordResetChallengeModel(
                user_id=user.user_id, window_started_at=now, request_count=0
            )
            self.db.add(challenge)
        else:
            if now - challenge.requested_at < RESEND_DELAY:
                return None
            if now - challenge.window_started_at >= REQUEST_WINDOW:
                challenge.window_started_at = now
                challenge.request_count = 0
            if challenge.request_count >= MAX_REQUESTS:
                return None
        otp = f"{secrets.randbelow(1_000_000):06d}"
        challenge.digest = _digest(user.user_id, "otp", otp)
        challenge.requested_at = now
        challenge.expires_at = now + OTP_LIFETIME
        challenge.request_count += 1
        challenge.attempts = 0
        challenge.verified = False
        await self.db.commit()
        return user.email, otp

    async def verify(self, body: PasswordResetVerifyRequest) -> PasswordResetVerifyResponse:
        user = await self._lock_user(body.email)
        if user is None:
            raise _invalid()
        challenge = await self.db.get(PasswordResetChallengeModel, user.user_id)
        now = datetime.now(UTC)
        if (
            challenge is None
            or challenge.verified
            or challenge.digest is None
            or challenge.expires_at <= now
            or challenge.attempts >= MAX_ATTEMPTS
        ):
            raise _invalid()
        if not hmac.compare_digest(challenge.digest, _digest(user.user_id, "otp", body.otp)):
            challenge.attempts += 1
            if challenge.attempts >= MAX_ATTEMPTS:
                challenge.digest = None
            await self.db.commit()
            raise _invalid()
        token = secrets.token_urlsafe(32)
        challenge.digest = _digest(user.user_id, "token", token)
        challenge.verified = True
        challenge.expires_at = now + OTP_LIFETIME
        await self.db.commit()
        return PasswordResetVerifyResponse(reset_token=token)

    async def confirm(self, body: PasswordResetConfirmRequest) -> None:
        user = await self._lock_user(body.email)
        if user is None:
            raise _invalid()
        challenge = await self.db.get(PasswordResetChallengeModel, user.user_id)
        now = datetime.now(UTC)
        if (
            challenge is None
            or not challenge.verified
            or challenge.digest is None
            or challenge.expires_at <= now
            or not hmac.compare_digest(
                challenge.digest, _digest(user.user_id, "token", body.reset_token)
            )
        ):
            raise _invalid()
        user.password_hash = _hash_password(body.password)
        user.password_reset_at = now
        user.updated_at = now
        challenge.digest = None
        await self.db.commit()
