import io
import json
import os
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import jwt
from botocore.exceptions import ClientError
from fastapi import UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, Grouping, Null
from starlette.datastructures import Headers

from src.app import app
from src.core.setting import Settings
from src.core.storage import (
    InMemoryStorageService,
    S3StorageService,
    StorageServiceError,
    create_storage_service,
)
from src.db import get_db
from src.models.media_files import MediaFileModel
from src.modules.media.media_dto import MediaFileResponse
from src.modules.media.media_service import MAX_MEDIA_FILE_BYTES, MediaService

SYNTHETIC_JWT_KEY = "test-only-secret-with-at-least-32-bytes"
SYNTHETIC_STORAGE_ID = "synthetic-access-id"
SYNTHETIC_STORAGE_CREDENTIAL = "synthetic-storage-credential"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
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
            jwt_secret=None,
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
        self.prev_jwt = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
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
        if self.prev_jwt is None:
            os.environ.pop("JWT_SECRET", None)
        else:
            os.environ["JWT_SECRET"] = self.prev_jwt

    def _headers(self, subject: str) -> dict[str, str]:
        token = jwt.encode({"sub": subject}, SYNTHETIC_JWT_KEY, algorithm="HS256")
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


if __name__ == "__main__":
    unittest.main()
