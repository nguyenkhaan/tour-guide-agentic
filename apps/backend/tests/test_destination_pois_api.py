import copy
import operator
import shutil
import tempfile
import unittest
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, Grouping, UnaryExpression

from src.app import app
from src.db import get_db
from src.models import PoiImageModel, PoiImageStatus
from src.modules.guide.destination_router import get_destination_registry
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.shared.destination_dto import (
    DestinationBounds,
    DestinationPoiCatalogResponse,
    DestinationPoiImageSummary,
    DestinationPoiSummary,
)


class _InMemoryScalarResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self) -> Any | None:
        if len(self._rows) > 1:
            raise AssertionError(f"Expected at most 1 row, got {len(self._rows)}")
        return self._rows[0] if self._rows else None

    def __iter__(self) -> Any:
        return iter(self._rows)


class _InMemoryExecuteResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self) -> _InMemoryScalarResult:
        return _InMemoryScalarResult(self._rows)

    def scalar_one_or_none(self) -> Any | None:
        return _InMemoryScalarResult(self._rows).scalar_one_or_none()

    def all(self) -> list[tuple[Any]]:
        return [(row,) for row in self._rows]


class _InMemoryPoiImageSession:
    """In-memory AsyncSession double that evaluates SQLAlchemy Select ASTs on PoiImageModel."""

    def __init__(self, rows: list[PoiImageModel] | None = None) -> None:
        self.rows: list[PoiImageModel] = list(rows or [])
        self.executed_statements: list[Any] = []

    @staticmethod
    def _col_to_attr_map() -> dict[str, str]:
        mapper = inspect(PoiImageModel)
        return {col.name: prop.key for prop in mapper.column_attrs for col in prop.columns}

    @staticmethod
    def _extract_rhs_value(node: Any) -> Any:
        if hasattr(node, "value"):
            val = node.value
            if isinstance(val, PoiImageStatus):
                return val.value
            return val
        if node.__class__.__name__ == "Null":
            return None
        if node.__class__.__name__ == "True_":
            return True
        if node.__class__.__name__ == "False_":
            return False
        return node

    @classmethod
    def _eval_expr(cls, expr: Any, row: PoiImageModel, col_to_attr: dict[str, str]) -> bool:
        if expr is None:
            return True
        if isinstance(expr, Grouping):
            return cls._eval_expr(expr.element, row, col_to_attr)
        if isinstance(expr, BooleanClauseList):
            results = [cls._eval_expr(clause, row, col_to_attr) for clause in expr.clauses]
            if expr.operator is sql_operators.and_:
                return all(results)
            if expr.operator is sql_operators.or_:
                return any(results)
            raise AssertionError(f"Unsupported BooleanClauseList operator: {expr.operator}")
        if isinstance(expr, UnaryExpression):
            if expr.operator is sql_operators.inv:
                return not cls._eval_expr(expr.element, row, col_to_attr)
            raise AssertionError(f"Unsupported UnaryExpression operator: {expr.operator}")
        if isinstance(expr, BinaryExpression):
            col_name = expr.left.name
            attr_name = col_to_attr[col_name]
            lhs_val = getattr(row, attr_name)
            if isinstance(lhs_val, PoiImageStatus):
                lhs_val = lhs_val.value
            rhs_val = cls._extract_rhs_value(expr.right)
            op = expr.operator
            if op is operator.eq or op is sql_operators.eq:
                return bool(lhs_val == rhs_val)
            if op is operator.ne or op is sql_operators.ne:
                return bool(lhs_val != rhs_val)
            if op is sql_operators.is_:
                return lhs_val is rhs_val
            if op is sql_operators.is_not:
                return lhs_val is not rhs_val
            if op is sql_operators.in_op:
                normalized_rhs = [v.value if isinstance(v, PoiImageStatus) else v for v in rhs_val]
                return lhs_val in normalized_rhs
            raise AssertionError(f"Unsupported BinaryExpression operator: {op}")
        if hasattr(expr, "name") and expr.name in col_to_attr:
            return bool(getattr(row, col_to_attr[expr.name]))
        raise AssertionError(f"Unsupported SQLAlchemy expression: {type(expr)}")

    async def execute(self, statement: Any) -> _InMemoryExecuteResult:
        self.executed_statements.append(statement)
        col_to_attr = self._col_to_attr_map()

        matched = [copy.deepcopy(row) for row in self.rows]
        for criteria in getattr(statement, "_where_criteria", ()):
            matched = [row for row in matched if self._eval_expr(criteria, row, col_to_attr)]

        order_clauses = list(getattr(statement, "_order_by_clauses", ()))
        for clause in reversed(order_clauses):
            if isinstance(clause, UnaryExpression):
                attr_name = col_to_attr[clause.element.name]
                reverse = getattr(clause.modifier, "__name__", "") == "desc_op"
            else:
                attr_name = col_to_attr[clause.name]
                reverse = False
            matched.sort(
                key=lambda r, attr=attr_name: (getattr(r, attr) is None, getattr(r, attr)),
                reverse=reverse,
            )

        return _InMemoryExecuteResult(matched)


