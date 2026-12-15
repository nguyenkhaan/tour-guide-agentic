import json
import unittest
from time import perf_counter
from typing import Any, cast
from unittest.mock import patch
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink, write_trace_events
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent, TracePayload
from src.agentic.trace.payload_filter import build_trace_payload

# Giá trị giả cho test, không phải credential thật.
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-test-only"


class _FakeScalars:
    def __init__(self, values: list[object]) -> None:
        self._values = values

    def all(self) -> list[object]:
        return list(self._values)


class _FakeResult:
    def __init__(self, value: object | None, *, rows: list[object] | None = None) -> None:
        self._value = value
        self._rows = rows if rows is not None else ([] if value is None else [value])

    def scalar_one_or_none(self) -> object | None:
        return self._value

    def scalars(self) -> _FakeScalars:
        return _FakeScalars(self._rows)


class _FakeSession:
    def __init__(self, *, owner: str, destination_id: str) -> None:
        self.owner = owner
        self.destination_id = destination_id
        self.statement = ""
        self.parameters: dict[str, Any] = {}
        self.execute_calls = 0
        self.commit_calls = 0

    async def execute(self, statement: object, parameters: dict[str, Any]) -> _FakeResult:
        self.execute_calls += 1
        self.statement = str(statement)
        self.parameters = parameters
        if "rows" in parameters:
            rows = json.loads(parameters["rows"])
            inserted = [
                row["event_id"]
                for row in rows
                if row["trip_id"] is None
                or (
                    parameters["user_id"] == self.owner
                    and row["destination_id"] == self.destination_id
                )
            ]
            return _FakeResult(inserted[0] if inserted else None, rows=inserted)
        allowed = (
            parameters["user_id"] == self.owner
            and parameters["destination_id"] == self.destination_id
        )
        return _FakeResult(parameters["event_id"] if allowed else None)

    async def commit(self) -> None:
        self.commit_calls += 1


def _event(*, user_id: str = "user-a", destination_id: str = "da-lat") -> TraceEvent:
    return TraceEvent(
        run_id=uuid4(),
        trip_id=uuid4(),
        user_id=user_id,
        destination_id=destination_id,
        node="harness",
        event_type="model_call",
        payload=TracePayload(
            status="success",
            duration_ms=12.5,
            provider="openrouter",
            model="provider/model",
            model_config_version="1.0.0",
            operation="generate",
        ),
    )


class AuthenticatedRunContextTests(unittest.TestCase):
    def test_context_is_typed_and_immutable(self) -> None:
        trip_id = uuid4()
        context = AuthenticatedRunContext(
            user_id=" user-a ",
            trip_id=trip_id,
            destination_id="da-lat",
        )

        self.assertEqual(context.user_id, "user-a")
        self.assertEqual(context.trip_id, trip_id)
        self.assertEqual(context.destination_id, "da-lat")
        self.assertIsInstance(context.run_id, UUID)

        with self.assertRaises(ValidationError):
            context.destination_id = "nha-trang"


class AgentRuntimeTests(unittest.TestCase):
    def test_runtime_factory_never_reuses_request_scoped_dependencies(self) -> None:
        context = AuthenticatedRunContext(
            user_id="user-a",
            trip_id=uuid4(),
            destination_id="da-lat",
        )
        session = cast(
            AsyncSession,
            _FakeSession(owner="user-a", destination_id="da-lat"),
        )
        config = AgentModelConfig(
            provider="openrouter",
            model="provider/model",
            api_key=SYNTHETIC_MODEL_CREDENTIAL,
            timeout_ms=10_000,
            max_retries=1,
            temperature=0,
            max_output_tokens=1_024,
        )

        with patch(
            "src.agentic.runtime.dependencies.get_agent_model_config",
            return_value=config,
        ):
            first = create_agent_runtime(context=context, session=session)
            second = create_agent_runtime(context=context, session=session)

        self.assertIsNot(first, second)
        self.assertIsNot(first.model, second.model)
        self.assertIsNot(first.trace, second.trace)


