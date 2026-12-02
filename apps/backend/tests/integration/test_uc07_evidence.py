"""Run the UC-07 fixtures through FastAPI and the isolated PostgreSQL schema."""

import json
import os
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select, update

from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import PlanningFacts
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning_review.contract import PlanningReviewResult
from src.app import app
from src.models.memory_items import MemoryItemModel
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_memory_dtos import content
from tests.test_planner_graph import _Travel, _Weather
from tests.test_planner_memory_context import DAY, _poi, _profile, _validation

EVALS = Path(__file__).resolve().parents[4] / "evals"
POSTGRES_EVIDENCE_FILE = "uc07-memory-postgres.json"
PLANNING_MODULE = "src.modules.trip.trip_planning_service"
COORDINATE_KEYS = {"lat", "latitude", "lon", "lng", "longitude", "coordinates"}
COORDINATES = re.compile(
    r"\b(?:lat(?:itude)?|lon(?:gitude)?|lng)\s*[:=]\s*[+-]?\d{1,3}\.\d{4,}"
    r"|(?<![\w.])[+-]?\d{1,2}\.\d{4,}\s*(?:[,;]|%2c|\s)\s*[+-]?\d{1,3}\.\d{4,}(?![\w.])",
    re.IGNORECASE,
)


def has_coordinates(value: object) -> bool:
    if isinstance(value, dict):
        return any(
            (str(key).casefold() in COORDINATE_KEYS and item is not None) or has_coordinates(item)
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        return any(has_coordinates(item) for item in value)
    return isinstance(value, str) and bool(COORDINATES.search(value))


class _RankedCandidateModel:
    """Exercise the planner's public model input with a reproducible choice."""

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        async def invoke(messages: Any) -> Output:
            payload = json.loads(messages[-1].content)
            end = "09:00" if payload["trip"]["pace"] == "relaxed" else "10:00"
            return schema.model_validate(
                {
                    "days": [
                        {
                            "day_number": 1,
                            "stops": [
                                {
                                    "poi_id": payload["candidates"][0]["poi_id"],
                                    "start_time": "08:00",
                                    "end_time": end,
                                }
                            ],
                        }
                    ]
                }
            )

        return RunnableLambda(invoke)


def _runtime(*, context, trace_sink, **kwargs):
    return AgentRuntime(
        context=context,
        model=_RankedCandidateModel(),
        trace=TraceRecorder(context, trace_sink),
        model_provider="fake",
        model_name="synthetic",
    )


def _planner(runtime, **kwargs):
    destination = runtime.context.destination_id
    registry = DestinationRegistry()
    skills = SkillRegistry()
    tools = AgentToolRegistry(
        registry,
        PoiSearchTool(registry),
        cast(WeatherForecastTool, _Weather()),
        travel=cast(TravelTimeTool, _Travel()),
    )
    facts = PlanningFacts(
        candidates=tuple(
            _poi(number, *tags).model_copy(
                update={"destination_id": destination, "poi_id": f"{destination}:poi:{number:03}"}
            )
            for number, tags in ((1, ()), (2, ("vegetarian",)))
        ),
        weather_status={DAY: "unavailable"},
        skill_version=skills.load("itinerary-planning").version,
    )
    agent = build_planner_agent(runtime, tools, skills, registry)
    agent.plan = partial(agent.plan, facts=facts)
    return agent


def _review(runtime, adapter):
    async def coordinate(draft):
        return PlanningReviewResult(
            draft=draft.model_dump(exclude={"trip_profile"}),
            validation=_validation(),
            review_rounds_completed=0,
            review_complete=False,
            requires_user_attention=True,
            unresolved_high_findings=False,
        )

    return SimpleNamespace(coordinate=coordinate)


class UC07EvidenceTests(IsolatedSupabaseIntegrationTestCase):
    async def test_memory_across_trips_destinations_and_owners(self) -> None:
        assert self.test_sessionmaker is not None
        owner, other = f"uc07-a-{uuid4().hex}", f"uc07-b-{uuid4().hex}"
        await self.create_test_users(owner, other)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        other_headers = {"Authorization": f"Bearer {self.create_test_jwt(other)}"}
        fixtures = json.loads(
            (EVALS / "fixtures" / POSTGRES_EVIDENCE_FILE).read_text(encoding="utf-8")
        )
        results: dict[str, dict[str, Any]] = {}
        memory_payloads = select(MemoryItemModel.value, MemoryItemModel.source)
        scanned_memories: list[tuple[object, object]] = []

        with (
            TestClient(app) as client,
            patch(f"{PLANNING_MODULE}.create_agent_runtime", side_effect=_runtime),
            patch(f"{PLANNING_MODULE}.create_planner_agent", side_effect=_planner),
            patch(f"{PLANNING_MODULE}.create_planning_review_agent", side_effect=_review),
            patch(
                "src.agentic.workflows.planning.nodes.validate_draft.ItineraryValidator",
                side_effect=lambda **kwargs: ItineraryValidator(),
            ),
        ):

            def create_memory(body):
                response = client.post(
                    "/api/memory", json=body, headers={**headers, "Idempotency-Key": str(uuid4())}
                )
                self.assertEqual(response.status_code, 201, response.text)
                return response.json()["memory_id"]

            saved_ids: list[str] = []
            for fixture in fixtures:
                stage = fixture["stage"]
                if stage == "saved" and not saved_ids:
                    saved_ids = [
                        create_memory(content()),
                        create_memory(
                            {
                                **content("food_preference"),
                                "value": {"preference": "like", "cuisine_or_dish": "vegetarian"},
                            }
                        ),
                        create_memory(content("visited_poi")),
                    ]
                if stage == "deleted":
                    async with self.test_sessionmaker() as session:
                        for value, source in (await session.execute(memory_payloads)).all():
                            scanned_memories.append((value, source))
                    for memory_id in saved_ids:
                        path = f"/api/memory/{memory_id}"
                        self.assertEqual(client.delete(path, headers=headers).status_code, 204)
                        self.assertEqual(client.get(path, headers=headers).status_code, 404)
                if stage == "expired":
                    memory_id = create_memory(content())
                    async with self.test_sessionmaker() as session:
                        await session.execute(
                            update(MemoryItemModel)
                            .where(
                                MemoryItemModel.user_id == owner,
                                MemoryItemModel.memory_id == UUID(memory_id),
                            )
                            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
                        )
                        await session.commit()
                    self.assertEqual(
                        client.get(f"/api/memory/{memory_id}", headers=headers).status_code, 404
                    )

                destination = fixture["destination_id"]
                trip_id = uuid4()
                foreign = stage == "other_owner"
                if foreign:
                    path = f"/api/memory/{saved_ids[0]}"
                    original = client.get(path, headers=headers).json()
                    self.assertEqual(client.get(path, headers=other_headers).status_code, 404)
                    self.assertEqual(
                        client.get("/api/memory", headers=other_headers).json()["items"], []
                    )
                    update_as_other = client.put(
                        path,
                        headers={**other_headers, "Idempotency-Key": str(uuid4())},
                        json={
                            **content(),
                            "expected_updated_at": original["updated_at"],
                            "value": {"preferred_pace": "packed"},
                        },
                    )
                    self.assertEqual(update_as_other.status_code, 404)
                    self.assertEqual(client.delete(path, headers=other_headers).status_code, 404)
                    self.assertEqual(client.get(path, headers=headers).json(), original)
                async with self.test_sessionmaker() as session:
                    session.add(
                        TripStateModel(
                            trip_id=trip_id,
                            user_id=other if foreign else owner,
                            destination_id=destination,
                            status="draft",
                            version=1,
                            state_json={
                                "profile": _profile(
                                    destination_id=destination, pace=fixture.get("pace")
                                ).model_dump(mode="json")
                            },
                            expires_at=datetime.now(UTC) + timedelta(days=1),
                        )
                    )
                    await session.commit()
                response = client.post(
                    f"/api/trips/{trip_id}/itinerary",
                    headers=other_headers if foreign else headers,
                    json={"expected_version": 1},
                )
                self.assertEqual(response.status_code, 200, response.text)
                plan = response.json()
                self.assertNotEqual(plan["validation"]["status"], "invalid")
                slots = plan["itinerary"]["days"][0]["slots"]
                self.assertTrue(all(slot["destination_id"] == destination for slot in slots))
                results[fixture["case_id"]] = {
                    **plan["memory_context"],
                    "run_id": plan["run_id"],
                    "trip_id": str(trip_id),
                    "destination_id": destination,
                    "first_poi": slots[0]["poi_id"],
                    "activity_minutes": plan["validation"]["summary"]["total_activity_minutes"][
                        "1"
                    ],
                }

            # Construct a synthetic pair at runtime so exact coordinates never enter the fixture.
            pair = ", ".join(f"{value / 100000:.5f}" for value in (1123456, 10765432))
            self.assertTrue(has_coordinates({"nested": [{"position": pair}]}))
            self.assertTrue(has_coordinates({"lat": 1123456 / 100000}))
            location = client.post(
                "/api/memory",
                json={**content("general_note"), "value": {"note": pair}},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(location.status_code, 422)

        gold = json.loads((EVALS / "gold" / POSTGRES_EVIDENCE_FILE).read_text(encoding="utf-8"))
        self.assertEqual(set(results), set(gold))
        correct: Counter[str] = Counter()
        eligible: Counter[str] = Counter()
        for fixture in fixtures:
            case = fixture["case_id"]
            actual = results[case]
            for key, expected in gold[case]["assertions"].items():
                self.assertEqual(actual[key], expected, f"{case}: {key}")
            for preference in gold[case].get("preferences", []):
                eligible[fixture["destination_id"]] += 1
                correct[fixture["destination_id"]] += all(
                    actual[key] == expected for key, expected in preference.items()
                )
        self.assertEqual(set(eligible), {"da-lat", "nha-trang"})
        for destination, total in eligible.items():
            self.assertGreaterEqual(correct[destination] / total, 0.8, destination)

        async with self.test_sessionmaker() as session:
            for value, source in (await session.execute(memory_payloads)).all():
                scanned_memories.append((value, source))
            traces = (
                await session.scalars(
                    select(TraceEventModel).order_by(
                        TraceEventModel.created_at, TraceEventModel.event_id
                    )
                )
            ).all()
        self.assertEqual(len(scanned_memories), 4)
        self.assertTrue(traces)
        self.assertEqual(sum(has_coordinates(row) for row in scanned_memories), 0)
        self.assertEqual(sum(has_coordinates(row.payload) for row in traces), 0)

        sample = []
        for case in ("uc07-second-trip", "uc07-other-destination"):
            run = results[case]
            events = [row for row in traces if row.run_id == run["run_id"]]
            self.assertTrue({"model_call", "validator_run"} <= {row.event_type for row in events})
            self.assertTrue(any(row.node == "persist_itinerary" for row in events))
            for row in events:
                self.assertEqual(str(row.trip_id), run["trip_id"])
                self.assertEqual(row.destination_id, run["destination_id"])
                sample.append(
                    {
                        "case_id": case,
                        "synthetic": True,
                        "created_at": row.created_at.isoformat(),
                        "run_id": row.run_id,
                        "destination_id": row.destination_id,
                        "node": row.node,
                        "event_type": row.event_type,
                        "payload": {
                            key: row.payload[key]
                            for key in ("status", "duration_ms", "schema_version")
                            if key in row.payload
                        },
                    }
                )
        self.assertFalse(has_coordinates(sample))
        target = os.environ.get("UC07_EVIDENCE_DIR")
        if target:
            directory = Path(target)
            directory.mkdir(parents=True, exist_ok=True)
            report = {
                "cases": len(fixtures),
                "by_destination": {
                    dest: {"correct": correct[dest], "eligible": total}
                    for dest, total in eligible.items()
                },
                "memory_rows_scanned": len(scanned_memories),
                "trace_rows_scanned": len(traces),
            }
            (directory / "uc07-metrics.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            (directory / "UC-07-memory.jsonl").write_text(
                "".join(json.dumps(event) + "\n" for event in sample), encoding="utf-8"
            )