def _has_destination_eq_filter(expr: Any, expected_destination_id: str) -> bool:
    if expr is None:
        return False
    if isinstance(expr, Grouping):
        return _has_destination_eq_filter(expr.element, expected_destination_id)
    if isinstance(expr, BooleanClauseList) and expr.operator is sql_operators.and_:
        return any(_has_destination_eq_filter(c, expected_destination_id) for c in expr.clauses)
    if isinstance(expr, BinaryExpression):
        if (
            getattr(expr.left, "name", None) == "destination_id"
            and (expr.operator is operator.eq or expr.operator is sql_operators.eq)
            and getattr(expr.right, "value", None) == expected_destination_id
        ):
            return True
    return False


def _make_poi_image_row(
    *,
    destination_id: str,
    poi_id: str,
    image_status: str = PoiImageStatus.VERIFIED.value,
    image_url: str | None = "https://upload.wikimedia.org/wikipedia/commons/example.jpg",
    object_key: str | None = None,
    caption_vi: str | None = "Ảnh địa điểm",
    caption_en: str | None = "POI photo",
    source_url: str | None = "https://commons.wikimedia.org/wiki/File:Example.jpg",
    license_name: str | None = "CC BY-SA 4.0",
    attribution: str | None = "Wikimedia contributor",
    verified_at: datetime | None = datetime(2026, 11, 13, 10, 0, tzinfo=UTC),
    is_primary: bool = True,
    display_order: int = 0,
    poi_image_id: UUID | None = None,
) -> PoiImageModel:
    now = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
    return PoiImageModel(
        poi_image_id=poi_image_id or uuid4(),
        destination_id=destination_id,
        poi_id=poi_id,
        image_url=image_url,
        object_key=object_key,
        caption_vi=caption_vi,
        caption_en=caption_en,
        source_url=source_url,
        license=license_name,
        attribution=attribution,
        image_status=image_status,
        verified_at=verified_at,
        is_primary=is_primary,
        display_order=display_order,
        created_at=now,
        updated_at=now,
    )


def _unavailable_db(error: Exception) -> Callable[[], AsyncIterator[AsyncSession]]:
    async def _raise_db() -> AsyncIterator[AsyncSession]:
        raise error
        yield  # pragma: no cover

    return _raise_db


