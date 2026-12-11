"""S3-compatible (MinIO) object storage service abstraction and in-memory test double."""

import re
from typing import Any, Protocol
from urllib.parse import quote, urlparse

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, status

from src.core.setting import Settings, get_settings

_REDACTED = "[REDACTED]"


class StorageServiceError(RuntimeError):
    """Raised when object storage is misconfigured, unreachable, or rejects an operation."""


class StorageService(Protocol):
    def ensure_bucket_exists(self) -> None: ...

    def upload_file(self, object_key: str, data: bytes, content_type: str) -> None: ...

    def get_presigned_url(self, object_key: str, expires_in: int = 3600) -> str: ...

    def delete_file(self, object_key: str) -> None: ...


def _normalize_object_key(object_key: str) -> str:
    cleaned = object_key.strip().lstrip("/")
    if not cleaned:
        raise ValueError("object_key must not be empty")
    return cleaned


def _redact_storage_message(msg: str, secrets: tuple[str | None, ...] = ()) -> str:
    # Redact URL userinfo (e.g. http://user:secret@host)
    cleaned = re.sub(r"://([^/@]+)@", f"://{_REDACTED}@", msg)
    # Redact credentials and signatures in query parameters
    cleaned = re.sub(
        r"(?i)(api[_-]?key|token|secret|secret_key|access_key|password|pwd|"
        r"aws_access_key_id|aws_secret_access_key|awsaccesskeyid|signature|"
        r"x-amz-credential|x-amz-signature|x-amz-security-token)=([^& \t\r\n]+)",
        rf"\1={_REDACTED}",
        cleaned,
    )
    # Redact auth headers and SigV4 credential scopes
    cleaned = re.sub(
        r"(?i)(api-key|authorization|x-amz-security-token):\s*['\"]?"
        r"(?:(?:Bearer|AWS4-HMAC-SHA256)\s+)?([^'\",\s]+)['\"]?",
        rf"\1: {_REDACTED}",
        cleaned,
    )
    cleaned = re.sub(r"(?i)Credential=[^/,\s]+", f"Credential={_REDACTED}", cleaned)
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, _REDACTED)
    return cleaned