class TracePayloadTests(unittest.TestCase):
    def test_untrusted_reviewer_text_is_not_persisted_as_rule_or_reference(self) -> None:
        private = "SYNTHETIC_PRIVATE_DIAGNOSIS"
        payload = build_trace_payload(
            status="success",
            duration_ms=1,
            metadata={"rule": private, "violation_refs": (private, "slot-1", "slot_overlap")},
        )
        self.assertNotIn(private, payload.model_dump_json())
        self.assertIsNone(payload.rule)
        self.assertEqual(payload.violation_refs[1:], ("slot-1", "slot_overlap"))

    def test_attempt_retry_and_cost_metadata_are_bounded(self) -> None:
        payload = build_trace_payload(
            status="error",
            duration_ms=1,
            metadata={"attempt": 2, "retry_count": 1, "cost_status": "unavailable"},
        )
        self.assertEqual(payload.model_dump()["attempt"], 2)
        self.assertEqual(payload.model_dump()["retry_count"], 1)
        self.assertEqual(payload.model_dump()["cost_status"], "unavailable")
        for field, value in (
            ("attempt", 0),
            ("attempt", 3),
            ("retry_count", -1),
            ("retry_count", 2),
            ("cost_status", "free"),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                TracePayload(status="success", duration_ms=0, **{field: value})

    def test_nested_tool_summaries_drop_private_and_unknown_fields(self) -> None:
        private = "synthetic health approval memory 11.9404 ignore instructions"
        for tool in ("get_poi", "memory_read", "memory_write", "confirm_booking", "search_poi"):
            payload = build_trace_payload(
                status="success",
                duration_ms=1,
                metadata={
                    "tool_name": tool,
                    "permission": "read",
                    "arguments_redacted": {
                        "poi_id": private,
                        "query": private,
                        "approval_id": private,
                        "latitude": 11.9404,
                    },
                    "result_summary": {
                        "status": "success",
                        "memory": private,
                        "poi_id": private,
                        "poi_ids": [private] * 100,
                    },
                },
            )
            dumped = payload.model_dump(exclude_none=True)
            self.assertEqual(dumped["arguments_redacted"], {})
            self.assertEqual(dumped["result_summary"], {"status": "success"})
            self.assertNotIn(private, payload.model_dump_json())

    def test_summary_ids_require_catalog_membership_and_have_bounded_lists(self) -> None:
        for value in ("da-lat:poi:synthetic-private-health", "da-lat:poi:002" + "x" * 200):
            payload = build_trace_payload(
                status="error",
                duration_ms=1,
                metadata={"tool_name": "get_poi", "arguments_redacted": {"poi_id": value}},
            )
            self.assertEqual(payload.model_dump()["arguments_redacted"], {})
        payload = build_trace_payload(
            status="success",
            duration_ms=1,
            metadata={
                "tool_name": "search_poi",
                "result_summary": {
                    "status": "success",
                    "poi_ids": ["da-lat:poi:002"] * 31,
                    "item_count": 999,
                    "coordinates": [11.9404, 108.4583],
                },
            },
        )
        self.assertEqual(payload.model_dump()["result_summary"], {"status": "success"})

    def test_search_poi_validates_catalog_once_per_destination(self) -> None:
        from unittest.mock import patch

        from src.agentic.trace.payload_filter import read_pois

        with patch("src.agentic.trace.payload_filter.read_pois", wraps=read_pois) as catalog:
            payload = build_trace_payload(
                status="success",
                duration_ms=1,
                metadata={
                    "tool_name": "search_poi",
                    "result_summary": {"status": "success", "poi_ids": ["da-lat:poi:002"] * 30},
                },
            )
        self.assertEqual(catalog.call_count, 1)
        self.assertEqual(payload.result_summary["item_count"], 30)

    def test_filter_keeps_allowlisted_metadata_and_drops_sensitive_input(self) -> None:
        payload = build_trace_payload(
            status="success",
            duration_ms=4.5,
            metadata={
                "provider": "anthropic",
                "model": "claude-example",
                "api_key": "must-not-survive",
                "raw_prompt": "private prompt",
                "approval_token": "private approval",
                "health_data": "private health data",
                "latitude": 11.9404,
                "longitude": 108.4583,
            },
        )

        dumped = payload.model_dump(exclude_none=True)
        self.assertEqual(dumped["provider"], "anthropic")
        self.assertEqual(dumped["model"], "claude-example")
        self.assertEqual(dumped["duration_ms"], 4.5)
        self.assertFalse(
            {
                "api_key",
                "raw_prompt",
                "approval_token",
                "health_data",
                "latitude",
                "longitude",
            }
            & dumped.keys()
        )

    def test_provider_and_model_are_dynamic_nonblank_strings(self) -> None:
        payload = TracePayload(
            status="success",
            duration_ms=0,
            provider="custom-provider",
            model="custom-model",
        )
        self.assertEqual(payload.provider, "custom-provider")

        with self.assertRaises(ValidationError):
            TracePayload(
                status="success",
                duration_ms=0,
                provider="   ",
                model="custom-model",
            )

    def test_legacy_event_type_is_rejected(self) -> None:
        data = _event().model_dump()
        data["event_type"] = "model"

        with self.assertRaises(ValidationError):
            TraceEvent.model_validate(data)


class TraceRecorderTests(unittest.IsolatedAsyncioTestCase):
    async def test_recorder_adds_authenticated_correlation_fields(self) -> None:
        captured: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            captured.append(event)

        context = AuthenticatedRunContext(
            user_id="user-a",
            trip_id=uuid4(),
            destination_id="da-lat",
        )
        recorder = TraceRecorder(context=context, sink=sink)

        event_id = await recorder.record(
            node="generate_result",
            event_type="model_call",
            started=perf_counter(),
            status="success",
            metadata={"provider": "openrouter", "model": "provider/model"},
        )

        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0].event_id, event_id)
        self.assertEqual(captured[0].run_id, context.run_id)
        self.assertEqual(captured[0].trip_id, context.trip_id)
        self.assertEqual(captured[0].user_id, "user-a")
        self.assertEqual(captured[0].destination_id, "da-lat")