class DestinationPoiDtoTests(unittest.TestCase):
    def test_poi_image_summary_defaults_to_unverified_and_rejects_unknown_status(self) -> None:
        summary = DestinationPoiImageSummary()
        self.assertIsNone(summary.poi_image_id)
        self.assertIsNone(summary.image_url)
        self.assertIsNone(summary.source_url)
        self.assertIsNone(summary.license)
        self.assertIsNone(summary.verified_at)
        self.assertEqual(summary.image_status, "unverified")

        with self.assertRaises(ValidationError):
            DestinationPoiImageSummary.model_validate({"image_status": "fabricated"})

    def test_destination_poi_summary_and_catalog_response_contracts(self) -> None:
        bounds = DestinationBounds(north=12.1, south=11.65, east=108.55, west=108.2)
        poi = DestinationPoiSummary(
            poi_id="da-lat:poi:001",
            destination_id="da-lat",
            name_vi="Thác Datanla",
            name_en="Datanla Waterfall",
            category="sightseeing",
            lat=11.9028,
            lon=108.4489,
            source_urls=[
                {
                    "source_id": "src:da-lat:poi:001:source",
                    "url": "https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
                    "license": "CC BY-SA 4.0",
                    "status": "approved",
                }
            ],
            source_url="https://vi.wikipedia.org/wiki/Th%C3%A1c_Datanla",
            license="CC BY-SA 4.0",
            verified_at="2026-11-01",
        )
        self.assertEqual(poi.opening_hours_status, "unverified")
        self.assertEqual(poi.price_status, "unverified")
        self.assertEqual(poi.tags, [])
        self.assertIsNone(poi.primary_image)

        catalog = DestinationPoiCatalogResponse(
            destination_id="da-lat",
            bounds=bounds,
            items=[poi],
        )
        self.assertEqual(catalog.destination_id, "da-lat")
        self.assertEqual(len(catalog.items), 1)

    def test_destination_poi_summary_hotel_fields_and_isolated_boundary_rejections(self) -> None:
        base_payload: dict[str, Any] = {
            "poi_id": "da-lat:poi:026",
            "destination_id": "da-lat",
            "name_vi": "Ana Mandara Villas",
            "name_en": "Ana Mandara Villas Dalat",
            "category": "accommodation",
            "lat": 11.9467,
            "lon": 108.4239,
            "source_urls": [
                {
                    "source_id": "src:da-lat:poi:026:tripcom",
                    "url": "https://vn.trip.com/hotels/dalat-hotel-detail-993590/",
                    "license": "All Rights Reserved (Proprietary)",
                },
                {
                    "source_id": "src:da-lat:tripcom:hotels-star5",
                    "url": "https://vn.trip.com/hotels/star5/city/vn/dalat.html",
                    "license": "All Rights Reserved (Proprietary)",
                },
            ],
            "star_rating": 5,
            "star_rating_source_id": "src:da-lat:tripcom:hotels-star5",
            "star_rating_status": "unverified",
            "price_tier": "upscale",
            "price_tier_source_id": "src:da-lat:poi:026:tripcom",
            "check_in_time": "14:00",
            "check_out_time": "12:00",
            "reception_hours": "24/7",
            "verified_at": "2026-11-20",
        }
        valid_hotel = DestinationPoiSummary.model_validate(base_payload)
        self.assertEqual(valid_hotel.star_rating, 5)
        self.assertEqual(valid_hotel.star_rating_status, "unverified")
        self.assertEqual(valid_hotel.price_tier, "upscale")

        # Single-fault isolated boundary & source-link rejections
        invalid_overrides: tuple[dict[str, Any], ...] = (
            {"star_rating": 0},
            {"star_rating": 6},
            {"star_rating": "5"},
            {"star_rating": True},
            {"star_rating_status": "official"},
            {"price_tier": "super-luxury"},
            {"star_rating_source_id": "src:da-lat:missing"},
            {"price_tier_source_id": "src:da-lat:missing"},
        )
        for override in invalid_overrides:
            with self.subTest(override=override):
                payload = {**base_payload, **override}
                with self.assertRaises(ValidationError):
                    DestinationPoiSummary.model_validate(payload)


