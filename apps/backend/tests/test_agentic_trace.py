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
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent, TracePayload
from src.agentic.trace.payload_filter import build_trace_payload

# Giá trị giả cho test, không phải credential thật.
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-test-only"


class _FakeResult:
    def __init__(self, value: object | None) -> None:
        self._value = value

    def scalar_one_or_none(self) -> object | None:
        return self._value


class _FakeSession:
    def __init__(self, *, owner: str, destination_id: str) -> None:
        self.owner = owner
        self.destination_id = destination_id
        self.statement = ""
        self.parameters: dict[str, Any] = {}
        self.commit_calls = 0

    async def execute(self, statement: object, parameters: dict[str, Any]) -> _FakeResult:
        self.statement = str(statement)
        self.parameters = parameters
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
            "event_id, run_id, trip_id, user_id, destination_id, node, event_type, payload",
            normalized_sql,
        )
        self.assertIn("AND user_id = CAST(:user_id AS varchar(128))", normalized_sql)
        self.assertIn(
            "AND destination_id IS NOT DISTINCT FROM CAST(:destination_id AS varchar(64))",
            normalized_sql,
        )
        self.assertNotIn("event_json", normalized_sql)
        self.assertEqual(fake.parameters["event_type"], "model_call")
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


if __name__ == "__main__":
    unittest.main()