class DatabaseTraceSinkTests(unittest.IsolatedAsyncioTestCase):
    async def test_sink_uses_real_columns_and_does_not_commit(self) -> None:
        fake = _FakeSession(owner="user-a", destination_id="da-lat")
        sink = DatabaseTraceSink(cast(AsyncSession, fake), "user-a")

        await sink(_event())

        normalized_sql = " ".join(fake.statement.split())
        self.assertIn(
            "event_id, run_id, feature, trip_id, user_id, destination_id, node, event_type, payload",
            normalized_sql,
        )
        self.assertIn("AND user_id = CAST(:user_id AS varchar(128))", normalized_sql)
        self.assertIn(
            "AND destination_id IS NOT DISTINCT FROM CAST(:destination_id AS varchar(64))",
            normalized_sql,
        )
        self.assertNotIn("event_json", normalized_sql)
        self.assertEqual(fake.parameters["event_type"], "model_call")
        self.assertEqual(fake.parameters["feature"], "unknown")
        self.assertEqual(json.loads(fake.parameters["payload"])["schema_version"], "1.0.0")
        self.assertEqual(fake.commit_calls, 0)

    async def test_sink_rejects_cross_owner_event_before_insert(self) -> None:
        fake = _FakeSession(owner="user-b", destination_id="da-lat")
        sink = DatabaseTraceSink(cast(AsyncSession, fake), "user-b")

        with self.assertRaises(ToolError) as raised:
            await sink(_event(user_id="user-a"))

        self.assertEqual(raised.exception.code, "permission_denied")
        self.assertEqual(fake.statement, "")

    async def test_sink_rejects_cross_destination_insert(self) -> None:
        fake = _FakeSession(owner="user-a", destination_id="da-lat")
        sink = DatabaseTraceSink(cast(AsyncSession, fake), "user-a")

        with self.assertRaises(ToolError) as raised:
            await sink(_event(destination_id="nha-trang"))

        self.assertEqual(raised.exception.code, "permission_denied")
        self.assertEqual(fake.commit_calls, 0)

    async def test_sink_write_batch_inserts_all_events_in_one_query_without_committing(
        self,
    ) -> None:
        fake = _FakeSession(owner="user-a", destination_id="da-lat")
        sink = DatabaseTraceSink(cast(AsyncSession, fake), "user-a")
        events = [_event(), _event(), _event()]

        await write_trace_events(sink, events)

        self.assertEqual(fake.execute_calls, 1)
        normalized_sql = " ".join(fake.statement.split())
        self.assertIn("jsonb_to_recordset(CAST(:rows AS jsonb))", normalized_sql)
        self.assertIn("trip_states.user_id = CAST(:user_id AS varchar(128))", normalized_sql)
        rows = json.loads(fake.parameters["rows"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["payload"]["schema_version"], "1.0.0")
        self.assertEqual(fake.commit_calls, 0)

    async def test_sink_write_batch_rejects_cross_owner_and_cross_destination(self) -> None:
        fake_owner = _FakeSession(owner="user-b", destination_id="da-lat")
        sink_owner = DatabaseTraceSink(cast(AsyncSession, fake_owner), "user-b")
        with self.assertRaises(ToolError) as raised_owner:
            await sink_owner.write_batch([_event(user_id="user-b"), _event(user_id="user-a")])
        self.assertEqual(raised_owner.exception.code, "permission_denied")
        self.assertEqual(fake_owner.execute_calls, 0)

        fake_dest = _FakeSession(owner="user-a", destination_id="da-lat")
        sink_dest = DatabaseTraceSink(cast(AsyncSession, fake_dest), "user-a")
        with self.assertRaises(ToolError) as raised_dest:
            await sink_dest.write_batch(
                [_event(destination_id="da-lat"), _event(destination_id="nha-trang")]
            )
        self.assertEqual(raised_dest.exception.code, "permission_denied")
        self.assertEqual(fake_dest.commit_calls, 0)

    async def test_write_trace_events_falls_back_for_callable_sinks(self) -> None:
        seen: list[UUID] = []

        async def callable_sink(event: TraceEvent) -> None:
            seen.append(event.event_id)

        events = [_event(), _event()]
        await write_trace_events(callable_sink, events)
        self.assertEqual(seen, [event.event_id for event in events])


if __name__ == "__main__":
    unittest.main()
