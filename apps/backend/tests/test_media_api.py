import io
import json
import os
import tomllib
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import yaml
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, Grouping, Null
from starlette.datastructures import Headers

from src.app import app
from src.core.setting import Settings, get_settings
from src.core.storage import (
    InMemoryStorageService,
    S3StorageService,
    StorageServiceError,
    create_storage_service,
    get_storage_service,
)
from src.db import get_db
from src.models.media_files import MediaFileModel
from src.modules.media.media_dto import MediaFileResponse
from src.modules.media.media_service import (
    ALLOWED_MEDIA_MIME_TYPES,
    MAX_MEDIA_FILE_BYTES,
    MediaService,
)
from tests.auth_helpers import make_access_token, use_synthetic_auth

SYNTHETIC_STORAGE_ID = "synthetic-access-id"
SYNTHETIC_STORAGE_CREDENTIAL = "synthetic-storage-credential"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parents[1]
MOBILE_ROOT = BACKEND_ROOT.parent / "mobile"


def _clone_media_row(row: MediaFileModel) -> MediaFileModel:
    return MediaFileModel(
        media_file_id=row.media_file_id,
        user_id=row.user_id,
        message_id=row.message_id,
        object_key=row.object_key,
        original_filename=row.original_filename,
        mime_type=row.mime_type,
        byte_size=row.byte_size,
        purpose=row.purpose,
        created_at=row.created_at,
        deleted_at=row.deleted_at,
    )


def _eval_clause(clause: Any, row: Any) -> bool:
    if clause is None:
        return True
    if isinstance(clause, Grouping):
        return _eval_clause(clause.element, row)
    if isinstance(clause, BooleanClauseList):
        if clause.operator is operators.and_:
            return all(_eval_clause(c, row) for c in clause.clauses)
        raise NotImplementedError(f"Unsupported BooleanClauseList operator: {clause.operator}")
    if isinstance(clause, BinaryExpression):
        col_name = clause.left.key
        actual = getattr(row, col_name)
        if clause.operator is operators.is_ and isinstance(clause.right, Null):
            return actual is None
        expected = clause.right.value
        if clause.operator is operators.eq:
            return bool(actual == expected)
        raise NotImplementedError(f"Unsupported BinaryExpression operator: {clause.operator}")
    raise NotImplementedError(f"Unsupported clause node: {type(clause)}")


class _ScalarResult:
    def __init__(self, row: MediaFileModel | None) -> None:
        self._row = row

    def scalar_one_or_none(self) -> MediaFileModel | None:
        return self._row


class _InMemoryMediaAsyncSession:
    """In-memory AsyncSession double for MediaFileModel with commit/rollback staging."""

    def __init__(self) -> None:
        self.committed: dict[UUID, MediaFileModel] = {}
        self.working: dict[UUID, MediaFileModel] | None = None
        self.rollback_calls = 0
        self.commit_calls = 0
        self.flush_calls = 0
        self.fail_on_flush: Exception | None = None
        self.fail_on_commit: Exception | None = None

    def _ensure_working(self) -> dict[UUID, MediaFileModel]:
        if self.working is None:
            self.working = {mid: _clone_media_row(row) for mid, row in self.committed.items()}
        return self.working

    async def execute(self, statement: Any) -> _ScalarResult:
        store = self._ensure_working()
        where = getattr(statement, "whereclause", None)
        matched = [row for row in store.values() if _eval_clause(where, row)]
        return _ScalarResult(matched[0] if matched else None)

    def add(self, row: MediaFileModel) -> None:
        store = self._ensure_working()
        store[row.media_file_id] = row

    async def flush(self) -> None:
        self.flush_calls += 1
        if self.fail_on_flush is not None:
            exc = self.fail_on_flush
            self.fail_on_flush = None
            raise exc

    async def commit(self) -> None:
        self.commit_calls += 1
        if self.fail_on_commit is not None:
            exc = self.fail_on_commit
            self.fail_on_commit = None
            raise exc
        if self.working is not None:
            self.committed = {mid: _clone_media_row(row) for mid, row in self.working.items()}
            self.working = None

    async def rollback(self) -> None:
        self.rollback_calls += 1
        self.working = None

    async def close(self) -> None:
        self.working = None