class DestinationRegistryListPoisTests(unittest.TestCase):
    def test_reviewed_hotel_front_desks_are_published_as_24_7(self) -> None:
        registry = DestinationRegistry()
        reviewed = {
            *(f"da-lat:poi:{index:03d}" for index in range(27, 41)),
            *(
                f"nha-trang:poi:{index:03d}"
                for index in (26, 27, 30, 31, 32, 33, 34, 36, 37, 38, 39, 40)
            ),
        }
        inventory = {
            item["source_id"]: item
            for item in yaml.safe_load(
                (REPOSITORY_ROOT / "data/sources/inventory.yaml").read_text(encoding="utf-8")
            )["sources"]
        }
        for destination_id in ("da-lat", "nha-trang"):
            for hotel in registry.list_pois(destination_id):
                if hotel["poi_id"] not in reviewed:
                    continue
                reviewed.remove(hotel["poi_id"])
                self.assertEqual(hotel["opening_hours"], "24/7", hotel["poi_id"])
                self.assertEqual(hotel["reception_hours"], "24/7", hotel["poi_id"])
                self.assertEqual(hotel["opening_hours_status"], "verified", hotel["poi_id"])
                source = inventory[hotel["source_urls"][0]["source_id"]]
                self.assertEqual(source["status"], "approved")
                self.assertEqual(source["reviewer"], "nhanhoaitran")
                self.assertEqual(source["collector"], "minhthan")
                self.assertTrue(
                    {"opening_hours", "reception_hours"} <= set(source["extracted_fields"])
                )
        self.assertFalse(reviewed, f"Missing reviewed hotels: {reviewed}")

    def test_unresolved_nha_trang_hours_remain_unverified(self) -> None:
        unresolved = {
            f"nha-trang:poi:{index:03d}" for index in (8, 11, 13, 14, 15, 16, 17, 19, 24, 42)
        }
        for poi in DestinationRegistry().list_pois("nha-trang"):
            if poi["poi_id"] not in unresolved:
                continue
            unresolved.remove(poi["poi_id"])
            self.assertIsNone(poi["opening_hours"], poi["poi_id"])
            self.assertEqual(poi["opening_hours_status"], "unverified", poi["poi_id"])
        self.assertFalse(unresolved, f"Missing POIs: {unresolved}")

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "data"
        shutil.copytree(REPOSITORY_ROOT / "data", self.root)

    def test_list_pois_returns_42_validated_pois_per_enabled_destination(self) -> None:
        registry = DestinationRegistry(self.root)
        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                pois = registry.list_pois(destination_id)
                self.assertEqual(len(pois), 42)
                poi_ids = [str(poi["poi_id"]) for poi in pois]
                self.assertEqual(len(set(poi_ids)), 42)
                retained_new_ids = {
                    "da-lat": {"da-lat:poi:041", "da-lat:poi:042"},
                    "nha-trang": {"nha-trang:poi:041", "nha-trang:poi:042"},
                }
                self.assertEqual(
                    {poi_id for poi_id in poi_ids if int(poi_id.rsplit(":", 1)[1]) >= 41},
                    retained_new_ids[destination_id],
                )

                non_hotels = [p for p in pois if p["category"] != "accommodation"]
                hotels = [p for p in pois if p["category"] == "accommodation"]
                self.assertEqual(len(non_hotels), 27)
                self.assertEqual(len(hotels), 15)
                self.assertEqual(
                    {p["poi_id"] for p in hotels},
                    {f"{destination_id}:poi:{i:03d}" for i in range(26, 41)},
                )
                self.assertEqual(
                    {p.get("price_tier") for p in hotels},
                    {"budget", "midrange", "upscale", "luxury"},
                )

                for poi in non_hotels:
                    self.assertIsNone(poi.get("check_in_time"))
                    self.assertIsNone(poi.get("check_out_time"))

                for hotel in hotels:
                    self.assertTrue(hotel.get("check_in_time"))
                    self.assertTrue(hotel.get("check_out_time"))
                    self.assertEqual(hotel.get("reception_hours"), "24/7")
                    self.assertEqual(hotel.get("opening_hours"), "24/7")
                    self.assertEqual(
                        hotel.get("price_status"),
                        "verified" if hotel["poi_id"] == "nha-trang:poi:029" else "unverified",
                    )
                    self.assertEqual(hotel.get("opening_hours_status"), "verified")
                    self.assertEqual(hotel.get("star_rating_status"), "unverified")

                for poi in pois:
                    self.assertEqual(poi["destination_id"], destination_id)
                    self.assertTrue(str(poi["poi_id"]).startswith(f"{destination_id}:"))
                    self.assertIn("lat", poi)
                    self.assertIn("lon", poi)
                    self.assertIn("category", poi)
                    self.assertIn("source_url", poi)
                    self.assertIn("license", poi)
                    self.assertIn("verified_at", poi)

    def test_list_pois_rejects_duplicate_poi_id_across_pois_and_hotel_files(self) -> None:
        hotel_path = self.root / "destinations/da-lat/hotel-pois.yaml"
        doc = yaml.safe_load(hotel_path.read_text(encoding="utf-8"))
        doc["pois"][0]["poi_id"] = "da-lat:poi:001"
        hotel_path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")

        registry = DestinationRegistry(self.root)
        with self.assertRaises(ValueError):
            registry.list_pois("da-lat")

    def test_list_pois_rejects_cross_destination_poi_in_hotel_file(self) -> None:
        hotel_path = self.root / "destinations/da-lat/hotel-pois.yaml"
        doc = yaml.safe_load(hotel_path.read_text(encoding="utf-8"))
        doc["pois"][0]["destination_id"] = "nha-trang"
        hotel_path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")

        registry = DestinationRegistry(self.root)
        with self.assertRaises(ValueError):
            registry.list_pois("da-lat")

    def test_manifest_fails_closed_when_declared_hotel_poi_path_is_missing(self) -> None:
        manifest_path = self.root / "destinations/da-lat/manifest.yaml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest["hotel_poi_path"] = "missing-hotel-pois.yaml"
        manifest_path.write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")

        with self.assertRaises(ValueError):
            registry = DestinationRegistry(self.root)
            registry.list_pois("da-lat")

    def test_registry_accepts_new_poi_shape(self) -> None:
        registry = DestinationRegistry(self.root)

        poi = next(
            item
            for item in registry.list_pois("nha-trang")
            if item["poi_id"] == "nha-trang:poi:003"
        )

        self.assertEqual(
            poi["source_urls"][0]["source_id"], "src:nha-trang:poi:003:official-hours-prices"
        )
        self.assertEqual(poi["ticket_prices"][0]["min_height_cm"], 140)
        self.assertEqual(poi["ticket_prices"][1]["max_height_cm_exclusive"], 140)
        self.assertEqual(poi["ticket_prices"][0]["traveler_group"], "adult")
        self.assertEqual(poi["ticket_price_vnd"], 1_050_000)

    def test_registry_exposes_verified_all_traveler_fare(self) -> None:
        registry = DestinationRegistry(self.root)

        poi = next(
            item for item in registry.list_pois("da-lat") if item["poi_id"] == "da-lat:poi:002"
        )

        self.assertEqual(poi["ticket_prices"][0]["traveler_group"], "all")
        self.assertEqual(poi["ticket_price_vnd"], 0)
        self.assertEqual(poi["price_status"], "verified")

    def test_registry_resolves_source_license_from_inventory(self) -> None:
        registry = DestinationRegistry(self.root)

        poi = next(
            item for item in registry.list_pois("da-lat") if item["poi_id"] == "da-lat:poi:001"
        )

        self.assertEqual(
            poi["license"], "Không xác nhận giấy phép mở; chỉ dùng để đối chiếu dữ kiện công khai."
        )

    def test_list_pois_rejects_unknown_or_disabled_destination(self) -> None:
        manifest_path = self.root / "destinations/da-lat/manifest.yaml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest["enabled"] = False
        manifest_path.write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")

        registry = DestinationRegistry(self.root)
        with self.assertRaises(ValueError):
            registry.list_pois("da-lat")
        with self.assertRaises(ValueError):
            registry.list_pois("hue")

    def test_list_pois_fails_closed_on_cross_destination_poi_contamination(self) -> None:
        pois_path = self.root / "destinations/da-lat/pois.yaml"
        doc = yaml.safe_load(pois_path.read_text(encoding="utf-8"))
        doc["pois"][0]["destination_id"] = "nha-trang"
        pois_path.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")

        with self.assertRaises(ValueError):
            registry = DestinationRegistry(self.root)
            registry.list_pois("da-lat")


class DestinationPoisApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "data"
        shutil.copytree(REPOSITORY_ROOT / "data", self.root)
        self.registry = DestinationRegistry(self.root)
        self.client = TestClient(app)
        self.addCleanup(app.dependency_overrides.clear)

    def _override_session(self, session: _InMemoryPoiImageSession) -> None:
        async def _get_fake_db() -> AsyncIterator[Any]:
            yield session

        app.dependency_overrides[get_destination_registry] = lambda: self.registry
        app.dependency_overrides[get_db] = _get_fake_db

    def test_catalog_endpoint_returns_42_pois_with_hotel_metadata_and_source_safe_images(
        self,
    ) -> None:
        session = _InMemoryPoiImageSession([])
        self._override_session(session)

        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                response = self.client.get(f"/api/destinations/{destination_id}/pois")
                self.assertEqual(response.status_code, 200)
                catalog = DestinationPoiCatalogResponse.model_validate(response.json())
                self.assertEqual(catalog.destination_id, destination_id)
                self.assertEqual(len(catalog.items), 42)
                self.assertEqual(len({item.poi_id for item in catalog.items}), 42)

                hotels = [item for item in catalog.items if item.category == "accommodation"]
                non_hotels = [item for item in catalog.items if item.category != "accommodation"]
                self.assertEqual(len(hotels), 15)
                self.assertEqual(len(non_hotels), 27)
                self.assertEqual(
                    {item.price_tier for item in hotels},
                    {"budget", "midrange", "upscale", "luxury"},
                )
                for item in non_hotels:
                    self.assertIsNone(item.check_in_time)
                    self.assertIsNone(item.check_out_time)
                for hotel in hotels:
                    self.assertIsNotNone(hotel.check_in_time)
                    self.assertIsNotNone(hotel.check_out_time)
                    self.assertEqual(hotel.reception_hours, "24/7")
                    self.assertEqual(hotel.opening_hours, "24/7")
                    self.assertEqual(hotel.star_rating_status, "unverified")
                    self.assertEqual(
                        hotel.price_status,
                        "verified" if hotel.poi_id == "nha-trang:poi:029" else "unverified",
                    )
                    self.assertEqual(hotel.opening_hours_status, "verified")

                for item in catalog.items:
                    self.assertEqual(item.destination_id, destination_id)
                    if item.primary_image is not None:
                        if item.primary_image.image_status == "verified":
                            self.assertIsNotNone(item.primary_image.image_url)
                        else:
                            self.assertIsNone(item.primary_image.image_url)

    def test_null_license_image_url_is_not_exposed(self) -> None:
        poi_path = self.root / "destinations" / "nha-trang" / "pois.yaml"
        document = yaml.safe_load(poi_path.read_text(encoding="utf-8"))
        source = next(
            item
            for item in document["pois"][0]["source_urls"]
            if item["source_id"].endswith(":image1")
        )
        source["license"] = None
        poi_path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
        self.registry = DestinationRegistry(self.root)
        self._override_session(_InMemoryPoiImageSession([]))

        response = self.client.get("/api/destinations/nha-trang/pois")

        self.assertEqual(response.status_code, 200)
        poi = next(
            item for item in response.json()["items"] if item["poi_id"] == "nha-trang:poi:001"
        )
        self.assertEqual(poi["primary_image"]["image_status"], "unverified")
        self.assertIsNone(poi["primary_image"]["image_url"])

    def test_catalog_endpoint_serves_verified_primary_image_and_never_surfaces_unverified_urls(
        self,
    ) -> None:
        verified_id = uuid4()
        primary_pref_id = uuid4()
        secondary_id = uuid4()
        verified_at = datetime(2026, 11, 13, 9, 30, tzinfo=UTC)

        rows = [
            _make_poi_image_row(
                poi_image_id=verified_id,
                destination_id="da-lat",
                poi_id="da-lat:poi:001",
                image_status=PoiImageStatus.VERIFIED.value,
                image_url="https://upload.wikimedia.org/wikipedia/commons/e/e1/Datanla.jpg",
                caption_vi="Thác Datanla",
                caption_en="Datanla Waterfall",
                source_url="https://commons.wikimedia.org/wiki/File:Datanla.jpg",
                license_name="CC BY-SA 4.0",
                attribution="Wikimedia Author",
                verified_at=verified_at,
                is_primary=True,
                display_order=0,
            ),
            # Unverified row must never appear as verified or expose an unverified URL
            _make_poi_image_row(
                destination_id="da-lat",
                poi_id="da-lat:poi:002",
                image_status=PoiImageStatus.UNVERIFIED.value,
                image_url="https://unverified.example.invalid/station.jpg",
                source_url=None,
                license_name=None,
                verified_at=None,
                is_primary=True,
                display_order=0,
            ),
            # Unavailable row must not appear as verified
            _make_poi_image_row(
                destination_id="da-lat",
                poi_id="da-lat:poi:003",
                image_status=PoiImageStatus.UNAVAILABLE.value,
                image_url=None,
                source_url=None,
                license_name=None,
                verified_at=None,
                is_primary=True,
                display_order=0,
            ),
            # Secondary vs primary verified rows: primary must win
            _make_poi_image_row(
                poi_image_id=secondary_id,
                destination_id="da-lat",
                poi_id="da-lat:poi:004",
                image_status=PoiImageStatus.VERIFIED.value,
                image_url="https://commons.wikimedia.org/secondary.jpg",
                source_url="https://commons.wikimedia.org/wiki/File:Secondary.jpg",
                license_name="CC BY-SA 4.0",
                verified_at=verified_at,
                is_primary=False,
                display_order=1,
            ),
            _make_poi_image_row(
                poi_image_id=primary_pref_id,
                destination_id="da-lat",
                poi_id="da-lat:poi:004",
                image_status=PoiImageStatus.VERIFIED.value,
                image_url="https://commons.wikimedia.org/primary.jpg",
                source_url="https://commons.wikimedia.org/wiki/File:Primary.jpg",
                license_name="CC BY-SA 4.0",
                verified_at=verified_at,
                is_primary=True,
                display_order=0,
            ),
        ]
        session = _InMemoryPoiImageSession(rows)
        self._override_session(session)

        response = self.client.get("/api/destinations/da-lat/pois")
        self.assertEqual(response.status_code, 200)
        catalog = DestinationPoiCatalogResponse.model_validate(response.json())
        by_id = {item.poi_id: item for item in catalog.items}

        poi_001 = by_id["da-lat:poi:001"]
        self.assertIsNotNone(poi_001.primary_image)
        assert poi_001.primary_image is not None
        self.assertEqual(poi_001.primary_image.poi_image_id, verified_id)
        self.assertEqual(poi_001.primary_image.image_status, "verified")
        self.assertEqual(
            poi_001.primary_image.image_url,
            "https://upload.wikimedia.org/wikipedia/commons/e/e1/Datanla.jpg",
        )
        self.assertEqual(
            poi_001.primary_image.source_url,
            "https://commons.wikimedia.org/wiki/File:Datanla.jpg",
        )
        self.assertEqual(poi_001.primary_image.license, "CC BY-SA 4.0")
        self.assertEqual(poi_001.primary_image.attribution, "Wikimedia Author")
        self.assertEqual(poi_001.primary_image.caption_vi, "Thác Datanla")
        self.assertEqual(poi_001.primary_image.caption_en, "Datanla Waterfall")
        self.assertEqual(poi_001.primary_image.verified_at, verified_at)

        for non_verified_id in ("da-lat:poi:002", "da-lat:poi:003"):
            item = by_id[non_verified_id]
            if item.primary_image is not None:
                self.assertNotEqual(
                    item.primary_image.image_url,
                    "https://upload.wikimedia.org/wikipedia/commons/e/e1/Datanla.jpg",
                )

        poi_004 = by_id["da-lat:poi:004"]
        self.assertIsNotNone(poi_004.primary_image)
        assert poi_004.primary_image is not None
        self.assertEqual(poi_004.primary_image.poi_image_id, primary_pref_id)
        self.assertEqual(
            poi_004.primary_image.image_url,
            "https://commons.wikimedia.org/primary.jpg",
        )

    def test_destination_isolation_filters_query_and_never_leaks_other_destination_images(
        self,
    ) -> None:
        nt_image_id = uuid4()
        rows = [
            _make_poi_image_row(
                poi_image_id=nt_image_id,
                destination_id="nha-trang",
                poi_id="nha-trang:poi:001",
                image_url="https://commons.wikimedia.org/ponagar.jpg",
            ),
            # Cross-destination poison row: destination_id='nha-trang' with poi_id='da-lat:poi:005'
            _make_poi_image_row(
                destination_id="nha-trang",
                poi_id="da-lat:poi:005",
                image_url="https://commons.wikimedia.org/leaked.jpg",
            ),
        ]
        session = _InMemoryPoiImageSession(rows)
        self._override_session(session)

        response = self.client.get("/api/destinations/da-lat/pois")
        self.assertEqual(response.status_code, 200)
        catalog = DestinationPoiCatalogResponse.model_validate(response.json())
        self.assertTrue(all(item.destination_id == "da-lat" for item in catalog.items))
        by_id = {item.poi_id: item for item in catalog.items}
        self.assertNotIn("nha-trang:poi:001", by_id)

        poi_005 = by_id["da-lat:poi:005"]
        if poi_005.primary_image is not None:
            self.assertNotEqual(
                poi_005.primary_image.image_url,
                "https://commons.wikimedia.org/leaked.jpg",
            )

        self.assertGreaterEqual(len(session.executed_statements), 1)
        stmt = session.executed_statements[-1]
        self.assertTrue(
            any(
                _has_destination_eq_filter(criteria, "da-lat")
                for criteria in getattr(stmt, "_where_criteria", ())
            ),
            "SQL query against poi_images must filter by destination_id == 'da-lat'",
        )

    def test_unknown_disabled_and_invalid_destination_return_error_envelope(self) -> None:
        session = _InMemoryPoiImageSession([])
        self._override_session(session)

        unknown_resp = self.client.get("/api/destinations/hue/pois")
        self.assertEqual(unknown_resp.status_code, 404)
        unknown_body = unknown_resp.json()
        self.assertEqual(unknown_body["path"], "/api/destinations/hue/pois")
        self.assertIn("timestamp", unknown_body)
        self.assertTrue(unknown_body["detail"])

        invalid_resp = self.client.get("/api/destinations/INVALID_SLUG!/pois")
        self.assertIn(invalid_resp.status_code, (404, 422))
        invalid_body = invalid_resp.json()
        self.assertEqual(invalid_body["path"], "/api/destinations/INVALID_SLUG!/pois")
        self.assertIn("timestamp", invalid_body)
        self.assertTrue(invalid_body["detail"])

        # Disabled destination must also return 404 in ErrorEnvelope
        manifest_path = self.root / "destinations/da-lat/manifest.yaml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest["enabled"] = False
        manifest_path.write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")
        self.registry = DestinationRegistry(self.root)

        disabled_resp = self.client.get("/api/destinations/da-lat/pois")
        self.assertEqual(disabled_resp.status_code, 404)
        disabled_body = disabled_resp.json()
        self.assertEqual(disabled_body["path"], "/api/destinations/da-lat/pois")
        self.assertIn("timestamp", disabled_body)
        self.assertTrue(disabled_body["detail"])

    def test_unavailable_db_or_registry_returns_503_without_leaking_internals(self) -> None:
        app.dependency_overrides[get_destination_registry] = lambda: self.registry
        app.dependency_overrides[get_db] = _unavailable_db(
            OperationalError("SELECT 1", {}, Exception("internal-db-secret"))
        )
        db_resp = self.client.get("/api/destinations/da-lat/pois")
        self.assertEqual(db_resp.status_code, 503)
        db_body = db_resp.json()
        self.assertEqual(db_body["path"], "/api/destinations/da-lat/pois")
        self.assertIn("timestamp", db_body)
        self.assertTrue(db_body["detail"])
        self.assertNotIn("internal-db-secret", db_resp.text)

        app.dependency_overrides.clear()
        with patch(
            "src.modules.guide.destination_router.DestinationRegistry",
            side_effect=yaml.YAMLError("private-registry-secret"),
        ):
            reg_resp = self.client.get("/api/destinations/da-lat/pois")
        self.assertEqual(reg_resp.status_code, 503)
        reg_body = reg_resp.json()
        self.assertEqual(reg_body["path"], "/api/destinations/da-lat/pois")
        self.assertIn("timestamp", reg_body)
        self.assertNotIn("private-registry-secret", reg_resp.text)

    def test_openapi_documents_destination_pois_endpoint_and_error_envelopes(self) -> None:
        schema = self.client.get("/openapi.json").json()
        path_key = "/api/destinations/{destination_id}/pois"
        self.assertIn(path_key, schema["paths"])
        operation = schema["paths"][path_key]["get"]

        resp_200 = operation["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(resp_200["$ref"], "#/components/schemas/DestinationPoiCatalogResponse")

        for status_code in ("404", "503"):
            with self.subTest(status_code=status_code):
                self.assertIn(status_code, operation["responses"])
                err_schema = operation["responses"][status_code]["content"]["application/json"][
                    "schema"
                ]
                self.assertEqual(err_schema["$ref"], "#/components/schemas/ErrorEnvelope")

        poi_schema = schema["components"]["schemas"]["DestinationPoiSummary"]["properties"]
        for field_name in (
            "star_rating",
            "star_rating_source_id",
            "star_rating_status",
            "price_tier",
            "price_tier_source_id",
        ):
            self.assertIn(field_name, poi_schema)

    def test_get_destination_restrictions_returns_active_geometries_per_destination(self) -> None:
        for destination_id in ("da-lat", "nha-trang"):
            response = self.client.get(f"/api/destinations/{destination_id}/restrictions")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["destination_id"], destination_id)
            items = payload["items"]
            self.assertGreaterEqual(len(items), 5)
            self.assertTrue(all(item["destination_id"] == destination_id for item in items))
            self.assertTrue(all(item["status"] == "active" for item in items))
            geometry_types = {item["geometry_type"] for item in items}
            self.assertIn("circle", geometry_types)
            self.assertIn("polygon", geometry_types)
            for item in items:
                if item["geometry_type"] == "circle":
                    self.assertIsNotNone(item["center"])
                    self.assertGreater(item["radius_meters"], 0)
                else:
                    self.assertIsInstance(item["polygon"], list)
                    self.assertGreaterEqual(len(item["polygon"]), 3)

        missing = self.client.get("/api/destinations/unknown-city/restrictions")
        self.assertEqual(missing.status_code, 404)


if __name__ == "__main__":
    unittest.main()
