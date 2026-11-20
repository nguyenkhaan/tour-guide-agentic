"""Offline UC-07 contract checks; all content and identities are synthetic."""

import unittest
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from src.agentic.memory.contract import MemoryKind as InternalMemoryKind
from src.shared.memory_dto import (
    ConfirmMemoryProposalRequest,
    CreateMemoryRequest,
    MemoryItemResponse,
    MemoryKind,
    MemoryPageResponse,
    MemoryProposalResponse,
    UpdateMemoryRequest,
)

NOW = datetime(2026, 11, 19, 10, tzinfo=UTC)


def content(kind: str = "pace") -> dict[str, Any]:
    values: dict[str, dict[str, Any]] = {
        "pace": {"preferred_pace": "relaxed", "max_walking_km_per_day": 4},
        "food_preference": {"preference": "dislike", "cuisine_or_dish": "synthetic dish"},
        "dietary_allergy": {"item": "synthetic-allergen", "label_vi": "Synthetic allergy"},
        "mobility": {"note": "Synthetic accessibility request", "requires_step_free_access": True},
        "visited_poi": {"poi_id": "da-lat:poi:001", "visited_date": "2026-11-18"},
        "general_note": {"note": "Synthetic explicitly confirmed preference"},
    }
    return {
        "kind": kind,
        "scope": "destination" if kind == "visited_poi" else "global",
        "destination_id": "da-lat" if kind == "visited_poi" else None,
        "sensitivity": "sensitive" if kind in ("dietary_allergy", "mobility") else "normal",
        "value": values[kind],
        "source": "Synthetic explicit user statement",
    }


def item(kind: str = "pace") -> dict[str, Any]:
    sensitive = kind in ("dietary_allergy", "mobility")
    return {
        **content(kind),
        "memory_id": uuid4(),
        "created_at": NOW,
        "updated_at": NOW,
        "consent_at": NOW if sensitive else None,
        "expires_at": NOW + timedelta(days=30 if sensitive else 90),
    }