class S3StorageService:
    """Boto3-backed S3/MinIO object storage client using SigV4 path-style addressing."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: Any | None = None,
        presign_client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.endpoint_url = (self.settings.storage_endpoint_url or "").strip()
        self.access_key = (self.settings.storage_access_key or "").strip()
        self.secret_key = (self.settings.storage_secret_key or "").strip()
        self.bucket_name = (self.settings.storage_bucket_name or "").strip()
        self.region = (self.settings.storage_region or "us-east-1").strip() or "us-east-1"
        self.public_url_prefix = (self.settings.storage_public_url_prefix or "").strip()
        self._client: Any | None = client
        self._presign_client: Any | None = presign_client

    def _redact(self, msg: str) -> str:
        return _redact_storage_message(msg, secrets=(self.secret_key, self.access_key))

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        missing: list[str] = []
        if not self.endpoint_url:
            missing.append("STORAGE_ENDPOINT_URL")
        if not self.access_key:
            missing.append("STORAGE_ACCESS_KEY")
        if not self.secret_key:
            missing.append("STORAGE_SECRET_KEY")
        if not self.bucket_name:
            missing.append("STORAGE_BUCKET_NAME")
        if missing:
            raise StorageServiceError(
                f"Storage configuration is incomplete: missing {', '.join(missing)}"
            )
        self._client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=5,
                read_timeout=15,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )
        return self._client

    def ensure_bucket_exists(self) -> None:
        client = self._get_client()
        try:
            client.head_bucket(Bucket=self.bucket_name)
            return
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if error_code not in {"404", "NoSuchBucket", "NotFound"} and status_code != 404:
                raise StorageServiceError(
                    f"Failed to verify storage bucket: {self._redact(str(exc))}"
                ) from exc
        except BotoCoreError as exc:
            raise StorageServiceError(
                f"Storage connection failed: {self._redact(str(exc))}"
            ) from exc

        try:
            if self.region == "us-east-1":
                client.create_bucket(Bucket=self.bucket_name)
            else:
                client.create_bucket(
                    Bucket=self.bucket_name,
                    CreateBucketConfiguration={"LocationConstraint": self.region},
                )
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            if error_code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
                return
            raise StorageServiceError(
                f"Failed to create storage bucket: {self._redact(str(exc))}"
            ) from exc
        except BotoCoreError as exc:
            raise StorageServiceError(
                f"Storage connection failed: {self._redact(str(exc))}"
            ) from exc

    def upload_file(self, object_key: str, data: bytes, content_type: str) -> None:
        normalized_key = _normalize_object_key(object_key)
        client = self._get_client()
        try:
            client.put_object(
                Bucket=self.bucket_name,
                Key=normalized_key,
                Body=data,
                ContentType=content_type or "application/octet-stream",
            )
        except (ClientError, BotoCoreError) as exc:
            raise StorageServiceError(
                f"Failed to upload media object: {self._redact(str(exc))}"
            ) from exc

    def _get_presign_client(self) -> Any:
        if self._presign_client is not None:
            return self._presign_client
        if not self.public_url_prefix:
            return self._get_client()
        parsed = urlparse(self.public_url_prefix)
        if not (parsed.scheme and parsed.netloc):
            return self._get_client()
        public_endpoint = f"{parsed.scheme}://{parsed.netloc}"
        if public_endpoint == self.endpoint_url:
            return self._get_client()
        self._presign_client = boto3.client(
            "s3",
            endpoint_url=public_endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=5,
                read_timeout=15,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )
        return self._presign_client

    def get_presigned_url(self, object_key: str, expires_in: int = 3600) -> str:
        if expires_in <= 0:
            raise ValueError("expires_in must be positive")
        normalized_key = _normalize_object_key(object_key)
        client = self._get_presign_client()
        try:
            return str(
                client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self.bucket_name, "Key": normalized_key},
                    ExpiresIn=expires_in,
                )
            )
        except (ClientError, BotoCoreError) as exc:
            raise StorageServiceError(
                f"Failed to generate presigned media URL: {self._redact(str(exc))}"
            ) from exc

    def delete_file(self, object_key: str) -> None:
        normalized_key = _normalize_object_key(object_key)
        client = self._get_client()
        try:
            client.delete_object(Bucket=self.bucket_name, Key=normalized_key)
        except (ClientError, BotoCoreError) as exc:
            raise StorageServiceError(
                f"Failed to delete media object: {self._redact(str(exc))}"
            ) from exc

    def check_connection(self) -> tuple[bool, str]:
        try:
            client = self._get_client()
        except StorageServiceError as exc:
            return False, f"Storage configuration error: {self._redact(str(exc))}"

        try:
            client.head_bucket(Bucket=self.bucket_name)
            return True, f"Connected successfully. Bucket '{self.bucket_name}' is ready."
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if error_code in {"404", "NoSuchBucket", "NotFound"} or status_code == 404:
                return (
                    True,
                    f"Connected successfully. Bucket '{self.bucket_name}' does not exist yet.",
                )
            return False, f"Storage connection failed: {self._redact(str(exc))}"
        except Exception as exc:
            return False, f"Storage connection failed: {self._redact(str(exc))}"


class InMemoryStorageService:
    """In-memory storage implementation for offline unit tests."""

    def __init__(
        self,
        *,
        bucket_name: str = "tour-guide-media",
        public_url_prefix: str = "http://localhost:9000/tour-guide-media",
    ) -> None:
        self.bucket_name = bucket_name
        self.public_url_prefix = public_url_prefix.rstrip("/")
        self.bucket_exists = False
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.deleted_keys: list[str] = []
        self.fail_on_ensure_bucket: Exception | None = None
        self.fail_on_upload: Exception | None = None
        self.fail_on_presign: Exception | None = None
        self.fail_on_delete: Exception | None = None

    def ensure_bucket_exists(self) -> None:
        if self.fail_on_ensure_bucket is not None:
            exc = self.fail_on_ensure_bucket
            self.fail_on_ensure_bucket = None
            raise exc
        self.bucket_exists = True

    def upload_file(self, object_key: str, data: bytes, content_type: str) -> None:
        normalized_key = _normalize_object_key(object_key)
        if self.fail_on_upload is not None:
            exc = self.fail_on_upload
            self.fail_on_upload = None
            raise exc
        self.bucket_exists = True
        self.objects[normalized_key] = (bytes(data), content_type or "application/octet-stream")

    def get_presigned_url(self, object_key: str, expires_in: int = 3600) -> str:
        if expires_in <= 0:
            raise ValueError("expires_in must be positive")
        normalized_key = _normalize_object_key(object_key)
        if self.fail_on_presign is not None:
            exc = self.fail_on_presign
            self.fail_on_presign = None
            raise exc
        encoded_key = quote(normalized_key, safe="/")
        return f"{self.public_url_prefix}/{encoded_key}?expires_in={expires_in}"

    def delete_file(self, object_key: str) -> None:
        normalized_key = _normalize_object_key(object_key)
        if self.fail_on_delete is not None:
            exc = self.fail_on_delete
            self.fail_on_delete = None
            raise exc
        self.objects.pop(normalized_key, None)
        self.deleted_keys.append(normalized_key)

    def check_connection(self) -> tuple[bool, str]:
        return True, f"In-memory storage ready for bucket '{self.bucket_name}'."


def create_storage_service(settings: Settings | None = None) -> StorageService:
    cfg = settings or get_settings()
    provider = (cfg.storage_provider or "minio").strip().lower()
    if provider in {"minio", "s3"}:
        return S3StorageService(settings=cfg)
    if provider in {"memory", "in_memory", "in-memory"}:
        return InMemoryStorageService(
            bucket_name=cfg.storage_bucket_name,
            public_url_prefix=cfg.storage_public_url_prefix,
        )
    raise StorageServiceError(f"Unsupported storage provider: {cfg.storage_provider}")


def get_storage_service() -> StorageService:
    try:
        return create_storage_service(get_settings())
    except StorageServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
