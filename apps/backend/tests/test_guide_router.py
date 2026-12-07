import unittest
from datetime import date

from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.app import app
from src.modules.guide.guide_dependency import get_guide_service
from src.modules.guide.guide_dto import (
    GuideEntryDetail,
    GuideEntrySummary,
    GuideListResponse,
    GuideSection,
    GuideSource,
)
from src.shared.destination_dto import DestinationPoiImageSummary
from tests.auth_helpers import make_access_token, use_synthetic_auth


class _FakeGuideService:
    async def list_entries(self, destination_id: str, **_: object) -> GuideListResponse:
        if destination_id == "missing":
            raise HTTPException(status_code=404, detail="Destination not found")
        return GuideListResponse(
            destination_id=destination_id,
            items=[
                GuideEntrySummary(
                    doc_id="da-lat:doc:cho-da-lat:vi",
                    destination_id="da-lat",
                    kind="poi",
                    poi_id="da-lat:poi:001",
                    title="Chợ Đà Lạt",
                    excerpt="Nội dung ngắn.",
                    language="vi",
                    available_languages=["vi", "en"],
                    category="sightseeing",
                    tags=["mua sắm"],
                    primary_image=DestinationPoiImageSummary(image_status="unavailable"),
                    source=GuideSource(
                        source_id="src:da-lat:guide",
                        url="https://example.com/guide",
                        license="CC BY 4.0",
                        retrieved_at=date(2026, 11, 14),
                    ),
                )
            ],
            next_cursor=None,
        )

    async def get_entry(self, destination_id: str, doc_id: str, **_: object) -> GuideEntryDetail:
        if doc_id == "missing":
            raise HTTPException(status_code=404, detail="Guide entry not found")
        return GuideEntryDetail(
            doc_id=doc_id,
            destination_id=destination_id,
            kind="topic",
            poi_id=None,
            title="Lịch sử Đà Lạt",
            language="vi",
            available_languages=["vi"],
            sections=[GuideSection(heading="Tổng quan", content="Nội dung")],
            sources=[
                GuideSource(
                    source_id="src:da-lat:guide",
                    url="https://example.com/guide",
                    license="CC BY 4.0",
                    retrieved_at=date(2026, 11, 14),
                )
            ],
            poi=None,
        )


class GuideRouterTest(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        app.dependency_overrides[get_guide_service] = lambda: _FakeGuideService()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(get_guide_service, None)

    def test_openapi_documents_guide_paths(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/api/destinations/{destination_id}/guide", paths)
        self.assertIn("/api/destinations/{destination_id}/guide/{doc_id}", paths)

    def test_list_route_returns_structured_result(self) -> None:
        response = self.client.get(
            "/api/destinations/da-lat/guide?language=vi&query=cho&limit=20",
            headers={
                "Authorization": f"Bearer {make_access_token('test-user-a')}",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["title"], "Chợ Đà Lạt")
        self.assertEqual(response.json()["items"][0]["source"]["license"], "CC BY 4.0")

    def test_detail_route_returns_structured_sections(self) -> None:
        response = self.client.get(
            "/api/destinations/da-lat/guide/da-lat:doc:lich-su-da-lat:vi?language=vi",
            headers={
                "Authorization": f"Bearer {make_access_token('test-user-a')}",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sections"][0]["heading"], "Tổng quan")

    def test_not_found_uses_error_envelope(self) -> None:
        response = self.client.get(
            "/api/destinations/da-lat/guide/missing?language=vi",
            headers={
                "Authorization": f"Bearer {make_access_token('test-user-a')}",
            },
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["path"], "/api/destinations/da-lat/guide/missing")
        self.assertIn("timestamp", response.json())


if __name__ == "__main__":
    unittest.main()
