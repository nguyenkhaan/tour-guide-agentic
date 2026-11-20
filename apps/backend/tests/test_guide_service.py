import unittest
from unittest.mock import patch

from fastapi import HTTPException
from langchain_core.documents import Document

from src.modules.guide.guide_service import GuideService
from src.services.rag_corpus import CorpusResult
from src.shared.destination_dto import (
    DestinationPoiImageSummary,
    DestinationPoiSource,
    DestinationPoiSummary,
)


class _FakeRegistry:
    def __init__(self) -> None:
        source = DestinationPoiSource(
            source_id="src:da-lat:guide",
            url="https://example.com/guide",
            license="CC BY 4.0",
            status="approved",
        )
        self.poi = DestinationPoiSummary(
            poi_id="da-lat:poi:001",
            destination_id="da-lat",
            name_vi="Chợ Đà Lạt",
            name_en="Da Lat Market",
            category="sightseeing",
            lat=11.94,
            lon=108.44,
            source_urls=(source,),
            tags=["ẩm thực", "mua sắm"],
            verified_at="2026-11-14",
            primary_image=DestinationPoiImageSummary(
                image_url="https://example.com/market.jpg",
                source_url="https://example.com/image-source",
                license="CC BY 4.0",
                attribution="Example photographer",
                image_status="verified",
            ),
        )

    def get(self, destination_id: str) -> object:
        if destination_id != "da-lat":
            raise ValueError("Unsupported or disabled destination")
        return object()

    def list_pois(self, destination_id: str) -> list[dict[str, object]]:
        if destination_id != "da-lat":
            raise ValueError("Unsupported or disabled destination")
        return [self.poi.model_dump(mode="json")]


def _document(
    *,
    doc_id: str,
    lang: str,
    title: str,
    poi_id: str | None = "da-lat:poi:001",
    content: str = "# Tổng quan\n\nNội dung đã kiểm duyệt.",
) -> Document:
    return Document(
        id=doc_id,
        page_content=content,
        metadata={
            "destination_id": "da-lat",
            "doc_id": doc_id,
            "poi_id": poi_id,
            "lang": lang,
            "title": title,
            "source_id": "src:da-lat:guide",
            "source_url": "https://example.com/guide",
            "license": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "retrieved_at": "2026-11-14",
            "content_origin": "team_authored",
        },
    )


class GuideServiceTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.registry = _FakeRegistry()
        self.service = GuideService(self.registry)  # type: ignore[arg-type]
        self.docs = [
            _document(doc_id="da-lat:doc:cho-da-lat:vi", lang="vi", title="Chợ Đà Lạt"),
            _document(
                doc_id="da-lat:doc:cho-da-lat:en",
                lang="en",
                title="Da Lat Market",
            ),
            _document(
                doc_id="da-lat:doc:lich-su-da-lat:vi",
                lang="vi",
                title="Lịch sử Đà Lạt",
                poi_id=None,
                content="# Tổng quan\n\nLịch sử thành phố.",
            ),
        ]

    async def test_list_returns_only_approved_entries(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs, {"bad.md": "unapproved"}),
        ):
            response = await self.service.list_entries(
                "da-lat",
                language="vi",
                query=None,
                category=None,
                kind=None,
                limit=50,
                cursor=None,
            )

        self.assertEqual(
            [item.doc_id for item in response.items],
            [
                "da-lat:doc:cho-da-lat:vi",
                "da-lat:doc:lich-su-da-lat:vi",
            ],
        )
        self.assertEqual(response.items[0].kind, "poi")
        self.assertEqual(response.items[1].kind, "topic")

    async def test_list_reads_the_poi_dataset_once_per_request(self) -> None:
        docs = self.docs + [
            _document(doc_id=f"da-lat:doc:extra-{index}:vi", lang="vi", title=f"Extra {index}")
            for index in range(5)
        ]
        with (
            patch(
                "src.modules.guide.guide_service.load_corpus", return_value=CorpusResult(docs, {})
            ),
            patch.object(self.registry, "list_pois", wraps=self.registry.list_pois) as list_pois,
        ):
            await self.service.list_entries(
                "da-lat",
                language="vi",
                query="cho",
                category=None,
                kind=None,
                limit=50,
                cursor=None,
            )

        self.assertEqual(list_pois.call_count, 1)

    async def test_detail_returns_sections_sources_and_verified_image(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs, {}),
        ):
            response = await self.service.get_entry(
                "da-lat", "da-lat:doc:cho-da-lat:vi", language="vi"
            )

        self.assertEqual(response.title, "Chợ Đà Lạt")
        self.assertIsNotNone(response.poi)
        assert response.poi is not None
        self.assertEqual(response.poi.poi_id, "da-lat:poi:001")
        self.assertTrue(response.sections)
        self.assertEqual(response.sources[0].url, "https://example.com/guide")
        self.assertEqual(response.poi.primary_image.image_status, "verified")
        self.assertNotIn("source_id:", response.sections[0].content)

    async def test_filters_are_destination_scoped_and_diacritic_insensitive(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs, {}),
        ):
            response = await self.service.list_entries(
                "da-lat",
                language="vi",
                query="cho da lat",
                category="sightseeing",
                kind="poi",
                limit=50,
                cursor=None,
            )

        self.assertEqual(len(response.items), 1)
        self.assertEqual(response.items[0].poi_id, "da-lat:poi:001")

    async def test_invalid_document_is_not_exposed(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs[:1], {"bad.md": "invalid metadata"}),
        ):
            response = await self.service.list_entries(
                "da-lat",
                language="vi",
                query=None,
                category=None,
                kind=None,
                limit=50,
                cursor=None,
            )

        self.assertEqual(len(response.items), 1)
        self.assertNotIn("bad.md", {item.doc_id for item in response.items})

    async def test_unknown_entry_returns_not_found(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs, {}),
        ):
            with self.assertRaises(HTTPException) as context:
                await self.service.get_entry("da-lat", "da-lat:doc:missing:vi", language="vi")

        self.assertEqual(context.exception.status_code, 404)

    async def test_missing_language_is_reported_without_fabricating_translation(self) -> None:
        with patch(
            "src.modules.guide.guide_service.load_corpus",
            return_value=CorpusResult(self.docs[:1], {}),
        ):
            with self.assertRaises(HTTPException) as context:
                await self.service.get_entry("da-lat", "da-lat:doc:cho-da-lat:vi", language="en")

        self.assertEqual(context.exception.status_code, 404)
        self.assertIn("language", str(context.exception.detail).lower())


if __name__ == "__main__":
    unittest.main()
