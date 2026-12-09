"""Offline review facts, model repair and isolation regression tests."""

import unittest
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_travel_time.tool import RoutingUnavailableError, TravelTimeTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.review.contract import (
    LocalReviewReport,
    LocalTravelReport,
    SafetyReviewReport,
)
from src.agentic.workflows.review.facts import MAX_KNOWLEDGE_CHARS, collect_facts, compact_facts
from src.agentic.workflows.review.graph import (
    LangChainReviewerGenerator,
    ReviewRequest,
)
from src.agentic.workflows.review.validation import (
    RequiredFinding,
    ReviewTravelError,
    merge_repeated_fact_findings,
    required_fact_findings,
    unverified_travel_slots,
    validate_travel_verdict,
    within_verified_hours,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.review_dto import ReviewReportResponse


def request():
    return ReviewRequest(
        destination_id="da-lat",
        review_round=1,
        itinerary={
            "destination_id": "da-lat",
            "days": [
                {
                    "date": "2026-11-20",
                    "slots": [
                        {
                            "slot_id": "s1",
                            "poi_id": "da-lat:poi:002",
                            "destination_id": "da-lat",
                            "cost_vnd": None,
                            "price_status": "unverified",
                            "note": "PRIVATE_NOTE",
                        }
                    ],
                }
            ],
        },
        verified_facts={"budget": {"total": 1000000}, "travelers": {"adults": 2, "children": [4]}},
    )


def runtime(model):
    events = []
    context = AuthenticatedRunContext(user_id="test-user", trip_id=uuid4(), destination_id="da-lat")

    async def sink(event):
        events.append(event)

    return AgentRuntime(context, model, TraceRecorder(context, sink), "test", "test"), events


class Model:
    def __init__(self, outputs):
        self.outputs = outputs
        self.calls = []

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        async def call(messages):
            self.calls.append(messages)
            result = self.outputs[min(len(self.calls) - 1, len(self.outputs) - 1)]
            if isinstance(result, Exception):
                raise result
            return {"raw": AIMessage(content=""), "parsed": result, "parsing_error": None}

        return RunnableLambda(call)


def registry():
    destinations = DestinationRegistry()
    return AgentToolRegistry(destinations, PoiSearchTool(destinations), AsyncMock())


class ReviewTests(unittest.IsolatedAsyncioTestCase):
    def test_merge_only_repeated_verified_defects_keeps_highest_severity(self):
        model = self.local_report(("s2", "s2", "s3", "s3"))
        model["findings"][1].update(severity="high", suggestion="High-priority advice")
        for item in model["findings"][2:]:
            item["rule"] = "separate_site_observations"
        report = ReviewReportResponse.model_validate(model)
        merged = merge_repeated_fact_findings(report, (), ("s2",))
        self.assertEqual(merged.findings, report.findings[1:])

    def test_public_rule_uses_structured_category_and_preserves_other_concerns(self):
        for category, expected in (
            ("age_suitability", "age_suitability"),
            ("other", "trail_access"),
        ):
            finding = {
                "slot_ref": "s1",
                "rule": "trail_access" if category == "other" else "activity age limit",
                "category": category,
                "severity": "high",
                "message": "Synthetic concern",
                "suggestion": "Check admission conditions",
            }
            model = SafetyReviewReport.model_validate(
                {"reviewer": "safety_reviewer", "verdict": "request_changes", "findings": [finding]}
            )
            public = model.public_report().findings[0].model_dump()
            self.assertEqual(
                public, {k: v for k, v in finding.items() if k != "category"} | {"rule": expected}
            )

    def test_travel_category_requires_local_schema_with_an_incoming_leg(self):
        payload = self.local_report(("s2",))
        payload["findings"][0]["category"] = "travel_time_unverified"
        self.assertEqual(
            LocalTravelReport.model_validate(payload).public_report().findings[0].slot_ref, "s2"
        )
        for schema in (LocalReviewReport, SafetyReviewReport):
            with self.subTest(schema=schema), self.assertRaises(ValidationError):
                schema.model_validate(payload)

    def travel_case(self):
        req = request()
        slots = req.itinerary["days"][0]["slots"]
        for slot_id in ("s2", "s3"):
            slots.append(
                {
                    "slot_id": slot_id,
                    "poi_id": "da-lat:poi:003",
                    "destination_id": "da-lat",
                    "travel_status": "unverified",
                    "travel_minutes_from_prev": None,
                }
            )
        facts = {
            "slots": [
                {"slot_id": slot["slot_id"], "travel": {"status": "unavailable", "value": None}}
                for slot in slots
            ]
        }
        return req, facts

    def local_report(self, refs=()):
        return {
            "reviewer": "local_expert",
            "verdict": "request_changes" if refs else "approve",
            "findings": [
                {
                    "slot_ref": ref,
                    "rule": "travel_time_unverified",
                    "severity": "medium",
                    "message": "Travel duration unverified",
                    "suggestion": "Verify routing",
                }
                for ref in refs
            ],
        }

    def test_required_findings_cover_each_unknown_leg_not_day_start(self):
        req, facts = self.travel_case()
        self.assertEqual(unverified_travel_slots(req.itinerary, facts), ("s2", "s3"))
        with self.assertRaises(ToolError):
            validate_travel_verdict(
                ReviewReportResponse.model_validate(self.local_report()), ("s2", "s3")
            )
        with self.assertRaises(ToolError):
            validate_travel_verdict(
                ReviewReportResponse.model_validate(self.local_report(("s2",))), ("s2", "s3")
            )
        validate_travel_verdict(
            ReviewReportResponse.model_validate(self.local_report(("s2", "s3"))), ("s2", "s3")
        )

    def test_verified_legs_can_approve_and_first_stop_resets_each_day(self):
        req, facts = self.travel_case()
        for slot in req.itinerary["days"][0]["slots"][1:]:
            slot.update(travel_status="verified", travel_minutes_from_prev=12)
        for item in facts["slots"][1:]:
            item["travel"] = {"minutes": 12}
        req.itinerary["days"].append({"date": "2026-11-21", "slots": [{"slot_id": "day2-first"}]})
        self.assertEqual(unverified_travel_slots(req.itinerary, facts), ())
        validate_travel_verdict(ReviewReportResponse.model_validate(self.local_report()), ())
        facts["slots"][1]["travel"] = {"status": "unavailable"}
        self.assertEqual(unverified_travel_slots(req.itinerary, facts), ("s2",))

    async def test_local_approve_without_travel_evidence_is_repaired(self):
        req, facts = self.travel_case()
        model = Model([self.local_report(), self.local_report(("s2", "s3"))])
        rt, events = runtime(model)
        with patch(
            "src.agentic.workflows.review.graph.collect_facts", AsyncMock(return_value=facts)
        ):
            report = await LangChainReviewerGenerator(rt, registry()).review("local_expert", req)
        self.assertEqual(report.verdict, "request_changes")
        self.assertEqual(len(model.calls), 2)
        guard = next(event for event in events if event.event_type == "guardrail")
        self.assertEqual(guard.payload.rule, "review_travel_evidence")
        self.assertEqual(len(guard.payload.violation_refs), 2)
        self.assertEqual(len(set(guard.payload.violation_refs)), 2)
        self.assertTrue(all(ref.startswith("ref:") for ref in guard.payload.violation_refs))

    async def test_false_inbound_warning_at_day_start_is_repaired(self):
        req, facts = self.travel_case()
        req.itinerary["days"].append(
            {"date": "2026-11-21", "slots": [{"slot_id": "second-day-start"}]}
        )
        model = Model(
            [self.local_report(("s2", "s3", "second-day-start")), self.local_report(("s2", "s3"))]
        )
        rt, events = runtime(model)
        with patch(
            "src.agentic.workflows.review.graph.collect_facts", AsyncMock(return_value=facts)
        ):
            report = await LangChainReviewerGenerator(rt, registry()).review("local_expert", req)
        self.assertEqual([finding.slot_ref for finding in report.findings], ["s2", "s3"])
        guard = next(event for event in events if event.event_type == "guardrail")
        self.assertEqual(len(guard.payload.violation_refs), 1)
        with self.assertRaises(ReviewTravelError) as error:
            validate_travel_verdict(
                ReviewReportResponse.model_validate(self.local_report(("s1",))), ()
            )
        self.assertEqual(error.exception.slot_refs, ("s1",))

    def test_local_opening_hours_use_verified_intervals(self):
        day = {
            "date": "2026-12-15",
            "slots": [{"slot_id": "s1", "start_time": "12:00", "end_time": "13:00"}],
        }
        poi = {
            "opening_hours": "Mo-Fr 08:00-11:00,14:00-16:30; Sa-Su off",
            "opening_hours_status": "verified",
        }
        facts = {"slots": [{"slot_id": "s1", "poi": poi}]}

        def evaluate():
            facts["slots"][0]["within_verified_opening_hours"] = within_verified_hours(
                day, day["slots"][0], poi
            )
            return required_fact_findings("local_expert", {"days": [day]}, facts)

        self.assertEqual(evaluate(), (RequiredFinding("outside_opening_hours", "s1"),))
        poi["opening_hours_status"] = "unverified"
        self.assertEqual(evaluate(), ())
        poi["opening_hours_status"] = "verified"
        day["slots"][0].update(start_time="14:00", end_time="15:00")
        self.assertEqual(evaluate(), ())
        poi["opening_hours"] = "by arrangement"
        self.assertEqual(evaluate(), ())

    async def test_local_persistent_false_approve_is_not_accepted(self):
        req, facts = self.travel_case()
        model = Model([self.local_report()])
        rt, _ = runtime(model)
        with patch(
            "src.agentic.workflows.review.graph.collect_facts", AsyncMock(return_value=facts)
        ):
            with self.assertRaises(ToolError) as error:
                await LangChainReviewerGenerator(rt, registry()).review("local_expert", req)
        self.assertEqual(error.exception.source, "review_travel_evidence")
        self.assertEqual(len(model.calls), 3)

    async def test_knowledge_binding_preserves_warm_routing_cache(self):
        destinations = DestinationRegistry()
        travel = TravelTimeTool(
            destinations,
            ProviderHttpClient(),
            key_provider=lambda: None,
            google_key_provider=lambda: None,
        )
        routing_request = TravelTimeRequest(
            destination_id="da-lat",
            from_poi_id="da-lat:poi:002",
            to_poi_id="da-lat:poi:003",
            mode="driving",
        )
        cached = TravelTimeOutput(
            **routing_request.model_dump(),
            minutes=12,
            distance_meters=1000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )
        key = (
            "da-lat",
            destinations.get("da-lat").data_version,
            routing_request.from_poi_id,
            routing_request.to_poi_id,
            "driving",
        )
        travel._cache[key] = cached
        tools = AgentToolRegistry(
            destinations, PoiSearchTool(destinations), AsyncMock(), travel=travel
        )
        knowledge = Mock()
        knowledge.bind.return_value = Mock(name="retrieve_knowledge")
        rebound = tools.with_knowledge(knowledge)
        rt, _ = runtime(Model([]))
        result = await rebound.require("get_travel_time", rt.context).ainvoke(
            {
                "from_poi_id": routing_request.from_poi_id,
                "to_poi_id": routing_request.to_poi_id,
                "mode": "driving",
            }
        )
        self.assertEqual(result.minutes, 12)
        self.assertIsNotNone(result.cache_at)

    async def test_missing_routing_credentials_and_matrix_are_diagnosable(self):
        destinations = DestinationRegistry()
        travel = TravelTimeTool(
            destinations,
            ProviderHttpClient(),
            key_provider=lambda: None,
            google_key_provider=lambda: None,
        )
        travel._matrix_entry = Mock(return_value=None)
        tools = AgentToolRegistry(
            destinations, PoiSearchTool(destinations), AsyncMock(), travel=travel
        )
        rt, events = runtime(Model([]))
        with self.assertRaises(RoutingUnavailableError):
            await tools.invoke(
                "get_travel_time",
                {"from_poi_id": "da-lat:poi:002", "to_poi_id": "da-lat:poi:003", "mode": "driving"},
                context=rt.context,
                trace=rt.trace,
                node="local_expert",
            )
        self.assertEqual(events[-1].payload.rule, "routing_no_provider_no_fresh_cache")

    def test_compaction_bounds_excerpts_preserves_refs_and_marks_omissions(self):
        facts = {
            "slots": [
                {
                    "slot_id": str(i),
                    "knowledge": {
                        "status": "ok",
                        "hits": [
                            {
                                "chunk_id": "chunk",
                                "doc_id": "doc",
                                "section": "access",
                                "source_url": "https://example.com/source",
                                "text": "x" * 5000,
                            }
                            for _ in range(5)
                        ],
                    },
                }
                for i in range(30)
            ]
        }
        compact = compact_facts(facts)
        excerpts = [
            excerpt for slot in compact["slots"] for excerpt in slot["knowledge"]["excerpts"]
        ]
        self.assertLessEqual(sum(len(excerpt["text"]) for excerpt in excerpts), MAX_KNOWLEDGE_CHARS)
        self.assertTrue(all(excerpt["excerpt_truncated"] for excerpt in excerpts))
        self.assertEqual(excerpts[0]["source_url"], "https://example.com/source")
        self.assertTrue(compact["slots"][-1]["knowledge"]["evidence_omitted"])
        self.assertEqual(len(facts["slots"][0]["knowledge"]["hits"]), 5)

    async def test_timeout_trace_contains_prompt_size_and_not_prompt(self):
        model = Model([TimeoutError()])
        rt, events = runtime(model)
        with self.assertRaises(ToolError):
            await LangChainReviewerGenerator(rt, registry()).review("budget_checker", request())
        call = next(event for event in events if event.event_type == "model_call")
        self.assertGreater(call.payload.prompt_tokens, 0)
        self.assertGreater(call.payload.prompt_chars, 0)
        self.assertEqual(call.payload.prompt_token_source, "estimated")
        metrics = next(event for event in events if event.payload.action == "review_prompt")
        self.assertGreaterEqual(metrics.payload.tokens_before, metrics.payload.tokens_after)
        self.assertNotIn("PRIVATE_NOTE", str([event.model_dump() for event in events]))

    async def test_local_reads_poi_knowledge_and_travel_with_own_actor(self):
        rt, _ = runtime(Model([]))
        tools = Mock(spec=AgentToolRegistry)
        calls = []

        async def invoke(name, arguments, **kwargs):
            calls.append((name, kwargs["context"].actor))
            value = {"destination_id": "da-lat", **arguments}
            if name == "retrieve_knowledge":
                value = {
                    "filters": {"destination_id": "da-lat"},
                    "hits": [],
                    "status": "no_evidence",
                }
            return Mock(model_dump=lambda **_: value)

        tools.invoke = AsyncMock(side_effect=invoke)
        itinerary = request().itinerary
        itinerary["days"][0]["slots"].append(
            {
                "slot_id": "s2",
                "poi_id": "da-lat:poi:003",
                "destination_id": "da-lat",
                "travel_mode": "driving-car",
            }
        )
        facts = await collect_facts(rt, tools, "local_expert", itinerary, {})
        self.assertEqual(
            {name for name, _ in calls}, {"get_poi", "retrieve_knowledge", "get_travel_time"}
        )
        self.assertTrue(all(actor == "local_reviewer" for _, actor in calls))
        self.assertEqual(facts["slots"][0]["knowledge"]["status"], "no_evidence")
        self.assertNotIn("ticket_price_vnd", facts["slots"][0]["poi"])
        self.assertEqual(facts["slots"][0]["travel"]["status"], "not_applicable")

    async def test_safety_uses_restrictions_weather_and_redacted_travelers(self):
        rt, _ = runtime(Model([]))
        tools = Mock(spec=AgentToolRegistry)
        calls = []

        async def invoke(name, arguments, **kwargs):
            calls.append((name, kwargs["context"].actor))
            value = {"destination_id": "da-lat", **arguments}
            if name == "check_restricted_area":
                value.update(status="unknown", matched_areas=[])
            elif name == "get_weather_forecast":
                raise ToolError("unavailable", "weather")
            return Mock(model_dump=lambda **_: value)

        tools.invoke = AsyncMock(side_effect=invoke)
        req = request()
        facts = await collect_facts(rt, tools, "safety_reviewer", req.itinerary, req.verified_facts)
        self.assertEqual(facts["slots"][0]["restriction"]["status"], "unknown")
        self.assertEqual(facts["weather"]["2026-11-20"]["status"], "unavailable")
        self.assertEqual(facts["travelers"]["children"], [4])
        self.assertNotIn("opening_hours", facts["slots"][0]["poi"])
        self.assertIn("operating_rule_note", facts["slots"][0]["poi"])
        self.assertTrue(all(actor == "safety_reviewer" for _, actor in calls))

    async def test_foreign_restriction_output_fails_closed(self):
        rt, _ = runtime(Model([]))
        tools = Mock(spec=AgentToolRegistry)

        async def invoke(name, arguments, **kwargs):
            value = {"destination_id": "da-lat", **arguments}
            if name == "check_restricted_area":
                value["matched_areas"] = [{"area_id": "nha-trang:hazard:001"}]
            return Mock(model_dump=lambda **_: value)

        tools.invoke = AsyncMock(side_effect=invoke)
        with self.assertRaises(ToolError) as error:
            await collect_facts(rt, tools, "safety_reviewer", request().itinerary, {})
        self.assertEqual(error.exception.code, "invalid_data")

    async def test_budget_preserves_null_and_reads_with_budget_actor(self):
        rt, _ = runtime(Model([]))
        tools = registry()
        facts = await collect_facts(
            rt, tools, "budget_checker", request().itinerary, request().verified_facts
        )
        self.assertIsNone(facts["total_cost_vnd"])
        self.assertEqual(facts["cost_status"], "unverified")
        self.assertEqual(facts["budget"]["total"], 1000000)
        self.assertEqual(facts["slots"][0]["price_status"], "unverified")

    async def test_all_reviewers_denied_write_and_other_roles_tools(self):
        rt, events = runtime(Model([]))
        tools = registry()
        for actor in ("local_reviewer", "budget_reviewer", "safety_reviewer"):
            context = rt.context.model_copy(update={"actor": actor})
            for name in ("confirm_booking", "memory_write", "state_update"):
                with self.assertRaises(ToolError) as error:
                    await tools.invoke(name, {}, context=context, trace=rt.trace, node=actor)
                self.assertEqual(error.exception.code, "permission_denied")
        with self.assertRaises(ToolError):
            tools.require(
                "get_weather_forecast", rt.context.model_copy(update={"actor": "budget_reviewer"})
            )
        self.assertEqual(len(events), 9)
        self.assertTrue(all(event.event_type == "guardrail" for event in events))

    async def test_cross_destination_poi_and_restriction_are_rejected(self):
        rt, _ = runtime(Model([]))
        tools = registry()
        context = rt.context.model_copy(update={"actor": "safety_reviewer"})
        for name in ("get_poi", "check_restricted_area"):
            with self.assertRaises(ToolError):
                await tools.require(name, context).ainvoke({"poi_id": "nha-trang:poi:001"})
        payload = request().model_dump()
        payload["itinerary"]["days"][0]["slots"][0]["poi_id"] = "nha-trang:poi:001"
        with self.assertRaises(ValueError):
            ReviewRequest.model_validate(payload)

    async def test_schema_repairs_are_bounded_and_private_inputs_not_traced(self):
        model = Model([{"bad": "PRIVATE_OUTPUT"}])
        rt, events = runtime(model)
        with self.assertRaises(ToolError):
            await LangChainReviewerGenerator(rt, registry()).review("budget_checker", request())
        self.assertEqual(len(model.calls), 3)
        self.assertNotIn("PRIVATE_OUTPUT", str([event.model_dump() for event in events]))
        self.assertNotIn("PRIVATE_NOTE", str(model.calls))

    async def test_budget_repairs_empty_findings_then_succeeds(self):
        model = Model(
            [
                {"reviewer": "budget_checker", "verdict": "request_changes", "findings": []},
                {
                    "reviewer": "budget_checker",
                    "verdict": "request_changes",
                    "findings": [
                        {
                            "slot_ref": "s1",
                            "severity": "low",
                            "rule": "cost_unverified",
                            "message": "Cost unverified",
                            "suggestion": "Verify cost",
                        }
                    ],
                },
            ]
        )
        rt, _ = runtime(model)
        report = await LangChainReviewerGenerator(rt, registry()).review(
            "budget_checker", request()
        )
        self.assertEqual(len(model.calls), 2)
        self.assertEqual(report.findings[0].slot_ref, "s1")

    async def test_schema_failure_three_calls_and_timeout_no_schema_retry(self):
        for outputs, count, code in (
            ([{"bad": "private"}], 3, "invalid_data"),
            ([TimeoutError()], 1, "timeout"),
        ):
            model = Model(outputs)
            rt, _ = runtime(model)
            with self.assertRaises(ToolError) as error:
                await LangChainReviewerGenerator(rt, registry()).review("budget_checker", request())
            self.assertEqual(error.exception.code, code)
            self.assertEqual(len(model.calls), count)