class MediaDtoAndOpenApiTests(unittest.TestCase):
    def test_media_dto_enforces_strict_contract(self) -> None:
        now = datetime.now(UTC)
        mid = uuid4()

        resp = MediaFileResponse(
            media_file_id=mid,
            original_filename="photo.jpg",
            mime_type="image/jpeg",
            byte_size=2048,
            purpose="chat_attachment",
            created_at=now,
            url="http://localhost:9000/tour-guide-media/user_a/id/photo.jpg?expires_in=3600",
        )
        dumped = resp.model_dump()
        self.assertNotIn("user_id", dumped)
        self.assertIsNotNone(dumped["url"])

        resp_without_url = MediaFileResponse(
            media_file_id=mid,
            mime_type="image/png",
            byte_size=1024,
            purpose="chat_attachment",
            created_at=now,
        )
        self.assertIsNone(resp_without_url.url)

        with self.assertRaises(ValidationError):
            MediaFileResponse.model_validate({**dumped, "byte_size": -1})

        with self.assertRaises(ValidationError):
            MediaFileResponse.model_validate({**dumped, "user_id": "user_a"})

        with self.assertRaises(ValidationError):
            MediaFileResponse.model_validate({**dumped, "url": "https://example.com/" + "a" * 1000})

    def test_media_routes_and_dtos_locked_in_openapi_and_mobile_schema(self) -> None:
        live_schema = app.openapi()
        paths = live_schema["paths"]

        post_op = paths["/api/media"]["post"]
        self.assertTrue(post_op["security"])
        self.assertIn("multipart/form-data", post_op["requestBody"]["content"])
        self.assertEqual(
            post_op["responses"]["201"]["content"]["application/json"]["schema"]["$ref"].rsplit(
                "/", 1
            )[-1],
            "MediaFileResponse",
        )
        for err_code in ("401", "404", "422", "503"):
            self.assertIn(err_code, post_op["responses"])

        get_op = paths["/api/media/{media_file_id}"]["get"]
        self.assertTrue(get_op["security"])
        self.assertEqual(
            get_op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].rsplit(
                "/", 1
            )[-1],
            "MediaFileResponse",
        )
        for err_code in ("401", "404", "422", "503"):
            self.assertIn(err_code, get_op["responses"])

        media_schema = live_schema["components"]["schemas"]["MediaFileResponse"]
        self.assertIn("url", media_schema["properties"])
        self.assertNotIn("user_id", media_schema["properties"])

        mobile_openapi = json.loads((MOBILE_ROOT / "openapi.json").read_text(encoding="utf-8"))
        self.assertIn("/api/media", mobile_openapi["paths"])
        self.assertIn(
            "multipart/form-data",
            mobile_openapi["paths"]["/api/media"]["post"]["requestBody"]["content"],
        )
        self.assertIn("/api/media/{media_file_id}", mobile_openapi["paths"])
        self.assertIn("MediaFileResponse", mobile_openapi["components"]["schemas"])
        self.assertIn(
            "url",
            mobile_openapi["components"]["schemas"]["MediaFileResponse"]["properties"],
        )

        generated_ts = (MOBILE_ROOT / "src/api/generated/schema.ts").read_text(encoding="utf-8")
        self.assertIn('"/api/media"', generated_ts)
        self.assertIn('"/api/media/{media_file_id}"', generated_ts)
        self.assertIn("MediaFileResponse", generated_ts)
        self.assertIn("multipart/form-data", generated_ts)


class StorageServiceUnitTests(unittest.TestCase):
    def _storage_settings(self, *, provider: str = "minio", region: str = "us-east-1") -> Settings:
        return Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            storage_provider=provider,
            storage_endpoint_url="http://localhost:9000",
            storage_access_key=SYNTHETIC_STORAGE_ID,
            storage_secret_key=SYNTHETIC_STORAGE_CREDENTIAL,
            storage_bucket_name="tour-guide-media",
            storage_region=region,
            storage_public_url_prefix="http://localhost:9000/tour-guide-media",
        )

    def test_in_memory_storage_round_trip(self) -> None:
        storage = create_storage_service(self._storage_settings(provider="memory"))
        assert isinstance(storage, InMemoryStorageService)

        storage.ensure_bucket_exists()
        storage.upload_file("user_a/id/dalat.jpg", b"jpeg-bytes", "image/jpeg")
        url = storage.get_presigned_url("user_a/id/dalat.jpg", expires_in=600)
        self.assertTrue(
            url.startswith("http://localhost:9000/tour-guide-media/user_a/id/dalat.jpg")
        )
        self.assertIn("expires_in=600", url)
        ok, msg = storage.check_connection()
        self.assertTrue(ok)
        self.assertIn("tour-guide-media", msg)

        storage.delete_file("user_a/id/dalat.jpg")
        self.assertEqual(storage.objects, {})
        self.assertEqual(storage.deleted_keys, ["user_a/id/dalat.jpg"])

    def test_s3_storage_bucket_creation_and_redacted_health_check(self) -> None:
        mock_client = MagicMock()
        mock_client.head_bucket.side_effect = ClientError(
            {
                "Error": {"Code": "404", "Message": "Not Found"},
                "ResponseMetadata": {"HTTPStatusCode": 404},
            },
            "HeadBucket",
        )
        storage = S3StorageService(settings=self._storage_settings(), client=mock_client)
        storage.ensure_bucket_exists()
        mock_client.create_bucket.assert_called_once_with(Bucket="tour-guide-media")

        mock_client_eu = MagicMock()
        mock_client_eu.head_bucket.side_effect = ClientError(
            {"Error": {"Code": "NoSuchBucket", "Message": "Missing"}},
            "HeadBucket",
        )
        storage_eu = S3StorageService(
            settings=self._storage_settings(region="ap-southeast-1"),
            client=mock_client_eu,
        )
        storage_eu.ensure_bucket_exists()
        mock_client_eu.create_bucket.assert_called_once_with(
            Bucket="tour-guide-media",
            CreateBucketConfiguration={"LocationConstraint": "ap-southeast-1"},
        )

        failing_client = MagicMock()
        failing_client.head_bucket.side_effect = RuntimeError(
            f"Failed connecting to http://{SYNTHETIC_STORAGE_ID}:{SYNTHETIC_STORAGE_CREDENTIAL}@localhost:9000 "
            "with X-Amz-Signature=abc123def456"
        )
        failing_storage = S3StorageService(settings=self._storage_settings(), client=failing_client)
        ok, msg = failing_storage.check_connection()
        self.assertFalse(ok)
        self.assertNotIn(SYNTHETIC_STORAGE_ID, msg)
        self.assertNotIn(SYNTHETIC_STORAGE_CREDENTIAL, msg)
        self.assertNotIn("abc123def456", msg)
        self.assertIn("[REDACTED]", msg)


class MediaApiHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.fake_db = _InMemoryMediaAsyncSession()
        self.fake_storage = InMemoryStorageService()

        from src.core.storage import get_storage_service

        async def _override_get_db() -> AsyncIterator[Any]:
            try:
                yield self.fake_db
            except Exception:
                await self.fake_db.rollback()
                raise
            finally:
                await self.fake_db.close()

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_storage_service] = lambda: self.fake_storage
        self.client = TestClient(app)

    def tearDown(self) -> None:
        from src.core.storage import get_storage_service

        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_storage_service, None)

    def _headers(self, subject: str) -> dict[str, str]:
        token = make_access_token(subject)
        return {"Authorization": f"Bearer {token}"}

    def test_media_endpoints_require_authentication(self) -> None:
        post_resp = self.client.post(
            "/api/media",
            files={"file": ("dalat.jpg", b"jpeg-data", "image/jpeg")},
        )
        self.assertEqual(post_resp.status_code, 401)
        self.assertEqual(set(post_resp.json()), {"path", "timestamp", "detail"})

        mid = uuid4()
        get_resp = self.client.get(f"/api/media/{mid}")
        self.assertEqual(get_resp.status_code, 401)
        self.assertEqual(set(get_resp.json()), {"path", "timestamp", "detail"})

        bad_jwt = self.client.post(
            "/api/media",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            files={"file": ("dalat.jpg", b"jpeg-data", "image/jpeg")},
        )
        self.assertEqual(bad_jwt.status_code, 401)
        self.assertEqual(set(bad_jwt.json()), {"path", "timestamp", "detail"})

    def test_upload_validates_empty_invalid_mime_oversized_and_purpose(self) -> None:
        headers = self._headers("user_a")

        empty_resp = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("empty.jpg", b"", "image/jpeg")},
            data={"purpose": "chat_attachment"},
        )
        self.assertEqual(empty_resp.status_code, 422)
        self.assertEqual(set(empty_resp.json()), {"path", "timestamp", "detail"})

        for bad_mime in ("application/x-msdownload", "text/html", "not-a-mime"):
            with self.subTest(bad_mime=bad_mime):
                mime_resp = self.client.post(
                    "/api/media",
                    headers=headers,
                    files={"file": ("payload.bin", b"hello", bad_mime)},
                    data={"purpose": "chat_attachment"},
                )
                self.assertEqual(mime_resp.status_code, 422)
                self.assertEqual(set(mime_resp.json()), {"path", "timestamp", "detail"})

        oversized_resp = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("huge.jpg", b"a" * (MAX_MEDIA_FILE_BYTES + 1), "image/jpeg")},
            data={"purpose": "chat_attachment"},
        )
        self.assertEqual(oversized_resp.status_code, 422)
        self.assertEqual(set(oversized_resp.json()), {"path", "timestamp", "detail"})

        blank_purpose = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("dalat.jpg", b"jpeg-data", "image/jpeg")},
            data={"purpose": "   "},
        )
        self.assertEqual(blank_purpose.status_code, 422)

        missing_file = self.client.post(
            "/api/media",
            headers=headers,
            data={"purpose": "chat_attachment"},
        )
        self.assertEqual(missing_file.status_code, 422)

        bad_uuid = self.client.get("/api/media/not-a-uuid", headers=headers)
        self.assertEqual(bad_uuid.status_code, 422)

        self.assertEqual(self.fake_db.committed, {})
        self.assertEqual(self.fake_storage.objects, {})

    def test_upload_retrieve_and_anti_leak_owner_isolation(self) -> None:
        headers_a = self._headers("user_a")
        headers_b = self._headers("user_b")

        upload_resp = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("../../dalat.jpg", b"fake-jpeg-payload", "image/jpeg")},
            data={"purpose": "chat_attachment"},
        )
        self.assertEqual(upload_resp.status_code, 201, upload_resp.text)
        data = upload_resp.json()
        self.assertNotIn("user_id", data)
        self.assertEqual(data["original_filename"], "dalat.jpg")
        self.assertEqual(data["mime_type"], "image/jpeg")
        self.assertEqual(data["byte_size"], len(b"fake-jpeg-payload"))
        self.assertEqual(data["purpose"], "chat_attachment")
        self.assertIsNotNone(data["url"])

        media_id = UUID(data["media_file_id"])
        expected_key = f"user_a/{media_id}/dalat.jpg"
        self.assertEqual(data["url"], self.fake_storage.get_presigned_url(expected_key))
        self.assertIn(expected_key, self.fake_storage.objects)
        self.assertEqual(
            self.fake_storage.objects[expected_key], (b"fake-jpeg-payload", "image/jpeg")
        )
        self.assertEqual(self.fake_db.committed[media_id].user_id, "user_a")

        # Owner gets HTTP 200 with metadata and fresh presigned URL
        owner_get = self.client.get(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(owner_get.status_code, 200, owner_get.text)
        owner_data = owner_get.json()
        self.assertEqual(owner_data["media_file_id"], str(media_id))
        self.assertEqual(owner_data["url"], data["url"])

        # Cross-user access MUST return 404 (not 403)
        other_get = self.client.get(f"/api/media/{media_id}", headers=headers_b)
        self.assertEqual(other_get.status_code, 404)
        other_body = other_get.json()
        self.assertEqual(set(other_body), {"path", "timestamp", "detail"})
        self.assertEqual(other_body["path"], f"/api/media/{media_id}")

        # Missing UUID returns 404
        missing_get = self.client.get(f"/api/media/{uuid4()}", headers=headers_a)
        self.assertEqual(missing_get.status_code, 404)

        # Soft-deleted media returns 404 even for owner
        self.fake_db.committed[media_id].deleted_at = datetime.now(UTC)
        deleted_get = self.client.get(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(deleted_get.status_code, 404)

    def test_delete_media_endpoint_and_cleanup(self) -> None:
        headers_a = self._headers("user_a")
        headers_b = self._headers("user_b")

        upload_resp = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("to_delete.png", b"png-bytes", "image/png")},
            data={"purpose": "chat_attachment"},
        )
        self.assertEqual(upload_resp.status_code, 201)
        media_id = upload_resp.json()["media_file_id"]
        expected_key = f"user_a/{media_id}/to_delete.png"
        self.assertIn(expected_key, self.fake_storage.objects)

        # Cross-user delete returns 404
        bad_delete = self.client.delete(f"/api/media/{media_id}", headers=headers_b)
        self.assertEqual(bad_delete.status_code, 404)
        self.assertIn(expected_key, self.fake_storage.objects)

        # Owner delete returns 204 and removes object from storage
        ok_delete = self.client.delete(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(ok_delete.status_code, 204)
        self.assertNotIn(expected_key, self.fake_storage.objects)
        self.assertIn(expected_key, self.fake_storage.deleted_keys)

        # Subsequent GET returns 404
        get_after = self.client.get(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(get_after.status_code, 404)

    def test_storage_unavailable_returns_503_and_rolls_back_db(self) -> None:
        self.fake_storage.fail_on_upload = StorageServiceError("MinIO unreachable")
        resp = self.client.post(
            "/api/media",
            headers=self._headers("user_a"),
            files={"file": ("dalat.jpg", b"jpeg-bytes", "image/jpeg")},
        )
        self.assertEqual(resp.status_code, 503)
        body = resp.json()
        self.assertEqual(set(body), {"path", "timestamp", "detail"})
        self.assertEqual(self.fake_db.committed, {})
        self.assertIsNone(self.fake_db.working)
        self.assertGreaterEqual(self.fake_db.rollback_calls, 1)


class MediaServiceRollbackTests(unittest.IsolatedAsyncioTestCase):
    def _make_upload(self, filename: str = "trip.pdf", data: bytes = b"%PDF-1.4") -> UploadFile:
        return UploadFile(
            filename=filename,
            file=io.BytesIO(data),
            headers=Headers({"content-type": "application/pdf"}),
        )

    async def test_storage_failure_rolls_back_without_orphan_db_row(self) -> None:
        db = _InMemoryMediaAsyncSession()
        storage = InMemoryStorageService()
        storage.fail_on_upload = StorageServiceError("S3 down")
        service = MediaService(db=cast(AsyncSession, db), storage=storage)

        with self.assertRaises(Exception):
            await service.upload_media(self._make_upload(), "user_a")

        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed, {})
        self.assertEqual(storage.objects, {})

    async def test_db_flush_failure_rolls_back_without_uploading(self) -> None:
        db = _InMemoryMediaAsyncSession()
        db.fail_on_flush = SQLAlchemyError("constraint failure")
        storage = InMemoryStorageService()
        service = MediaService(db=cast(AsyncSession, db), storage=storage)

        with self.assertRaises(SQLAlchemyError):
            await service.upload_media(self._make_upload(), "user_a")

        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed, {})
        self.assertEqual(storage.objects, {})
        self.assertFalse(storage.bucket_exists)

    async def test_db_commit_failure_rolls_back_and_cleans_up_storage_object(self) -> None:
        db = _InMemoryMediaAsyncSession()
        db.fail_on_commit = SQLAlchemyError("commit lost")
        storage = InMemoryStorageService()
        service = MediaService(db=cast(AsyncSession, db), storage=storage)

        with self.assertRaises(SQLAlchemyError):
            await service.upload_media(self._make_upload(), "user_a")

        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed, {})
        self.assertEqual(storage.objects, {})
        self.assertEqual(len(storage.deleted_keys), 1)
        self.assertTrue(storage.deleted_keys[0].startswith("user_a/"))

    async def test_presign_failure_after_upload_rolls_back_and_deletes_object(self) -> None:
        db = _InMemoryMediaAsyncSession()
        storage = InMemoryStorageService()
        storage.fail_on_presign = StorageServiceError("presign failed")
        service = MediaService(db=cast(AsyncSession, db), storage=storage)

        with self.assertRaises(HTTPException) as ctx:
            await service.upload_media(self._make_upload(), "user_a")

        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed, {})
        self.assertEqual(storage.objects, {})
        self.assertEqual(len(storage.deleted_keys), 1)

    async def test_cleanup_delete_failure_on_commit_error_still_rolls_back_db(self) -> None:
        db = _InMemoryMediaAsyncSession()
        db.fail_on_commit = SQLAlchemyError("commit failed")
        storage = InMemoryStorageService()
        storage.fail_on_delete = StorageServiceError("delete failed during cleanup")
        service = MediaService(db=cast(AsyncSession, db), storage=storage)

        with self.assertRaises(SQLAlchemyError):
            await service.upload_media(self._make_upload(), "user_a")

        self.assertEqual(db.rollback_calls, 1)
        self.assertEqual(db.committed, {})


