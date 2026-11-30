from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.shared.trip_profile_dto import validate_non_blank

UserRole = Literal["user", "operator", "admin"]
UserStatus = Literal["active", "disabled", "banned"]
EmailStrPattern = Annotated[
    str,
    Field(
        min_length=3,
        max_length=320,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["example@gmail.com"],
    ),
]
PlainPassword = Annotated[str, Field(min_length=8, max_length=256)]
RawRefreshToken = Annotated[str, Field(min_length=16, max_length=512)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: EmailStrPattern
    password: PlainPassword
    display_name: str | None = Field(default=None, max_length=255)
    locale: Literal["vi", "en"] | None = None

    @field_validator("password", "display_name")
    @classmethod
    def validate_text_fields(cls, value: str | None, info) -> str | None:
        if value is not None:
            validate_non_blank(value, info.field_name)
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: EmailStrPattern
    password: PlainPassword

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_non_blank(value, "password")


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    refresh_token: RawRefreshToken

    @field_validator("refresh_token")
    @classmethod
    def validate_refresh_token(cls, value: str) -> str:
        return validate_non_blank(value, "refresh_token")


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: EmailStrPattern


class PasswordResetVerifyRequest(PasswordResetRequest):
    otp: Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class PasswordResetVerifyResponse(BaseModel):
    reset_token: Annotated[str, Field(min_length=32, max_length=128)]


class PasswordResetConfirmRequest(PasswordResetRequest):
    reset_token: Annotated[str, Field(min_length=32, max_length=128)]
    password: PlainPassword

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_non_blank(value, "password")


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    refresh_token: RawRefreshToken

    @field_validator("refresh_token")
    @classmethod
    def validate_refresh_token(cls, value: str) -> str:
        return validate_non_blank(value, "refresh_token")


class AuthTokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    email: EmailStrPattern
    display_name: str | None = None
    role: UserRole = "user"
    status: UserStatus = "active"
    access_token: str = Field(min_length=1)
    refresh_token: RawRefreshToken
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime

    @field_validator("access_token", "refresh_token")
    @classmethod
    def validate_tokens(cls, value: str, info) -> str:
        return validate_non_blank(value, info.field_name)


class AccessTokenResponse(BaseModel):
    """`/api/auth/refresh` result: only a new access token; the client keeps its refresh token."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    access_token: str = Field(min_length=1)
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime

    @field_validator("access_token")
    @classmethod
    def validate_access_token(cls, value: str) -> str:
        return validate_non_blank(value, "access_token")


class SessionResponse(BaseModel):
    user_id: str
