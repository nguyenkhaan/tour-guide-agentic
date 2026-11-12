import json
import os
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.app import app
from src.modules.media.media_dto import MediaFileResponse, UploadMediaRequest

SYNTHETIC_JWT_KEY = "test-only-secret-with-at-least-32-bytes"
BACKEND_ROOT = Path(__file__).resolve().parents[1]
MOBILE_ROOT = BACKEND_ROOT.parent / "mobile"


class MediaDtoAndOpenApiTests(unittest.TestCase):
    def test_media_dtos_enforce_strict_contracts(self) -> None:
        now = datetime.now(UTC)
        mid = uuid4()

        upload = UploadMediaRequest(
            original_filename="photo.jpg",
            mime_type="image/jpeg",
            purpose="chat_attachment",
        )
        self.assertEqual(upload.purpose, "chat_attachment")

        default_purpose = UploadMediaRequest(mime_type="image/png")
        self.assertEqual(default_purpose.purpose, "chat_attachment")

        for bad_upload in (
            {"mime_type": ""},
            {"mime_type": "   "},
            {"mime_type": "image/jpeg", "original_filename": "   "},
            {"mime_type": "image/jpeg", "purpose": ""},
            {"mime_type": "image/jpeg", "user_id": "user_a"},
        ):
            with self.subTest(bad_upload=bad_upload), self.assertRaises(ValidationError):
                UploadMediaRequest.model_validate(bad_upload)

        resp = MediaFileResponse(
            media_file_id=mid,
            original_filename="photo.jpg",
            mime_type="image/jpeg",
            byte_size=2048,
            purpose="chat_attachment",
            created_at=now,
        )
        self.assertNotIn("user_id", resp.model_dump())

        with self.assertRaises(ValidationError):
            MediaFileResponse.model_validate({**resp.model_dump(), "byte_size": -1})

        with self.assertRaises(ValidationError):
            MediaFileResponse.model_validate({**resp.model_dump(), "user_id": "user_a"})

    def test_media_routes_and_dtos_locked_in_openapi_and_mobile_schema(self) -> None:
        live_schema = app.openapi()
        paths = live_schema["paths"]

        post_op = paths["/api/media"]["post"]
        self.assertTrue(post_op["security"])
        self.assertEqual(
            post_op["responses"]["201"]["content"]["application/json"]["schema"]["$ref"].rsplit(
                "/", 1
            )[-1],
            "MediaFileResponse",
        )
        for err_code in ("401", "422", "503"):
            self.assertIn(err_code, post_op["responses"])

        get_op = paths["/api/media/{media_file_id}"]["get"]
        self.assertTrue(get_op["security"])
        self.assertEqual(
            get_op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].rsplit(
                "/", 1
            )[-1],
            "MediaFileResponse",
        )
        for err_code in ("401", "422", "503"):
            self.assertIn(err_code, get_op["responses"])

        for dto_name in ("MediaFileResponse", "UploadMediaRequest"):
            self.assertIn(dto_name, live_schema["components"]["schemas"])

        mobile_openapi = json.loads((MOBILE_ROOT / "openapi.json").read_text(encoding="utf-8"))
        self.assertIn("/api/media", mobile_openapi["paths"])
        self.assertIn("/api/media/{media_file_id}", mobile_openapi["paths"])
        self.assertIn("MediaFileResponse", mobile_openapi["components"]["schemas"])
        self.assertIn("UploadMediaRequest", mobile_openapi["components"]["schemas"])

        generated_ts = (MOBILE_ROOT / "src/api/generated/schema.ts").read_text(encoding="utf-8")
        self.assertIn('"/api/media"', generated_ts)
        self.assertIn('"/api/media/{media_file_id}"', generated_ts)
        self.assertIn("MediaFileResponse", generated_ts)
        self.assertIn("UploadMediaRequest", generated_ts)


class MediaApiHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.prev_jwt = os.environ.get("JWT_SECRET")
        os.environ["JWT_SECRET"] = SYNTHETIC_JWT_KEY
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self.prev_jwt is None:
            os.environ.pop("JWT_SECRET", None)
        else:
            os.environ["JWT_SECRET"] = self.prev_jwt

    def _headers(self, subject: str) -> dict[str, str]:
        token = jwt.encode({"sub": subject}, SYNTHETIC_JWT_KEY, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    def test_media_endpoints_require_authentication(self) -> None:
        post_resp = self.client.post("/api/media", json={"mime_type": "image/jpeg"})
        self.assertEqual(post_resp.status_code, 401)
        self.assertEqual(set(post_resp.json()), {"path", "timestamp", "detail"})

        mid = uuid4()
        get_resp = self.client.get(f"/api/media/{mid}")
        self.assertEqual(get_resp.status_code, 401)
        self.assertEqual(set(get_resp.json()), {"path", "timestamp", "detail"})

        bad_jwt = self.client.post(
            "/api/media",
            headers={"Authorization": "Bearer invalid.jwt.token"},
            json={"mime_type": "image/jpeg"},
        )
        self.assertEqual(bad_jwt.status_code, 401)
        self.assertEqual(set(bad_jwt.json()), {"path", "timestamp", "detail"})

    def test_authenticated_media_endpoints_validate_inputs_and_return_503(self) -> None:
        headers = self._headers("user_a")

        # Validation still executes cleanly before capability check
        missing_mime = self.client.post(
            "/api/media",
            headers=headers,
            json={"purpose": "chat_attachment"},
        )
        self.assertEqual(missing_mime.status_code, 422)
        self.assertEqual(set(missing_mime.json()), {"path", "timestamp", "detail"})

        bad_post = self.client.post(
            "/api/media",
            headers=headers,
            json={"mime_type": "   ", "purpose": "chat_attachment"},
        )
        self.assertEqual(bad_post.status_code, 422)
        self.assertEqual(set(bad_post.json()), {"path", "timestamp", "detail"})

        extra_owner = self.client.post(
            "/api/media",
            headers=headers,
            json={"mime_type": "image/jpeg", "user_id": "user_b"},
        )
        self.assertEqual(extra_owner.status_code, 422)

        bad_uuid = self.client.get("/api/media/not-a-uuid", headers=headers)
        self.assertEqual(bad_uuid.status_code, 422)

        # Valid authenticated calls return 503 with explicit ErrorEnvelope
        upload_resp = self.client.post(
            "/api/media",
            headers=headers,
            json={
                "original_filename": "dalat.jpg",
                "mime_type": "image/jpeg",
                "purpose": "chat_attachment",
            },
        )
        self.assertEqual(upload_resp.status_code, 503)
        upload_body = upload_resp.json()
        self.assertEqual(set(upload_body), {"path", "timestamp", "detail"})
        self.assertEqual(upload_body["path"], "/api/media")
        self.assertIn("not enabled", upload_body["detail"].lower())

        mid = uuid4()
        get_resp = self.client.get(f"/api/media/{mid}", headers=headers)
        self.assertEqual(get_resp.status_code, 503)
        get_body = get_resp.json()
        self.assertEqual(set(get_body), {"path", "timestamp", "detail"})
        self.assertEqual(get_body["path"], f"/api/media/{mid}")
        self.assertIn("not enabled", get_body["detail"].lower())


if __name__ == "__main__":
    unittest.main()
