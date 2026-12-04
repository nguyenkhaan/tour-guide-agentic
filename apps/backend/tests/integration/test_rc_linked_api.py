"""RC-07/08/09: linked ASGI HTTP and isolated PostgreSQL regression tests.

Controlled intake/planner/reviewer model outputs and unavailable external HTTP/RAG
providers; real workflows, validators, persistence, authorization and HTTP routes.
These tests do not measure live provider quality.
"""

import json
import os
from contextlib import asynccontextmanager
from datetime import date, time, timedelta
from unittest.mock import patch
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.retrieve_knowledge.contract import (
    KnowledgeFilters,
    KnowledgeHit,
    RetrieveKnowledgeArguments,
    RetrieveKnowledgeOutput,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import (
    CitationVerdict,
    NarrationClaim,
    NarrationDraft,
    NarrationGraph,
)
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.app import app
from src.modules.auth.auth_service import decode_access_token
from src.services.destination_registry import DestinationRegistry
from src.services.rag_corpus import load_corpus, split_document
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from src.shared.trip_profile_dto import LodgingPreference
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.integration.test_trip_profile_api import extraction_for, fake_runtime
from tests.test_incident_service import planner
from tests.test_memory_dtos import content
from tests.test_narration import FakeModel
from tests.test_planner_graph import _draft, _stop


class ControlledPlanningModel:
    def __init__(self, destination_id: str) -> None:
        self.destination_id = destination_id
        self.reviewers: set[str] = set()

    def structured(self, schema):
        async def invoke(messages):
            if schema is PlannerDraft:
                parsed = PlannerDraft(
                    days=[
                        PlannerDraftDay(
                            day_number=1,
                            stops=[
                                PlannerDraftStop(
                                    poi_id=f"{self.destination_id}:poi:001",
                                    start_time=time(9),
                                    end_time=time(10, 30),
                                )
                            ],
                        )
                    ]
                )
            elif issubclass(schema, ReviewReportResponse):
                reviewer = next(
                    name
                    for name in REVIEWER_NAMES
                    if f"Your role is {name}" in str(messages[0].content)
                )
                self.reviewers.add(reviewer)
                facts = json.loads(str(messages[1].content))["verified_facts"]
                findings = [
                    {
                        "slot_ref": item["slot_ref"],
                        "rule": item["rule"],
                        "severity": "high" if item["high"] else "medium",
                        "message": "Controlled model reports required evidence finding.",
                        "suggestion": "Check the relevant evidence before confirming.",
                    }
                    for item in facts.get("required_fact_findings", [])
                ]
                travel = facts.get("required_travel_findings", {})
                findings.extend(
                    {
                        "slot_ref": ref,
                        "rule": travel["rule"],
                        "severity": "medium",
                        "message": "Travel evidence unavailable.",
                        "suggestion": "Verify travel duration.",
                    }
                    for ref in travel.get("slot_refs", [])
                )
                parsed = ReviewReportResponse.model_validate(
                    {
                        "reviewer": reviewer,
                        "verdict": "request_changes" if findings else "approve",
                        "findings": findings,
                    }
                )
            else:
                raise AssertionError(f"Unexpected structured model schema: {schema}")
            return {"raw": AIMessage(content=""), "parsed": parsed, "parsing_error": None}

        return RunnableLambda(invoke)

    def runtime(self, *, context, session, trace_sink, purpose="default"):
        return AgentRuntime(
            context=context,
            model=self,
            trace=TraceRecorder(context, trace_sink),
            model_provider="controlled-test-provider",
            model_name="scripted-planner-reviewers",
        )


async def unavailable_provider(_self, _method, _url, *, source, **_kwargs):
    raise ToolError("unavailable", source)


class LinkedReleaseApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.owner = f"rc-a-{uuid4().hex}"
        self.other = f"rc-b-{uuid4().hex}"
        self.tokens = {}
        await self.create_test_users(self.owner, self.other)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def request(self, method, path, user, status=200, *, write_key=False, **kwargs):
        token = self.tokens.get(user) or self.create_test_jwt(user)
        headers = {"Authorization": f"Bearer {token}"}
        if write_key:
            headers["Idempotency-Key"] = str(uuid4())
        response = await self.client.request(method, path, headers=headers, **kwargs)
        self.assertEqual(response.status_code, status, f"{method} {path}: {response.text}")
        if status == 204:
            return None
        body = response.json()
        if status >= 400:
            self.assertTrue({"path", "timestamp", "detail"} <= body.keys())
        return body

    async def create_profile(self, user, destination):
        day = date.today() + timedelta(days=30)
        extraction = extraction_for("plan", destination).model_copy(
            update={
                "start_date": day,
                "end_date": day,
                "transport": "car",
                "lodging": LodgingPreference(mode="none"),
                "preferred_poi_ids": [f"{destination}:poi:001"],
            }
        )
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(extraction),
        ):
            profile = await self.request(
                "POST",
                "/api/trips",
                user,
                201,
                json={"destination_id": destination, "request_text": "Synthetic one-day trip"},
            )
        self.assertEqual(profile["destination_id"], destination)
        self.assertEqual(profile["profile"]["route"], "plan")
        self.assertEqual(profile["profile"]["destination_id"], destination)
        return profile

    async def traces(self, path, user, run_id):
        items = []
        params = {"run_id": run_id, "limit": 50}
        while True:
            page = await self.request("GET", f"{path}/traces", user, params=params)
            items.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                break
            self.assertNotEqual(cursor, params.get("cursor"))
            params["cursor"] = cursor
        self.assertTrue(all(item["run_id"] == run_id for item in items))
        for item in items:
            self.assertTrue({"payload", "user_id", "state_json"}.isdisjoint(item))
        return items

    async def plan_and_review(self, user, profile):
        destination = profile["destination_id"]
        path = f"/api/trips/{profile['trip_id']}"
        model = ControlledPlanningModel(destination)
        with (
            patch(
                "src.modules.trip.trip_planning_service.create_agent_runtime",
                side_effect=model.runtime,
            ),
            patch.object(ProviderHttpClient, "request", unavailable_provider),
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}),
        ):
            plan = await self.request(
                "POST",
                f"{path}/itinerary",
                user,
                json={"expected_version": profile["version"]},
            )
        self.assertEqual(plan["trip_id"], profile["trip_id"])
        self.assertEqual(plan["destination_id"], destination)
        self.assertEqual(plan["version"], profile["version"] + 1)
        self.assertEqual(plan["status"], "draft")
        self.assertIn(plan["validation_status"], ("valid", "warning"))
        self.assertTrue(plan["review_complete"])
        self.assertIn(plan["review_round"], (1, 2))
        self.assertEqual(model.reviewers, set(REVIEWER_NAMES))
        itinerary = plan["itinerary"]
        self.assertEqual(itinerary["destination_id"], destination)
        slots = [slot for day in itinerary["days"] for slot in day["slots"]]
        self.assertTrue(slots)
        self.assertTrue(all(slot["destination_id"] == destination for slot in slots))
        self.assertTrue(all(slot["poi_id"].startswith(f"{destination}:") for slot in slots))
        reviews = await self.request("GET", f"{path}/reviews", user)
        self.assertEqual(reviews["trip_id"], profile["trip_id"])
        self.assertEqual(reviews["destination_id"], destination)
        self.assertEqual(reviews["version"], plan["version"])
        self.assertEqual(reviews["review_round"], plan["review_round"])
        self.assertEqual(reviews["completion_status"], "complete")
        self.assertEqual(reviews["missing_reviewers"], [])
        self.assertCountEqual([report["reviewer"] for report in reviews["reports"]], REVIEWER_NAMES)
        self.assertEqual(reviews["has_high_findings"], plan["has_high_findings"])
        detail = await self.request("GET", path, user)
        self.assertEqual(detail["version"], plan["version"])
        self.assertEqual(detail["itinerary"], itinerary)
        self.assertTrue({"state_json", "user_id"}.isdisjoint(detail))
        events = await self.traces(path, user, plan["run_id"])
        self.assertTrue(events)
        self.assertTrue(any(event["event_type"] == "review_finding" for event in events))
        return plan

    async def test_rc07_rc08_two_city_linked_workflows_and_destination_switch(self):
        first = await self.create_profile(self.owner, "da-lat")
        first_plan = await self.plan_and_review(self.owner, first)
        path = f"/api/trips/{first['trip_id']}"
        await self.request(
            "PATCH",
            f"{path}/profile",
            self.owner,
            404,
            json={
                "destination_id": "nha-trang",
                "expected_version": first_plan["version"],
                "request_text": "Switch to Nha Trang",
            },
        )
        second = await self.create_profile(self.owner, "nha-trang")
        self.assertNotEqual(first["trip_id"], second["trip_id"])
        second_plan = await self.plan_and_review(self.owner, second)
        self.assertNotEqual(first_plan["run_id"], second_plan["run_id"])
        original = await self.request("GET", path, self.owner)
        self.assertEqual(original["destination_id"], "da-lat")
        self.assertEqual(original["version"], first_plan["version"])
        self.assertEqual(original["itinerary"], first_plan["itinerary"])
        self.assertEqual(await self.traces(path, self.owner, second_plan["run_id"]), [])
        for trip in (first, second):
            page = await self.request(
                "GET",
                "/api/trips",
                self.owner,
                params={"destination_id": trip["destination_id"]},
            )
            self.assertEqual([item["trip_id"] for item in page["items"]], [trip["trip_id"]])

    async def narrate_journey(self, user, profile, language):
        city = profile["destination_id"]
        registry = DestinationRegistry()
        corpus = load_corpus(registry)
        sample = next(
            chunk
            for document in corpus.documents
            if document.metadata["destination_id"] == city and document.metadata["lang"] == language
            for chunk in split_document(document)
        )
        hit = KnowledgeHit.model_validate(
            {
                **{
                    key: value
                    for key, value in sample.metadata.items()
                    if key in KnowledgeHit.model_fields
                },
                "text": sample.page_content,
                "collection_version": "controlled-rc",
                "score": 0.9,
            }
        )
        model = FakeModel(
            [
                NarrationDraft(
                    language=language,
                    answer=[NarrationClaim(text=hit.text[:180], chunk_ids=[hit.chunk_id])],
                    insufficient_evidence=False,
                ),
                CitationVerdict(supported=[True]),
            ]
        )

        def runtime(*, context, session, trace_sink):
            return AgentRuntime(
                context, model, TraceRecorder(context, trace_sink), "test", "controlled-rc"
            )

        @asynccontextmanager
        async def graph(runtime, destinations):
            async def retrieve(query, poi_id=None):
                return RetrieveKnowledgeOutput(
                    filters=KnowledgeFilters(destination_id=city, poi_id=poi_id),
                    status="ok",
                    retryable=False,
                    hits=(hit,),
                )

            tool = StructuredTool.from_function(
                coroutine=retrieve,
                name="retrieve_knowledge",
                description="Controlled corpus retrieval",
                args_schema=RetrieveKnowledgeArguments,
            )
            yield NarrationGraph(runtime, tool, destinations)

        session = await self.request(
            "POST", f"/api/trips/{profile['trip_id']}/assistant/sessions", user, 201, json={}
        )
        with (
            patch(
                "src.modules.narration.narration_service.create_agent_runtime", side_effect=runtime
            ),
            patch("src.modules.narration.narration_service.narration_graph", graph),
        ):
            narration = await self.request(
                "POST",
                "/api/narration",
                user,
                json={
                    "agent_session_id": session["agent_session_id"],
                    "destination_id": city,
                    "poi_id": hit.poi_id,
                    "question": "Tell me about this place"
                    if language == "en"
                    else "Giới thiệu địa điểm này",
                    "language": language,
                    "intent": "knowledge",
                },
            )
        self.assertEqual(narration["status"], "completed")
        self.assertEqual(narration["language"], language)
        self.assertEqual(narration["citations"][0]["chunk_id"], hit.chunk_id)
        self.assertEqual(narration["destination_id"], city)
        return narration

    async def test_rc08_six_use_cases_on_one_registered_user_both_cities(self):
        registered = await self.client.post(
            "/api/auth/register",
            json={
                "email": f"journey-{uuid4().hex}@example.test",
                "password": "synthetic-password-123",
            },
        )
        self.assertEqual(registered.status_code, 201)
        credential = registered.json()["access_token"]
        user = decode_access_token(credential).user_id
        self.tokens[user] = credential
        previous = None
        for city in ("da-lat", "nha-trang"):
            with self.subTest(destination=city):
                profile = await self.create_profile(user, city)
                plan = await self.plan_and_review(user, profile)
                for language in ("vi", "en"):
                    await self.narrate_journey(user, profile, language)

                def runtime(**kwargs):
                    return planner(
                        kwargs["context"],
                        _draft([_stop(f"{city}:poi:002", (9, 0), (10, 30))]),
                        kwargs["trace_sink"],
                    )

                path = f"/api/trips/{profile['trip_id']}"
                with (
                    patch(
                        "src.modules.trip.incident_service.create_agent_runtime",
                        side_effect=runtime,
                    ),
                    patch(
                        "src.modules.trip.incident_service.create_planner_agent",
                        side_effect=lambda agent: agent,
                    ),
                ):
                    pending = await self.request(
                        "POST",
                        f"{path}/incident/report",
                        user,
                        json={
                            "expected_version": plan["version"],
                            "incident_type": "poi_closed",
                            "affected_slot_ids": [
                                plan["itinerary"]["days"][0]["slots"][0]["slot_id"]
                            ],
                        },
                    )
                self.assertEqual(pending["status"], "awaiting_user")
                self.assertEqual(
                    await self.request("POST", f"{path}/incident/resume", user), pending
                )
                chosen = await self.request(
                    "POST",
                    f"{path}/incident/choose",
                    user,
                    json={
                        "decision_id": pending["decision_id"],
                        "option_id": pending["options"][0]["option_id"],
                        "expected_version": pending["state_version"],
                    },
                )
                self.assertEqual(chosen["itinerary"], pending["options"][0]["itinerary"])
                before = await self.request(
                    "GET", "/api/memory", user, params={"destination_id": city}
                )
                proposed = await self.request(
                    "POST",
                    "/api/memory/proposals",
                    user,
                    json={
                        "statement": "Tôi thích lịch trình nhẹ nhàng",
                        "scope": "destination",
                        "trip_id": profile["trip_id"],
                    },
                )
                self.assertEqual(proposed["status"], "proposed")
                self.assertEqual(
                    await self.request("GET", "/api/memory", user, params={"destination_id": city}),
                    before,
                )
                proposal = proposed["proposals"][0]
                saved = await self.request(
                    "POST",
                    f"/api/memory/proposals/{proposal['proposal_id']}/confirm",
                    user,
                    201,
                    json={"consent_to_sensitive_storage": False},
                )
                self.assertEqual(saved["destination_id"], city)
                next_trip = await self.create_profile(user, city)
                next_plan = await self.plan_and_review(user, next_trip)
                self.assertGreater(next_plan["memory_context"]["applied_memory_count"], 0)
                self.assertNotEqual(next_trip["trip_id"], profile["trip_id"])
                self.assertEqual(
                    (await self.request("GET", path, user))["version"], chosen["version"]
                )
                if previous:
                    original = await self.request("GET", f"/api/trips/{previous['trip_id']}", user)
                    self.assertEqual(original["destination_id"], previous["destination_id"])
                    self.assertEqual(original["itinerary"], previous["itinerary"])
                previous = chosen

    async def test_rc09_account_isolation_for_trip_memory_and_trace(self):
        first = await self.create_profile(self.owner, "da-lat")
        second = await self.create_profile(self.other, "da-lat")
        first_plan = await self.plan_and_review(self.owner, first)
        second_plan = await self.plan_and_review(self.other, second)
        memory_body = content("visited_poi")
        memories = [
            await self.request("POST", "/api/memory", user, 201, write_key=True, json=memory_body)
            for user in (self.owner, self.other)
        ]
        self.assertNotEqual(first["trip_id"], second["trip_id"])
        self.assertNotEqual(memories[0]["memory_id"], memories[1]["memory_id"])
        for user, foreign, trip, plan, foreign_plan, memory in (
            (self.owner, self.other, first, first_plan, second_plan, memories[0]),
            (self.other, self.owner, second, second_plan, first_plan, memories[1]),
        ):
            with self.subTest(user=user):
                path = f"/api/trips/{trip['trip_id']}"
                page = await self.request("GET", "/api/trips", user)
                self.assertEqual([item["trip_id"] for item in page["items"]], [trip["trip_id"]])
                for suffix in ("", "/reviews", "/traces"):
                    await self.request("GET", f"{path}{suffix}", foreign, 404)
                await self.request("DELETE", path, foreign, 404)
                await self.request(
                    "POST",
                    f"{path}/itinerary",
                    foreign,
                    404,
                    json={"expected_version": plan["version"]},
                )
                self.assertEqual(await self.traces(path, user, foreign_plan["run_id"]), [])
                self.assertTrue(await self.traces(path, user, plan["run_id"]))
                self.assertEqual(
                    (await self.request("GET", path, user))["version"], plan["version"]
                )
                memory_path = f"/api/memory/{memory['memory_id']}"
                await self.request("GET", memory_path, foreign, 404)
                await self.request("DELETE", memory_path, foreign, 404)
                await self.request(
                    "PUT",
                    memory_path,
                    foreign,
                    404,
                    write_key=True,
                    json={**memory_body, "expected_updated_at": memory["updated_at"]},
                )
                self.assertEqual(await self.request("GET", memory_path, user), memory)
                page = await self.request(
                    "GET", "/api/memory", user, params={"destination_id": "da-lat"}
                )
                self.assertEqual(
                    [item["memory_id"] for item in page["items"]], [memory["memory_id"]]
                )
                page = await self.request(
                    "GET", "/api/memory", user, params={"destination_id": "nha-trang"}
                )
                self.assertEqual(page["items"], [])
