"""Live MinIO and PostgreSQL integration tests for object storage and Media API."""

import logging
import os
import time
import unittest
import uuid
from dataclasses import replace
from typing import Any
from unittest.mock import patch
from uuid import UUID

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import app
from src.core.setting import get_settings
from src.core.storage import S3StorageService
from src.models.media_files import MediaFileModel
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_access_token,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


def _require_live_minio() -> None:
    settings = get_settings()
    health_url = f"{settings.storage_endpoint_url.rstrip('/')}/minio/health/live"
    try:
        response = httpx.get(health_url, timeout=2.0)
    except httpx.HTTPError as exc:
        raise unittest.SkipTest(
            f"Live MinIO container is not reachable at {health_url}: {exc}"
        ) from exc
    if response.status_code != 200:
        raise unittest.SkipTest(
            f"Live MinIO healthcheck at {health_url} returned HTTP {response.status_code}"
        )


def _make_raw_s3_client() -> Any:
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.storage_endpoint_url,
        aws_access_key_id=settings.storage_access_key,
        aws_secret_access_key=settings.storage_secret_key,
        region_name=settings.storage_region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


class MinIOStorageIntegrationTests(unittest.TestCase):
    """Verifies S3StorageService directly against the live MinIO container."""

    def setUp(self) -> None:
        # HTTPX INFO logs contain signed download URLs, which are bearer capabilities.
        self.enterContext(patch.object(logging.getLogger("httpx"), "disabled", True))
        _require_live_minio()
        self.settings = get_settings()
        self.storage = S3StorageService(settings=self.settings)

    def test_minio_health_and_check_connection(self) -> None:
        health = httpx.get(
            f"{self.settings.storage_endpoint_url.rstrip('/')}/minio/health/live",
            timeout=3.0,
        )
        self.assertEqual(health.status_code, 200)

        ok, message = self.storage.check_connection()
        self.assertTrue(ok, message)
        self.assertIn("Connected successfully", message)
        self.assertIn(self.settings.storage_bucket_name, message)

    def test_check_connection_with_invalid_credentials_fails_and_redacts_secrets(self) -> None:
        bad_id = "wrong-minio-user-id"
        bad_secret = "wrong-minio-secret-credential"
        bad_settings = replace(
            self.settings,
            storage_access_key=bad_id,
            storage_secret_key=bad_secret,
        )
        bad_storage = S3StorageService(settings=bad_settings)
        ok, message = bad_storage.check_connection()
        self.assertFalse(ok)
        self.assertNotIn(bad_id, message)
        self.assertNotIn(bad_secret, message)

    def test_ensure_bucket_exists_creates_temp_bucket_idempotently(self) -> None:
        temp_bucket = f"tour-guide-it-{uuid.uuid4().hex[:12]}"
        temp_settings = replace(self.settings, storage_bucket_name=temp_bucket)
        temp_storage = S3StorageService(settings=temp_settings)
        raw_client = _make_raw_s3_client()

        def _cleanup_bucket() -> None:
            try:
                listed = raw_client.list_objects_v2(Bucket=temp_bucket)
                for obj in listed.get("Contents", []):
                    raw_client.delete_object(Bucket=temp_bucket, Key=obj["Key"])
                raw_client.delete_bucket(Bucket=temp_bucket)
            except Exception:
                pass

        self.addCleanup(_cleanup_bucket)

        temp_storage.ensure_bucket_exists()
        temp_storage.ensure_bucket_exists()  # Must be idempotent when bucket already exists
        raw_client.head_bucket(Bucket=temp_bucket)

    def test_upload_presigned_download_and_delete_round_trip(self) -> None:
        self.storage.ensure_bucket_exists()
        object_key = f"integration-test/{uuid.uuid4()}/dalat view.jpg"
        payload = b"\xff\xd8\xff\xe0MINIO-LIVE-ROUNDTRIP-" + os.urandom(256)

        self.addCleanup(self.storage.delete_file, object_key)

        self.storage.upload_file(object_key, payload, "image/jpeg")
        presigned_url = self.storage.get_presigned_url(object_key, expires_in=300)
        self.assertLessEqual(len(presigned_url), 1000)

        download_resp = httpx.get(presigned_url, timeout=5.0)
        self.assertEqual(download_resp.status_code, 200)
        self.assertEqual(download_resp.headers.get("content-type"), "image/jpeg")
        self.assertEqual(download_resp.content, payload)

        self.storage.delete_file(object_key)
        deleted_resp = httpx.get(presigned_url, timeout=5.0)
        self.assertEqual(deleted_resp.status_code, 404)

    def test_presigned_url_expires_without_deleting_the_object(self) -> None:
        self.storage.ensure_bucket_exists()
        object_key = f"integration-test/{uuid.uuid4()}/expiry.txt"
        payload = b"synthetic-minio-expiry"
        self.addCleanup(self.storage.delete_file, object_key)
        self.storage.upload_file(object_key, payload, "text/plain")
        expired_url = self.storage.get_presigned_url(object_key, expires_in=10)
        self.assertEqual(httpx.get(expired_url, timeout=3.0).status_code, 200)

        deadline = time.monotonic() + 16.0
        while True:
            response = httpx.get(expired_url, timeout=3.0)
            if response.status_code == 403 or time.monotonic() >= deadline:
                break
            self.assertEqual(response.status_code, 200)
            time.sleep(0.2)
        self.assertEqual(response.status_code, 403)
        self.assertIn("Request has expired", response.text)
        fresh_url = self.storage.get_presigned_url(object_key, expires_in=300)
        fresh = httpx.get(fresh_url, timeout=3.0)
        self.assertEqual(fresh.status_code, 200)
        self.assertEqual(fresh.content, payload)


class MediaApiMinIOIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    """End-to-end integration tests across FastAPI, PostgreSQL (integration_test), and live MinIO."""

    async def asyncSetUp(self) -> None:
        self.enterContext(patch.object(logging.getLogger("httpx"), "disabled", True))
        _require_live_minio()
        await super().asyncSetUp()
        self.user_a = f"media-user-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"media-user-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
        )
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )
        self.created_keys: list[str] = []

    async def asyncTearDown(self) -> None:
        storage = S3StorageService(settings=get_settings())
        for key in self.created_keys:
            try:
                storage.delete_file(key)
            except Exception:
                pass
        await self.client.aclose()
        self.settings_patch.stop()
        await super().asyncTearDown()

    def _headers(self, subject: str) -> dict[str, str]:
        token = make_access_token(subject)
        return {"Authorization": f"Bearer {token}"}

    async def test_upload_retrieve_presigned_download_and_cross_user_404_end_to_end(self) -> None:
        payload = b"\x89PNG\r\n\x1a\n" + os.urandom(512)
        upload_resp = await self.client.post(
            "/api/media",
            headers=self._headers(self.user_a),
            files={"file": ("ho-xuan-huong.png", payload, "image/png")},
            data={"purpose": "trip_photo"},
        )
        self.assertEqual(upload_resp.status_code, 201, upload_resp.text)
        body = upload_resp.json()
        media_id = UUID(body["media_file_id"])
        expected_key = f"{self.user_a}/{media_id}/ho-xuan-huong.png"
        self.created_keys.append(expected_key)

        self.assertNotIn("user_id", body)
        self.assertEqual(body["original_filename"], "ho-xuan-huong.png")
        self.assertEqual(body["mime_type"], "image/png")
        self.assertEqual(body["byte_size"], len(payload))
        self.assertEqual(body["purpose"], "trip_photo")
        self.assertIsNotNone(body["url"])

        # Presigned URL from POST downloads exact bytes from live MinIO
        async with httpx.AsyncClient() as http_client:
            dl_post = await http_client.get(body["url"], timeout=5.0)
            self.assertEqual(dl_post.status_code, 200)
            self.assertEqual(dl_post.content, payload)

        # Verify persisted PostgreSQL row in integration_test schema
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            row = await session.get(MediaFileModel, media_id)
            self.assertIsNotNone(row)
            assert row is not None
            self.assertEqual(row.user_id, self.user_a)
            self.assertEqual(row.object_key, expected_key)
            self.assertEqual(row.byte_size, len(payload))
            self.assertEqual(row.mime_type, "image/png")
            self.assertEqual(row.purpose, "trip_photo")
            self.assertIsNone(row.deleted_at)

        # Owner GET returns 200 with fresh working presigned URL
        owner_get = await self.client.get(
            f"/api/media/{media_id}", headers=self._headers(self.user_a)
        )
        self.assertEqual(owner_get.status_code, 200, owner_get.text)
        owner_body = owner_get.json()
        self.assertEqual(owner_body["media_file_id"], str(media_id))
        async with httpx.AsyncClient() as http_client:
            dl_get = await http_client.get(owner_body["url"], timeout=5.0)
            self.assertEqual(dl_get.status_code, 200)
            self.assertEqual(dl_get.content, payload)

        # Cross-user GET returns 404 ErrorEnvelope (never 403)
        other_get = await self.client.get(
            f"/api/media/{media_id}", headers=self._headers(self.user_b)
        )
        self.assertEqual(other_get.status_code, 404)
        self.assertEqual(set(other_get.json()), {"path", "timestamp", "detail"})

        # Non-existent UUID returns 404 ErrorEnvelope
        missing_get = await self.client.get(
            f"/api/media/{uuid.uuid4()}", headers=self._headers(self.user_a)
        )
        self.assertEqual(missing_get.status_code, 404)
        self.assertEqual(set(missing_get.json()), {"path", "timestamp", "detail"})

        path = f"/api/media/{media_id}"
        for headers, status in (({}, 401), (self._headers(self.user_b), 404)):
            denied = await self.client.delete(path, headers=headers)
            self.assertEqual(denied.status_code, status)
            self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
        deleted = await self.client.delete(path, headers=self._headers(self.user_a))
        self.assertEqual(deleted.status_code, 204)
        async with self.test_sessionmaker() as session:
            row = await session.get(MediaFileModel, media_id)
            assert row is not None
            self.assertIsNotNone(row.deleted_at)
        async with httpx.AsyncClient() as http_client:
            removed = await http_client.get(owner_body["url"], timeout=5.0)
            self.assertEqual(removed.status_code, 404)

        deleted_get = await self.client.get(
            f"/api/media/{media_id}", headers=self._headers(self.user_a)
        )
        self.assertEqual(deleted_get.status_code, 404)
        self.assertEqual(set(deleted_get.json()), {"path", "timestamp", "detail"})

    async def test_db_flush_fk_and_commit_failures_leave_no_orphan_rows_or_minio_objects(
        self,
    ) -> None:
        raw_client = _make_raw_s3_client()
        bucket = get_settings().storage_bucket_name
        S3StorageService(settings=get_settings()).ensure_bucket_exists()

        error_client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        try:
            # 1. FK failure on flush (subject absent from users) must abort before uploading to MinIO
            ghost_user = f"ghost-user-{uuid.uuid4().hex[:8]}"
            fk_resp = await error_client.post(
                "/api/media",
                headers=self._headers(ghost_user),
                files={"file": ("ghost.jpg", b"ghost-payload", "image/jpeg")},
            )
            self.assertEqual(fk_resp.status_code, 500)
            listed_ghost = raw_client.list_objects_v2(Bucket=bucket, Prefix=f"{ghost_user}/")
            self.assertEqual(listed_ghost.get("KeyCount", 0), 0)

            # 2. Commit failure after live MinIO upload must roll back DB AND delete MinIO object
            before_keys = {
                obj["Key"]
                for obj in raw_client.list_objects_v2(Bucket=bucket, Prefix=f"{self.user_a}/").get(
                    "Contents", []
                )
            }
            with patch.object(
                AsyncSession,
                "commit",
                autospec=True,
                side_effect=SQLAlchemyError("simulated commit failure"),
            ):
                commit_fail_resp = await error_client.post(
                    "/api/media",
                    headers=self._headers(self.user_a),
                    files={"file": ("rollback.jpg", b"rollback-payload", "image/jpeg")},
                )
            self.assertEqual(commit_fail_resp.status_code, 500)

            after_keys = {
                obj["Key"]
                for obj in raw_client.list_objects_v2(Bucket=bucket, Prefix=f"{self.user_a}/").get(
                    "Contents", []
                )
            }
            self.assertEqual(after_keys, before_keys)
        finally:
            await error_client.aclose()

        # Verify no orphan rows exist in media_files
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            rows = (await session.execute(select(MediaFileModel))).scalars().all()
            self.assertEqual(rows, [])

    async def test_presigned_url_for_deleted_minio_object_returns_404_when_accessed(self) -> None:
        # Sanity check with real boto3 head_object after explicit cleanup
        storage = S3StorageService(settings=get_settings())
        storage.ensure_bucket_exists()
        raw_client = _make_raw_s3_client()
        key = f"{self.user_a}/{uuid.uuid4()}/ephemeral.txt"
        storage.upload_file(key, b"temp", "text/plain")
        storage.delete_file(key)
        with self.assertRaises(ClientError) as ctx:
            raw_client.head_object(Bucket=get_settings().storage_bucket_name, Key=key)
        self.assertEqual(ctx.exception.response["ResponseMetadata"]["HTTPStatusCode"], 404)


if __name__ == "__main__":
    unittest.main()
