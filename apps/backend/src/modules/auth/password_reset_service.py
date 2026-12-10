import hashlib
import hmac
import html
import logging
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr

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
SENDER_DISPLAY_NAME = "TGALangThang"
logger = logging.getLogger(__name__)


def _invalid() -> HTTPException:
    return HTTPException(status_code=401, detail="Invalid or expired password reset credential")


def _digest(user_id: str, purpose: str, value: str) -> str:
    key = get_jwt_secrets().refresh_secret.encode()
    return hmac.new(
        key, f"password-reset:{purpose}:{user_id}:{value}".encode(), hashlib.sha256
    ).hexdigest()


def sender_header(address: str) -> str:
    """`SMTP_FROM` holds a bare address; show it as `TGALangThang <address>` unless named already."""
    address = address.strip()
    return address if "<" in address else formataddr((SENDER_DISPLAY_NAME, address))


def build_password_reset_message(sender: str, email: str, otp: str) -> EmailMessage:
    safe_otp = html.escape(otp)
    expiry_minutes = int(OTP_LIFETIME.total_seconds() // 60)

    plain_body = (
        "Tour Guide — Khôi phục tài khoản\n"
        "================================\n\n"
        "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản Tour Guide của bạn.\n\n"
        f"Mã xác minh 6 chữ số của bạn: {otp}\n\n"
        f"Mã có hiệu lực trong {expiry_minutes} phút và chỉ sử dụng một lần.\n\n"
        "Lưu ý bảo mật: Không chia sẻ mã này cho bất kỳ ai. "
        "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này — "
        "tài khoản của bạn vẫn an toàn.\n\n"
        "—\n"
        "Tour Guide · Trợ lý du lịch AI (Đà Lạt & Nha Trang)"
    )

    html_body = f"""<!DOCTYPE html>
<html lang="vi">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="color-scheme" content="light" />
    <meta name="supported-color-schemes" content="light" />
    <title>Tour Guide — Mã xác minh khôi phục mật khẩu</title>
    <style>
      @media only screen and (max-width: 600px) {{
        .email-outer {{ padding: 16px 12px !important; }}
        .email-header {{ padding: 22px 20px !important; }}
        .email-body {{ padding: 24px 20px !important; }}
        .otp-code {{ font-size: 28px !important; letter-spacing: 8px !important; padding-left: 8px !important; }}
      }}
    </style>
  </head>
  <body style="margin:0;padding:0;background-color:#F4F2EC;color:#16201B;font-family:'Be Vietnam Pro',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">
      Mã xác minh đặt lại mật khẩu Tour Guide của bạn là {safe_otp} (hiệu lực {expiry_minutes} phút).
    </div>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F4F2EC;">
      <tr>
        <td align="center" class="email-outer" style="padding:32px 16px;">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background-color:#FFFFFF;border:1px solid #E3E0D7;border-radius:24px;overflow:hidden;box-shadow:0 8px 24px rgba(22,32,27,0.06);">
            <tr>
              <td class="email-header" style="background-color:#16201B;background-image:linear-gradient(135deg,#16201B 0%,#21503A 100%);padding:24px 28px;">
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                  <tr>
                    <td align="left" valign="middle">
                      <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                        <tr>
                          <td align="center" valign="middle" width="38" height="38" style="width:38px;height:38px;border-radius:999px;background-color:#C8DC3C;color:#16201B;font-size:14px;font-weight:800;letter-spacing:-0.4px;text-align:center;">
                            TG
                          </td>
                          <td style="padding-left:10px;">
                            <div style="color:#FFFFFF;font-size:17px;font-weight:700;line-height:1.2;">Tour Guide</div>
                            <div style="color:#D8E4DC;font-size:12px;line-height:1.3;">Trợ lý du lịch AI</div>
                          </td>
                        </tr>
                      </table>
                    </td>
                    <td align="right" valign="middle">
                      <span style="display:inline-block;padding:6px 12px;border-radius:999px;background-color:rgba(255,255,255,0.14);border:1px solid rgba(255,255,255,0.24);color:#FFFFFF;font-size:11px;font-weight:600;letter-spacing:0.2px;">
                        Đà Lạt &middot; Nha Trang
                      </span>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            <tr>
              <td class="email-body" style="padding:30px 28px 28px 28px;">
                <div style="margin-bottom:14px;">
                  <span style="display:inline-block;padding:5px 12px;border-radius:999px;background-color:#E2ECE4;color:#21503A;font-size:11px;font-weight:700;letter-spacing:0.8px;text-transform:uppercase;">
                    Khôi phục tài khoản
                  </span>
                </div>
                <h1 style="margin:0 0 10px 0;color:#16201B;font-size:22px;font-weight:700;line-height:1.3;letter-spacing:-0.3px;">
                  Mã xác minh đặt lại mật khẩu
                </h1>
                <p style="margin:0 0 22px 0;color:#2C3631;font-size:15px;line-height:1.65;">
                  Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản Tour Guide của bạn. Vui lòng nhập mã gồm 6 chữ số bên dưới vào ứng dụng để tiếp tục:
                </p>
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F4F2EC;border:1px solid #E3E0D7;border-radius:18px;overflow:hidden;margin-bottom:22px;">
                  <tr>
                    <td style="height:4px;background-color:#C8DC3C;font-size:0;line-height:0;">&nbsp;</td>
                  </tr>
                  <tr>
                    <td align="center" style="padding:20px 16px 18px 16px;">
                      <div style="color:#6B716C;font-size:11px;font-weight:600;letter-spacing:1.2px;text-transform:uppercase;margin-bottom:10px;">
                        Mã xác minh 6 chữ số
                      </div>
                      <div class="otp-code" style="display:inline-block;padding:12px 22px;background-color:#FFFFFF;border:1px solid #E3E0D7;border-radius:14px;color:#16201B;font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;font-size:34px;font-weight:700;letter-spacing:10px;padding-left:32px;line-height:1.2;">
                        {safe_otp}
                      </div>
                      <div style="margin-top:12px;color:#2F6B45;font-size:13px;font-weight:600;">
                        Có hiệu lực trong {expiry_minutes} phút &middot; Chỉ sử dụng một lần
                      </div>
                    </td>
                  </tr>
                </table>
                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#F7E6DD;border-left:4px solid #C45A32;border-radius:12px;">
                  <tr>
                    <td style="padding:14px 16px;color:#97411F;font-size:13px;line-height:1.6;">
                      <strong style="color:#97411F;">Lưu ý bảo mật:</strong> Tuyệt đối không chia sẻ mã này cho bất kỳ ai. Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này — mật khẩu hiện tại của bạn vẫn được giữ nguyên.
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
            <tr>
              <td style="padding:18px 28px 22px 28px;background-color:#FAF9F5;border-top:1px solid #E3E0D7;text-align:center;">
                <div style="color:#2C3631;font-size:12px;font-weight:600;margin-bottom:4px;">
                  Tour Guide &middot; Đà Lạt &amp; Nha Trang
                </div>
                <div style="color:#6B716C;font-size:12px;line-height:1.5;">
                  Email này được gửi tự động từ hệ thống. Vui lòng không trả lời trực tiếp.
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""

    message = EmailMessage()
    message["Subject"] = "Tour Guide — Mã xác minh khôi phục mật khẩu"
    message["From"] = sender
    message["To"] = email
    message.set_content(plain_body)
    message.add_alternative(html_body, subtype="html")
    return message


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
        address = settings.smtp_from or ("no-reply@tourguide.test" if development else None)
        self.sender = sender_header(address) if address else None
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
            assert self.sender is not None
            message = build_password_reset_message(self.sender, email, otp)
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