class IndependentInfrastructureAndContractTests(unittest.TestCase):
    """Spec-first black-box verification for AC 1, AC 2, AC 3, and AC 6."""

    def test_ac1_docker_compose_defines_standard_minio_service(self) -> None:
        compose_path = REPO_ROOT / "docker-compose.yaml"
        self.assertTrue(compose_path.exists(), "Root docker-compose.yaml must exist")
        compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

        minio = compose["services"]["minio"]
        self.assertEqual(minio["container_name"], "tour-guide-minio")
        self.assertIn(minio["image"], {"quay.io/minio/minio:latest", "pgsty/minio:latest"})
        self.assertEqual(minio["command"], 'server /data --console-address ":9001"')
        self.assertEqual(minio["environment"]["MINIO_ROOT_USER"], "minioadmin")
        self.assertEqual(minio["environment"]["MINIO_ROOT_PASSWORD"], "minioadmin123")
        self.assertIn("9000:9000", minio["ports"])
        self.assertIn("9001:9001", minio["ports"])
        self.assertIn("minio-data:/data", minio["volumes"])
        self.assertIn("minio-data", compose["volumes"])

    def test_ac2_storage_settings_defaults_overrides_env_example_and_dependencies(self) -> None:
        storage_keys = (
            "STORAGE_PROVIDER",
            "STORAGE_ENDPOINT_URL",
            "STORAGE_ACCESS_KEY",
            "STORAGE_SECRET_KEY",
            "STORAGE_BUCKET_NAME",
            "STORAGE_REGION",
            "STORAGE_PUBLIC_URL_PREFIX",
        )
        saved_env = {k: os.environ.pop(k, None) for k in storage_keys}
        try:
            defaults = get_settings()
            self.assertEqual(defaults.storage_provider, "minio")
            self.assertEqual(defaults.storage_endpoint_url, "http://localhost:9000")
            self.assertEqual(defaults.storage_access_key, "minioadmin")
            self.assertEqual(defaults.storage_secret_key, "minioadmin123")
            self.assertEqual(defaults.storage_bucket_name, "tour-guide-media")
            self.assertEqual(defaults.storage_region, "us-east-1")
            self.assertEqual(
                defaults.storage_public_url_prefix, "http://localhost:9000/tour-guide-media"
            )

            os.environ["STORAGE_PROVIDER"] = "s3"
            os.environ["STORAGE_ENDPOINT_URL"] = "https://s3.example.test"
            os.environ["STORAGE_ACCESS_KEY"] = SYNTHETIC_STORAGE_ID
            os.environ["STORAGE_SECRET_KEY"] = SYNTHETIC_STORAGE_CREDENTIAL
            os.environ["STORAGE_BUCKET_NAME"] = "custom-bucket"
            os.environ["STORAGE_REGION"] = "ap-southeast-1"
            os.environ["STORAGE_PUBLIC_URL_PREFIX"] = "https://cdn.example.test/media"

            overridden = get_settings()
            self.assertEqual(overridden.storage_provider, "s3")
            self.assertEqual(overridden.storage_endpoint_url, "https://s3.example.test")
            self.assertEqual(overridden.storage_access_key, SYNTHETIC_STORAGE_ID)
            self.assertEqual(overridden.storage_secret_key, SYNTHETIC_STORAGE_CREDENTIAL)
            self.assertEqual(overridden.storage_bucket_name, "custom-bucket")
            self.assertEqual(overridden.storage_region, "ap-southeast-1")
            self.assertEqual(overridden.storage_public_url_prefix, "https://cdn.example.test/media")
        finally:
            for key, prev in saved_env.items():
                if prev is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = prev

        env_example = (BACKEND_ROOT / ".env.example").read_text(encoding="utf-8")
        declared_env_keys = {
            line.split("=", 1)[0].strip()
            for line in env_example.splitlines()
            if line.strip() and not line.strip().startswith("#") and "=" in line
        }
        for key in storage_keys:
            self.assertIn(key, declared_env_keys)

        pyproject = tomllib.loads((BACKEND_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        deps = pyproject["project"]["dependencies"]
        self.assertTrue(any(dep.startswith("boto3") for dep in deps))
        uv_lock = (BACKEND_ROOT / "uv.lock").read_text(encoding="utf-8")
        self.assertIn('name = "boto3"', uv_lock)

    def test_ac3_s3_storage_operations_validation_redaction_and_factory(self) -> None:
        base_settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            storage_provider="minio",
            storage_endpoint_url="http://localhost:9000",
            storage_access_key=SYNTHETIC_STORAGE_ID,
            storage_secret_key=SYNTHETIC_STORAGE_CREDENTIAL,
            storage_bucket_name="tour-guide-media",
            storage_region="us-east-1",
            storage_public_url_prefix="http://localhost:9000/tour-guide-media",
        )

        # Existing bucket should not call create_bucket
        existing_client = MagicMock()
        storage = S3StorageService(settings=base_settings, client=existing_client)
        storage.ensure_bucket_exists()
        existing_client.head_bucket.assert_called_once_with(Bucket="tour-guide-media")
        existing_client.create_bucket.assert_not_called()

        # BucketAlreadyOwnedByYou race during create_bucket should succeed cleanly
        race_client = MagicMock()
        race_client.head_bucket.side_effect = ClientError(
            {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            "HeadBucket",
        )
        race_client.create_bucket.side_effect = ClientError(
            {"Error": {"Code": "BucketAlreadyOwnedByYou", "Message": "Owned"}},
            "CreateBucket",
        )
        S3StorageService(settings=base_settings, client=race_client).ensure_bucket_exists()

        # Non-404 head_bucket error (e.g., 403) must fail and NOT call create_bucket
        denied_client = MagicMock()
        denied_client.head_bucket.side_effect = ClientError(
            {
                "Error": {
                    "Code": "AccessDenied",
                    "Message": f"Denied for Credential={SYNTHETIC_STORAGE_ID}/20261112/us-east-1/s3",
                },
                "ResponseMetadata": {"HTTPStatusCode": 403},
            },
            "HeadBucket",
        )
        denied_storage = S3StorageService(settings=base_settings, client=denied_client)
        with self.assertRaises(StorageServiceError) as err_ctx:
            denied_storage.ensure_bucket_exists()
        self.assertNotIn(SYNTHETIC_STORAGE_ID, str(err_ctx.exception))
        self.assertNotIn(SYNTHETIC_STORAGE_CREDENTIAL, str(err_ctx.exception))
        denied_client.create_bucket.assert_not_called()

        # upload_file, get_presigned_url, delete_file operations & key normalization
        op_client = MagicMock()
        op_client.generate_presigned_url.return_value = "http://localhost:9000/signed"
        op_storage = S3StorageService(settings=base_settings, client=op_client)

        op_storage.upload_file("/user_a/id/file.png", b"png-bytes", "image/png")
        op_client.put_object.assert_called_once_with(
            Bucket="tour-guide-media",
            Key="user_a/id/file.png",
            Body=b"png-bytes",
            ContentType="image/png",
        )

        signed = op_storage.get_presigned_url("/user_a/id/file.png", expires_in=900)
        self.assertEqual(signed, "http://localhost:9000/signed")
        op_client.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={"Bucket": "tour-guide-media", "Key": "user_a/id/file.png"},
            ExpiresIn=900,
        )

        op_storage.delete_file("/user_a/id/file.png")
        op_client.delete_object.assert_called_once_with(
            Bucket="tour-guide-media",
            Key="user_a/id/file.png",
        )

        # Input boundary validation
        with self.assertRaises(ValueError):
            op_storage.upload_file("   ", b"data", "image/png")
        with self.assertRaises(ValueError):
            op_storage.get_presigned_url("/", expires_in=60)
        with self.assertRaises(ValueError):
            op_storage.get_presigned_url("user_a/id/file.png", expires_in=0)
        with self.assertRaises(ValueError):
            op_storage.delete_file("")

        # BotoCoreError wrapping redacts credentials
        op_client.put_object.side_effect = BotoCoreError()
        with self.assertRaises(StorageServiceError):
            op_storage.upload_file("user_a/id/file.png", b"png", "image/png")

        # Incomplete settings fail closed without leaking secrets
        incomplete = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            storage_provider="minio",
            storage_endpoint_url="http://localhost:9000",
            storage_access_key="",
            storage_secret_key="",
            storage_bucket_name="tour-guide-media",
        )
        ok, msg = S3StorageService(settings=incomplete).check_connection()
        self.assertFalse(ok)
        self.assertIn("STORAGE_ACCESS_KEY", msg)
        self.assertIn("STORAGE_SECRET_KEY", msg)

        # check_connection treats 404 head_bucket as reachable server with missing bucket
        missing_bucket_client = MagicMock()
        missing_bucket_client.head_bucket.side_effect = ClientError(
            {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            "HeadBucket",
        )
        ok_404, msg_404 = S3StorageService(
            settings=base_settings, client=missing_bucket_client
        ).check_connection()
        self.assertTrue(ok_404)
        self.assertIn("does not exist yet", msg_404)

        # boto3 client initialization uses sigv4, path addressing, and R2-compatible checksums
        with patch("src.core.storage.boto3.client") as mock_boto_client:
            S3StorageService(settings=base_settings).ensure_bucket_exists()
            mock_boto_client.assert_called_once()
            _, kwargs = mock_boto_client.call_args
            self.assertEqual(kwargs["endpoint_url"], "http://localhost:9000")
            self.assertEqual(kwargs["region_name"], "us-east-1")
            self.assertEqual(kwargs["config"].signature_version, "s3v4")
            self.assertEqual(kwargs["config"].s3, {"addressing_style": "path"})
            self.assertEqual(kwargs["config"].request_checksum_calculation, "when_required")
            self.assertEqual(kwargs["config"].response_checksum_validation, "when_required")

        # Separate presign client also uses R2-compatible checksum settings
        presign_settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            storage_provider="s3",
            storage_endpoint_url="https://internal.r2.example.test",
            storage_access_key=SYNTHETIC_STORAGE_ID,
            storage_secret_key=SYNTHETIC_STORAGE_CREDENTIAL,
            storage_bucket_name="tour-guide-media",
            storage_region="auto",
            storage_public_url_prefix="https://public.r2.example.test",
        )
        with patch("src.core.storage.boto3.client") as mock_presign_client:
            mock_presign_client.return_value.generate_presigned_url.return_value = (
                "https://public.r2.example.test/tour-guide-media/u/f.png"
            )
            S3StorageService(settings=presign_settings).get_presigned_url("u/f.png")
            mock_presign_client.assert_called_once()
            _, presign_kwargs = mock_presign_client.call_args
            self.assertEqual(presign_kwargs["endpoint_url"], "https://public.r2.example.test")
            self.assertEqual(presign_kwargs["region_name"], "auto")
            self.assertEqual(presign_kwargs["config"].request_checksum_calculation, "when_required")
            self.assertEqual(presign_kwargs["config"].response_checksum_validation, "when_required")

        # Unsupported provider raises StorageServiceError and maps to HTTP 503 via dependency
        bad_provider = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            storage_provider="unsupported-gcs",
        )
        with self.assertRaises(StorageServiceError):
            create_storage_service(bad_provider)

        with patch.dict(os.environ, {"STORAGE_PROVIDER": "unsupported-gcs"}, clear=False):
            with self.assertRaises(HTTPException) as dep_ctx:
                get_storage_service()
            self.assertEqual(dep_ctx.exception.status_code, 503)

    def test_ac6_live_openapi_matches_exported_mobile_openapi(self) -> None:
        live_schema = app.openapi()
        mobile_openapi = json.loads((MOBILE_ROOT / "openapi.json").read_text(encoding="utf-8"))
        self.assertEqual(live_schema["paths"]["/api/media"], mobile_openapi["paths"]["/api/media"])
        self.assertEqual(
            live_schema["paths"]["/api/media/{media_file_id}"],
            mobile_openapi["paths"]["/api/media/{media_file_id}"],
        )
        self.assertEqual(
            live_schema["components"]["schemas"]["MediaFileResponse"],
            mobile_openapi["components"]["schemas"]["MediaFileResponse"],
        )


