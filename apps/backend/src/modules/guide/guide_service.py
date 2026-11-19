import re
import unicodedata
from datetime import date
from typing import cast

import yaml
from fastapi import HTTPException
from langchain_core.documents import Document

from src.modules.guide.guide_dto import (
    GuideEntryDetail,
    GuideEntrySummary,
    GuideKind,
    GuideLanguage,
    GuideListResponse,
    GuideSection,
    GuideSource,
)
from src.services.destination_registry import DestinationRegistry
from src.services.rag_corpus import document_sections, load_corpus
from src.shared.destination_dto import (
    DestinationPoiImage,
    DestinationPoiImageSummary,
    DestinationPoiSummary,
)

_LANGUAGE_SUFFIX = re.compile(r":(vi|en)$")


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    without_marks = "".join(
        char for char in decomposed if unicodedata.category(char) != "Mn"
    ).casefold()
    return without_marks.replace("đ", "d")


class GuideService:
    def __init__(self, registry: DestinationRegistry) -> None:
        self._registry = registry
        # Per-instance (per-request) POI index: list_pois() re-parses YAML, so it is loaded
        # once per destination instead of once per guide document.
        self._poi_rows: dict[str, dict[str, dict[str, object]]] = {}

    async def list_entries(
        self,
        destination_id: str,
        *,
        language: GuideLanguage,
        query: str | None,
        category: str | None,
        kind: GuideKind | None,
        limit: int,
        cursor: str | None,
    ) -> GuideListResponse:
        documents = self._documents(destination_id)
        groups = self._group_documents(documents)
        offset = self._parse_cursor(cursor)
        normalized_query = _normalize(query) if query else None
        candidates: list[GuideEntrySummary] = []

        for group in groups.values():
            document = group.get(language)
            if document is None:
                continue
            summary = self._summary(destination_id, document, group)
            if kind is not None and summary.kind != kind:
                continue
            if category is not None and _normalize(summary.category or "") != _normalize(category):
                continue
            if normalized_query is not None and not self._matches_query(normalized_query, summary):
                continue
            candidates.append(summary)

        candidates.sort(key=lambda item: item.doc_id)
        page = candidates[offset : offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(candidates) else None
        return GuideListResponse(
            destination_id=destination_id,
            items=page,
            next_cursor=next_cursor,
        )

    async def get_entry(
        self,
        destination_id: str,
        doc_id: str,
        *,
        language: GuideLanguage,
    ) -> GuideEntryDetail:
        documents = self._documents(destination_id)
        groups = self._group_documents(documents)
        base_id = _LANGUAGE_SUFFIX.sub("", doc_id)
        group = groups.get(base_id)
        if group is None:
            raise HTTPException(404, "Guide entry not found")
        document = group.get(language)
        if document is None:
            raise HTTPException(404, "Guide entry is unavailable in the requested language")
        sections = [
            GuideSection(heading=heading, content=content)
            for heading, content in document_sections(document)
        ]
        if not sections:
            raise HTTPException(503, "Guide content is unavailable")
        metadata = document.metadata
        poi = self._poi(destination_id, metadata.get("poi_id"))
        return GuideEntryDetail(
            doc_id=str(metadata["doc_id"]),
            destination_id=destination_id,
            kind="poi" if poi is not None else "topic",
            poi_id=poi.poi_id if poi is not None else None,
            title=str(metadata["title"]),
            language=language,
            available_languages=sorted(group.keys()),
            sections=sections,
            sources=[self._source(metadata)],
            poi=poi,
            images=self._images(poi),
        )

    def _documents(self, destination_id: str) -> list[Document]:
        try:
            self._registry.get(destination_id)
            result = load_corpus(self._registry)
        except (OSError, ValueError, yaml.YAMLError):
            raise HTTPException(503, "Guide catalog is unavailable") from None
        return [
            document
            for document in result.documents
            if document.metadata.get("destination_id") == destination_id
        ]

    @staticmethod
    def _parse_cursor(cursor: str | None) -> int:
        if cursor is None:
            return 0
        try:
            value = int(cursor)
        except ValueError:
            raise HTTPException(422, "Invalid guide cursor") from None
        if value < 0:
            raise HTTPException(422, "Invalid guide cursor")
        return value

    @staticmethod
    def _group_documents(documents: list[Document]) -> dict[str, dict[GuideLanguage, Document]]:
        groups: dict[str, dict[GuideLanguage, Document]] = {}
        for document in documents:
            metadata = document.metadata
            language = metadata.get("lang")
            doc_id = metadata.get("doc_id")
            if language not in {"vi", "en"} or not isinstance(doc_id, str):
                continue
            base_id = _LANGUAGE_SUFFIX.sub("", doc_id)
            groups.setdefault(base_id, {})[cast(GuideLanguage, language)] = document
        return groups

    def _summary(
        self,
        destination_id: str,
        document: Document,
        group: dict[GuideLanguage, Document],
    ) -> GuideEntrySummary:
        metadata = document.metadata
        poi = self._poi(destination_id, metadata.get("poi_id"))
        return GuideEntrySummary(
            doc_id=str(metadata["doc_id"]),
            destination_id=destination_id,
            kind="poi" if poi is not None else "topic",
            poi_id=poi.poi_id if poi is not None else None,
            title=str(metadata["title"]),
            excerpt=self._excerpt(document.page_content),
            language=metadata["lang"],
            available_languages=sorted(group.keys()),
            category=poi.category if poi is not None else None,
            tags=list(poi.tags) if poi is not None else [],
            primary_image=poi.primary_image if poi is not None else None,
            source=self._source(metadata),
        )

    @staticmethod
    def _excerpt(content: str) -> str:
        compact = " ".join(content.split())
        return compact[:497] + "..." if len(compact) > 500 else compact

    def _matches_query(self, normalized_query: str, summary: GuideEntrySummary) -> bool:
        values = [summary.title, summary.category or "", *summary.tags]
        if summary.poi_id is not None:
            poi = self._poi(summary.destination_id, summary.poi_id)
            if poi is not None:
                values.extend([poi.name_vi, poi.name_en])
        return any(normalized_query in _normalize(value) for value in values)

    @staticmethod
    def _source(metadata: dict[str, object]) -> GuideSource:
        retrieved_at = metadata.get("retrieved_at")
        try:
            retrieved = date.fromisoformat(str(retrieved_at))
        except ValueError:
            raise HTTPException(503, "Guide source metadata is unavailable") from None
        return GuideSource(
            source_id=str(metadata["source_id"]),
            url=str(metadata["source_url"]),
            license=str(metadata["license"]) if metadata.get("license") is not None else None,
            license_url=(
                str(metadata["license_url"]) if metadata.get("license_url") is not None else None
            ),
            retrieved_at=retrieved,
        )

    def _poi(self, destination_id: str, poi_id: object) -> DestinationPoiSummary | None:
        if poi_id is None:
            return None
        if not isinstance(poi_id, str) or not poi_id.startswith(f"{destination_id}:poi:"):
            raise HTTPException(503, "Guide POI metadata is unavailable")
        try:
            raw = self._poi_rows_for(destination_id).get(poi_id)
        except (OSError, ValueError, yaml.YAMLError):
            raise HTTPException(503, "Guide POI metadata is unavailable") from None
        if raw is None:
            raise HTTPException(503, "Guide POI metadata is unavailable")
        summary = DestinationPoiSummary.model_validate(raw)
        return summary.model_copy(
            update={"primary_image": self._primary_image(summary) or summary.primary_image}
        )

    def _poi_rows_for(self, destination_id: str) -> dict[str, dict[str, object]]:
        rows = self._poi_rows.get(destination_id)
        if rows is None:
            rows = {
                str(item["poi_id"]): item
                for item in self._registry.list_pois(destination_id)
                if isinstance(item.get("poi_id"), str)
            }
            self._poi_rows[destination_id] = rows
        return rows

    @staticmethod
    def _primary_image(poi: DestinationPoiSummary) -> DestinationPoiImageSummary | None:
        image: DestinationPoiImage | None = next(
            (item for item in poi.images if item.is_primary), None
        )
        if image is None:
            return None
        source = next((item for item in poi.source_urls if item.source_id == image.source_id), None)
        if source is None:
            return None
        if source.status != "approved" or source.license is None:
            return DestinationPoiImageSummary(
                source_url=source.url,
                license=source.license,
                image_status="unverified",
            )
        return DestinationPoiImageSummary(
            image_url=image.url,
            source_url=source.url,
            license=source.license,
            image_status="verified",
        )

    def _images(self, poi: DestinationPoiSummary | None) -> list[DestinationPoiImageSummary]:
        if poi is None:
            return []
        images: list[DestinationPoiImageSummary] = []
        for image in poi.images:
            source = next(
                (item for item in poi.source_urls if item.source_id == image.source_id), None
            )
            if source is None:
                continue
            verified = source.status == "approved" and source.license is not None
            images.append(
                DestinationPoiImageSummary(
                    image_url=image.url if verified else None,
                    source_url=source.url,
                    license=source.license,
                    image_status="verified" if verified else "unverified",
                )
            )
        return images