class MemoryRequestDtoTests(unittest.TestCase):
    def test_all_six_kinds_round_trip_to_the_documented_value_shape(self) -> None:
        for kind in (
            "pace",
            "food_preference",
            "dietary_allergy",
            "mobility",
            "visited_poi",
            "general_note",
        ):
            with self.subTest(kind=kind):
                raw = content(kind)
                request = CreateMemoryRequest.model_validate(
                    {**raw, "consent_to_sensitive_storage": raw["sensitivity"] == "sensitive"}
                )
                dumped = request.model_dump(mode="json")
                for key, value in raw["value"].items():
                    self.assertEqual(dumped["value"][key], value)
                self.assertNotIn("user_id", dumped)
        self.assertIs(InternalMemoryKind, MemoryKind)

    def test_owner_and_server_timestamps_cannot_be_supplied_by_client(self) -> None:
        for field, value in {
            "user_id": "synthetic-other-user",
            "memory_id": str(uuid4()),
            "consent_at": NOW.isoformat(),
            "created_at": NOW.isoformat(),
            "updated_at": NOW.isoformat(),
            "expires_at": NOW.isoformat(),
        }.items():
            with self.subTest(field=field), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate({**content(), field: value})

    def test_scope_and_destination_must_agree(self) -> None:
        for changes in (
            {"scope": "global", "destination_id": "da-lat"},
            {"scope": "destination", "destination_id": None},
            {"scope": "destination", "destination_id": "Invalid Destination"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate({**content(), **changes})

    def test_visited_poi_cannot_be_global_or_cross_destination(self) -> None:
        for changes in (
            {"scope": "global", "destination_id": None},
            {"destination_id": "nha-trang"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate({**content("visited_poi"), **changes})

    def test_sensitive_kinds_cannot_be_downgraded_or_saved_without_explicit_consent(self) -> None:
        for kind in ("dietary_allergy", "mobility"):
            for changes in ({}, {"sensitivity": "normal"}, {"consent_to_sensitive_storage": False}):
                with self.subTest(kind=kind, changes=changes), self.assertRaises(ValidationError):
                    CreateMemoryRequest.model_validate({**content(kind), **changes})
        # The flag alone does not make unclassified free text safe; the service must classify it.
        with self.assertRaises(ValidationError):
            CreateMemoryRequest.model_validate(
                {
                    **content("dietary_allergy"),
                    "sensitivity": "normal",
                    "consent_to_sensitive_storage": True,
                }
            )

    def test_consent_is_strict_boolean(self) -> None:
        for value in (1, "true", "false", None):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate(
                    {**content(), "consent_to_sensitive_storage": value}
                )

    def test_unknown_or_mismatched_value_fields_are_rejected(self) -> None:
        for changes in (
            {"kind": "unknown"},
            {"value": {"note": "Synthetic wrong shape"}},
            {"value": {"preferred_pace": "relaxed", "user_id": "synthetic-user"}},
            {"value": {"preferred_pace": "relaxed", "lat": 0, "lon": 0}},
            {"value": {"preferred_pace": "relaxed", "max_walking_km_per_day": float("nan")}},
            {"value": {"preferred_pace": "relaxed", "max_walking_km_per_day": True}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate({**content(), **changes})

    def test_blank_source_and_embedded_coordinates_are_rejected(self) -> None:
        synthetic_coordinate_pair = "0.000001, 0.000002"
        for changes in (
            {"source": "   "},
            {"source": f"Synthetic coordinates: {synthetic_coordinate_pair}"},
            {"value": {"note": f"Synthetic coordinates: {synthetic_coordinate_pair}"}},
            {"value": {"note": "Synthetic latitude=0.000001"}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                CreateMemoryRequest.model_validate({**content("general_note"), **changes})

    def test_update_is_full_replacement_and_requires_aware_concurrency_timestamp(self) -> None:
        request = UpdateMemoryRequest.model_validate({**content(), "expected_updated_at": NOW})
        self.assertEqual(request.expected_updated_at, NOW)
        for changes in (
            content(),
            {"expected_updated_at": NOW},
            {**content(), "expected_updated_at": NOW.replace(tzinfo=None)},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                UpdateMemoryRequest.model_validate(changes)

    def test_confirmation_cannot_change_server_bound_content_or_identity(self) -> None:
        self.assertFalse(ConfirmMemoryProposalRequest().consent_to_sensitive_storage)
        for field, value in {
            "source": "Synthetic substituted source",
            "user_id": "synthetic-other-user",
            "value": content()["value"],
            "destination_id": "nha-trang",
            "consent_at": NOW.isoformat(),
        }.items():
            with self.subTest(field=field), self.assertRaises(ValidationError):
                ConfirmMemoryProposalRequest.model_validate({field: value})

    def test_replacing_a_conflict_requires_both_identity_and_concurrency_timestamp(self) -> None:
        memory_id = uuid4()
        request = ConfirmMemoryProposalRequest(replace_memory_id=memory_id, expected_updated_at=NOW)
        self.assertEqual(request.replace_memory_id, memory_id)
        for raw in ({"replace_memory_id": memory_id}, {"expected_updated_at": NOW}):
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                ConfirmMemoryProposalRequest.model_validate(raw)


class MemoryResponseDtoTests(unittest.TestCase):
    def test_response_serialization_preserves_server_metadata_without_owner(self) -> None:
        response = MemoryItemResponse.model_validate(item())
        self.assertNotIn("user_id", response.model_dump(mode="json"))
        self.assertEqual(response.expires_at - response.updated_at, timedelta(days=90))
        with self.assertRaises(ValidationError):
            MemoryItemResponse.model_validate({**item(), "user_id": "synthetic-user"})

    def test_retention_is_bounded_by_update_for_normal_and_consent_for_sensitive(self) -> None:
        MemoryItemResponse.model_validate(item("dietary_allergy"))
        for raw in (
            {**item(), "expires_at": NOW + timedelta(days=91)},
            {**item("dietary_allergy"), "expires_at": NOW + timedelta(days=31)},
            {**item("dietary_allergy"), "consent_at": None},
            {**item("dietary_allergy"), "consent_at": NOW + timedelta(seconds=1)},
            {**item(), "created_at": NOW + timedelta(seconds=1)},
            {**item(), "expires_at": NOW},
            {**item(), "updated_at": NOW.replace(tzinfo=None)},
        ):
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                MemoryItemResponse.model_validate(raw)
        # Editing after consent does not silently move the sensitive retention anchor.
        with self.assertRaises(ValidationError):
            MemoryItemResponse.model_validate(
                {
                    **item("dietary_allergy"),
                    "updated_at": NOW + timedelta(days=2),
                    "expires_at": NOW + timedelta(days=32),
                }
            )

    def test_pending_sensitive_proposal_is_valid_without_fabricated_consent(self) -> None:
        raw = {
            **content("dietary_allergy"),
            "proposal_id": uuid4(),
            "created_at": NOW,
            "retention_days": 30,
            "proposed_expires_at": NOW + timedelta(days=30),
            "confirmation_expires_at": NOW + timedelta(minutes=15),
            "requires_sensitive_consent": True,
        }
        proposal = MemoryProposalResponse.model_validate(raw)
        self.assertNotIn("consent_at", proposal.model_dump())
        self.assertNotIn("memory_id", proposal.model_dump())
        for changes in (
            {"retention_days": 90},
            {"requires_sensitive_consent": False},
            {"proposed_expires_at": NOW + timedelta(days=90)},
            {"consent_at": NOW},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                MemoryProposalResponse.model_validate({**raw, **changes})

    def test_pages_support_empty_and_paginated_results(self) -> None:
        self.assertEqual(MemoryPageResponse().items, ())
        page = MemoryPageResponse(
            items=(MemoryItemResponse.model_validate(item()),),
            next_cursor="synthetic-cursor",
            has_more=True,
        )
        self.assertEqual(len(page.items), 1)
        for raw in ({"has_more": True}, {"next_cursor": "synthetic-cursor"}):
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                MemoryPageResponse.model_validate(raw)

    def test_json_schema_excludes_owner_and_client_managed_timestamps(self) -> None:
        for model in (
            CreateMemoryRequest,
            UpdateMemoryRequest,
            ConfirmMemoryProposalRequest,
            MemoryItemResponse,
            MemoryPageResponse,
            MemoryProposalResponse,
        ):
            with self.subTest(model=model.__name__):
                schema = model.model_json_schema()
                self.assertIs(schema["additionalProperties"], False)
                for definition in (schema, *schema.get("$defs", {}).values()):
                    self.assertNotIn("user_id", definition.get("properties", {}))
                    if definition.get("type") == "object":
                        self.assertIs(definition["additionalProperties"], False)
        properties = CreateMemoryRequest.model_json_schema()["properties"]
        self.assertFalse(
            {"consent_at", "created_at", "updated_at", "expires_at"} & properties.keys()
        )


if __name__ == "__main__":
    unittest.main()