class IndependentMediaBoundaryAndSecurityTests(unittest.TestCase):
    """Black-box boundary, auth, ownership spoofing, and rollback HTTP tests."""

    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.fake_db = _InMemoryMediaAsyncSession()
        self.fake_storage = InMemoryStorageService()

        async def _override_get_db() -> AsyncIterator[Any]:
            try:
                yield self.fake_db
            except Exception:
                await self.fake_db.rollback()
                raise
            finally:
                await self.fake_db.close()

        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_storage_service] = lambda: self.fake_storage
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_storage_service, None)

    def _headers(self, subject: str, *, expired: bool = False) -> dict[str, str]:
        lifetime = timedelta(minutes=-5) if expired else timedelta(minutes=5)
        token = make_access_token(subject, lifetime=lifetime)
        return {"Authorization": f"Bearer {token}"}

    def test_auth_rejects_expired_non_bearer_missing_and_whitespace_subjects(self) -> None:
        expired_resp = self.client.post(
            "/api/media",
            headers=self._headers("user_a", expired=True),
            files={"file": ("a.jpg", b"abc", "image/jpeg")},
        )
        self.assertEqual(expired_resp.status_code, 401)

        basic_resp = self.client.post(
            "/api/media",
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
            files={"file": ("a.jpg", b"abc", "image/jpeg")},
        )
        self.assertEqual(basic_resp.status_code, 401)

        no_sub = make_access_token("", sub=None)
        no_sub_resp = self.client.get(
            f"/api/media/{uuid4()}",
            headers={"Authorization": f"Bearer {no_sub}"},
        )
        self.assertEqual(no_sub_resp.status_code, 401)

        blank_sub = self.client.post(
            "/api/media",
            headers=self._headers("  user_a  "),
            files={"file": ("a.jpg", b"abc", "image/jpeg")},
        )
        self.assertEqual(blank_sub.status_code, 401)
        self.assertEqual(self.fake_db.committed, {})
        self.assertEqual(self.fake_storage.objects, {})

    def test_all_allowed_mime_types_default_purpose_and_boundaries(self) -> None:
        headers = self._headers("user_a")

        # Default purpose when omitted + parameterized uppercase Content-Type
        default_resp = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("photo.jpg", b"x", "IMAGE/JPEG; charset=binary")},
        )
        self.assertEqual(default_resp.status_code, 201, default_resp.text)
        self.assertEqual(default_resp.json()["purpose"], "chat_attachment")
        self.assertEqual(default_resp.json()["mime_type"], "image/jpeg")
        self.assertEqual(default_resp.json()["byte_size"], 1)

        # Every allowed MIME type is accepted
        for mime in sorted(ALLOWED_MEDIA_MIME_TYPES):
            with self.subTest(mime=mime):
                resp = self.client.post(
                    "/api/media",
                    headers=headers,
                    files={"file": ("sample.bin", b"payload", mime)},
                    data={"purpose": "p" * 32},  # exact 32-char boundary
                )
                self.assertEqual(resp.status_code, 201, resp.text)
                self.assertEqual(resp.json()["mime_type"], mime)
                self.assertEqual(resp.json()["purpose"], "p" * 32)

        # Disallowed XSS/script MIME types rejected
        for bad_mime in ("image/svg+xml", "application/javascript", "text/plain"):
            with self.subTest(bad_mime=bad_mime):
                resp = self.client.post(
                    "/api/media",
                    headers=headers,
                    files={"file": ("bad.svg", b"<svg/>", bad_mime)},
                )
                self.assertEqual(resp.status_code, 422)

        # Overlong purpose (>32 chars) rejected
        overlong_purpose = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("a.png", b"png", "image/png")},
            data={"purpose": "p" * 33},
        )
        self.assertEqual(overlong_purpose.status_code, 422)

        # Exact 20 MB boundary accepted
        exact_20mb = self.client.post(
            "/api/media",
            headers=headers,
            files={"file": ("max.jpg", b"m" * MAX_MEDIA_FILE_BYTES, "image/jpeg")},
        )
        self.assertEqual(exact_20mb.status_code, 201, exact_20mb.text)
        self.assertEqual(exact_20mb.json()["byte_size"], MAX_MEDIA_FILE_BYTES)

    def test_filename_sanitization_and_client_user_id_spoofing_ignored(self) -> None:
        headers_a = self._headers("user_a")
        headers_victim = self._headers("victim_user")

        # Attempt to spoof user_id via form field and query string
        long_name = "a" * 300 + ".png"
        resp = self.client.post(
            "/api/media?user_id=victim_user",
            headers=headers_a,
            files={"file": (rf"C:\temp\..\..\{long_name}", b"png-bytes", "image/png")},
            data={"purpose": "chat_attachment", "user_id": "victim_user"},
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        body = resp.json()
        media_id = UUID(body["media_file_id"])
        self.assertLessEqual(len(body["original_filename"]), 255)

        stored_row = self.fake_db.committed[media_id]
        self.assertEqual(stored_row.user_id, "user_a")
        self.assertTrue(stored_row.object_key.startswith(f"user_a/{media_id}/"))
        self.assertNotIn("..", stored_row.object_key)
        self.assertLessEqual(len(stored_row.object_key), 500)

        # Victim user cannot retrieve this media (404, never 403)
        victim_get = self.client.get(f"/api/media/{media_id}", headers=headers_victim)
        self.assertEqual(victim_get.status_code, 404)

        # Dot-only filename falls back safely to upload.bin
        dot_resp = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("..", b"webp-bytes", "image/webp")},
        )
        self.assertEqual(dot_resp.status_code, 201)
        self.assertIsNone(dot_resp.json()["original_filename"])
        dot_id = UUID(dot_resp.json()["media_file_id"])
        self.assertTrue(self.fake_db.committed[dot_id].object_key.endswith("/upload.bin"))

    def test_get_media_generates_fresh_url_and_maps_storage_failure_to_503(self) -> None:
        headers_a = self._headers("user_a")
        upload_resp = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("fresh.jpg", b"jpg-data", "image/jpeg")},
        )
        self.assertEqual(upload_resp.status_code, 201)
        media_id = upload_resp.json()["media_file_id"]
        first_url = upload_resp.json()["url"]

        # Simulate rotated presigned URL prefix on subsequent GET
        self.fake_storage.public_url_prefix = "http://localhost:9000/rotated-prefix"
        get_resp = self.client.get(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(get_resp.status_code, 200)
        second_url = get_resp.json()["url"]
        self.assertNotEqual(first_url, second_url)
        self.assertTrue(second_url.startswith("http://localhost:9000/rotated-prefix/"))

        # Storage failure during GET returns 503 ErrorEnvelope
        self.fake_storage.fail_on_presign = StorageServiceError("MinIO down during GET")
        fail_get = self.client.get(f"/api/media/{media_id}", headers=headers_a)
        self.assertEqual(fail_get.status_code, 503)
        self.assertEqual(set(fail_get.json()), {"path", "timestamp", "detail"})

    def test_ensure_bucket_and_presign_failures_return_503_with_clean_rollback(self) -> None:
        headers_a = self._headers("user_a")

        self.fake_storage.fail_on_ensure_bucket = StorageServiceError("bucket check failed")
        bucket_fail = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("a.jpg", b"jpg", "image/jpeg")},
        )
        self.assertEqual(bucket_fail.status_code, 503)
        self.assertEqual(self.fake_db.committed, {})
        self.assertEqual(self.fake_storage.objects, {})

        self.fake_storage.fail_on_presign = StorageServiceError("presign failed")
        presign_fail = self.client.post(
            "/api/media",
            headers=headers_a,
            files={"file": ("b.jpg", b"jpg", "image/jpeg")},
        )
        self.assertEqual(presign_fail.status_code, 503)
        self.assertEqual(self.fake_db.committed, {})
        self.assertEqual(self.fake_storage.objects, {})
        self.assertEqual(len(self.fake_storage.deleted_keys), 1)


if __name__ == "__main__":
    unittest.main()
