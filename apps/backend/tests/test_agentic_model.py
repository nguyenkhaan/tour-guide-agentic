# Kiểm tra cấu hình model đa provider, factory LangChain và intake dùng structured model giả.
import asyncio
import unittest
from datetime import date
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from src.agentic.model import config as model_config
from src.agentic.model.config import AgentModelConfig, get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory, with_transient_retry
from src.agentic.model.structured_output import (
    parse_structured_output,
    provider_metadata,
    usage_metadata,
)
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.runtime.errors import map_model_error
from src.agentic.runtime.model_call import invoke_structured_model
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.graph import create_intake_agent

FAKE_KEY = "test-placeholder-key"
PROVIDER_MODELS = {
    "openrouter": ("openrouter/free", "ChatOpenRouter"),
    "openai": ("gpt-4o-mini", "ChatOpenAI"),
    "anthropic": ("claude-haiku-4-5", "ChatAnthropic"),
}


class _Decision(BaseModel):
    ok: bool


def _config(provider: str) -> AgentModelConfig:
    return AgentModelConfig(
        provider=provider,
        model=PROVIDER_MODELS[provider][0],
        api_key=FAKE_KEY,
        timeout_ms=10_000,
        max_retries=1,
        temperature=0,
        max_output_tokens=256,
    )


class AgentModelConfigTests(unittest.TestCase):
    def _patched(self, **overrides: object):
        values: dict[str, object] = {
            "AGENT_MODEL_PROVIDER": " OpenAI ",
            "AGENT_MODEL": "gpt-4o-mini",
            "AGENT_API_KEY": FAKE_KEY,
            "AGENT_TIMEOUT_MS": 10_000,
            "AGENT_MAX_RETRIES": 1,
            "AGENT_TEMPERATURE": 0.0,
            "AGENT_MAX_OUTPUT_TOKENS": 256,
            "SUPPORTED_PROVIDERS": frozenset({"openrouter", "openai", "anthropic"}),
        } | overrides
        return patch.multiple(model_config, **values)

    def test_provider_and_model_come_from_environment(self) -> None:
        with self._patched():
            config = get_agent_model_config()
        self.assertEqual(config.provider, "openai")
        self.assertEqual(config.model, "gpt-4o-mini")
        self.assertNotIn(FAKE_KEY, repr(config))

    def test_rejects_invalid_configuration(self) -> None:
        cases = {
            "unsupported provider": {"AGENT_MODEL_PROVIDER": "unknown-provider"},
            "blank model": {"AGENT_MODEL": " "},
            "missing key": {"AGENT_API_KEY": ""},
            "too many retries": {"AGENT_MAX_RETRIES": 2},
            "temperature": {"AGENT_TEMPERATURE": 3.0},
        }
        for name, override in cases.items():
            with self.subTest(name), self._patched(**override):
                with self.assertRaises(ValueError) as raised:
                    get_agent_model_config()
                self.assertNotIn(FAKE_KEY, str(raised.exception))


class LangChainModelFactoryTests(unittest.TestCase):
    def test_builds_each_supported_provider_without_sdk_retries(self) -> None:
        for provider, (model, class_name) in PROVIDER_MODELS.items():
            with self.subTest(provider):
                factory = LangChainModelFactory(_config(provider))
                chat = factory._chat_model()
                self.assertEqual(type(chat).__name__, class_name)
                self.assertEqual(getattr(chat, "model", None) or chat.model_name, model)
                self.assertEqual(chat.max_retries, 0)
                key_field = next(name for name in type(chat).model_fields if "api_key" in name)
                self.assertEqual(getattr(chat, key_field).get_secret_value(), FAKE_KEY)
                self.assertIsNotNone(factory.structured(_Decision))

    def test_timeout_uses_each_provider_unit_and_openrouter_sdk_never_retries(self) -> None:
        # _config dùng timeout_ms=10_000, tức 10 giây với mọi provider.
        expected = {
            "openrouter": ("request_timeout", 10_000),
            "openai": ("request_timeout", 10.0),
            "anthropic": ("default_request_timeout", 10.0),
        }
        for provider, (field_name, value) in expected.items():
            with self.subTest(provider):
                chat = LangChainModelFactory(_config(provider))._chat_model()
                self.assertEqual(getattr(chat, field_name), value)
        openrouter_chat = LangChainModelFactory(_config("openrouter"))._chat_model()
        retry_config = openrouter_chat.client.sdk_configuration.retry_config
        self.assertEqual(retry_config.strategy, "none")


class _StatusError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"provider said {status_code} with secret body")
        self.status_code = status_code


class ModelErrorMappingTests(unittest.TestCase):
    def test_only_transient_errors_are_retryable(self) -> None:
        cases: list[tuple[Exception, str, bool]] = [
            (TimeoutError(), "timeout", True),
            (httpx.ReadTimeout("slow"), "timeout", True),
            (httpx.ConnectError("down"), "unavailable", True),
            (_StatusError(429), "unavailable", True),
            (_StatusError(503), "unavailable", True),
            (_StatusError(401), "permission_denied", False),
            (_StatusError(403), "permission_denied", False),
            (_StatusError(400), "unavailable", False),
            (ValueError("other"), "unavailable", False),
        ]
        for error, code, retryable in cases:
            with self.subTest(
                error=type(error).__name__, status=getattr(error, "status_code", None)
            ):
                mapped = map_model_error(error)
                self.assertEqual((mapped.code, mapped.retryable), (code, retryable))
                self.assertNotIn("secret", str(mapped))


class TransientRetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancellation_survives_failing_trace_observer(self) -> None:
        from src.agentic.model.factory import model_attempt_observer

        async def cancelled(value: Any) -> Any:
            raise asyncio.CancelledError()

        async def broken_observer(*args: Any) -> None:
            raise RuntimeError("synthetic trace sink failure")

        token = model_attempt_observer.set(broken_observer)
        try:
            runnable = with_transient_retry(RunnableLambda(cancelled), max_retries=1)
            with self.assertRaises(asyncio.CancelledError):
                await runnable.ainvoke("input")
        finally:
            model_attempt_observer.reset(token)

    async def _run(self, errors: list[Exception], max_retries: int) -> tuple[int, Any]:
        calls = 0

        async def flaky(value: Any) -> Any:
            nonlocal calls
            calls += 1
            if errors:
                raise errors.pop(0)
            return "ok"

        async def no_sleep(_: float) -> None:
            return None

        runnable = with_transient_retry(
            RunnableLambda(flaky), max_retries=max_retries, sleep=no_sleep
        )
        result: Any
        try:
            result = await runnable.ainvoke("input")
        except Exception as error:
            result = error
        return calls, result

    async def test_transient_error_is_retried_once(self) -> None:
        calls, result = await self._run([_StatusError(503)], max_retries=1)
        self.assertEqual((calls, result), (2, "ok"))

    async def test_never_more_than_two_attempts(self) -> None:
        calls, result = await self._run([TimeoutError(), TimeoutError(), TimeoutError()], 1)
        self.assertEqual(calls, 2)
        self.assertIsInstance(result, TimeoutError)

    async def test_auth_error_and_zero_retry_config_are_not_retried(self) -> None:
        calls, result = await self._run([_StatusError(401)], max_retries=1)
        self.assertEqual(calls, 1)
        self.assertIsInstance(result, _StatusError)
        calls, _ = await self._run([TimeoutError()], max_retries=0)
        self.assertEqual(calls, 1)

    async def test_hanging_provider_is_cut_by_attempt_timeout(self) -> None:
        calls = 0

        async def hang(value: Any) -> Any:
            nonlocal calls
            calls += 1
            await asyncio.sleep(60)

        async def no_sleep(_: float) -> None:
            return None

        runnable = with_transient_retry(
            RunnableLambda(hang), max_retries=1, attempt_timeout_seconds=0.05, sleep=no_sleep
        )
        with self.assertRaises(TimeoutError):
            await asyncio.wait_for(runnable.ainvoke("input"), 2)
        self.assertEqual(calls, 2)
        self.assertEqual(map_model_error(TimeoutError()).code, "timeout")


class StructuredOutputTests(unittest.TestCase):
    def test_cost_status_labels_only_valid_actual_provider_cost(self):
        for cost in (None, True, -1, float("inf"), float("nan"), "0.125"):
            with self.subTest(cost=cost):
                result = {"raw": AIMessage(content="", response_metadata={"cost": cost})}
                fields = provider_metadata(result, "openrouter")
                self.assertEqual(fields["cost_status"], "unavailable")
                self.assertNotIn("api_cost_usd", fields)
        result = {"raw": AIMessage(content="", response_metadata={"cost": 0})}
        self.assertEqual(provider_metadata(result, "openrouter")["cost_status"], "provider")
        self.assertEqual(provider_metadata(result, "openai")["cost_status"], "unavailable")

    def test_parses_raw_result_and_provider_usage(self) -> None:
        raw = AIMessage(
            content="",
            usage_metadata={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
        )
        result = {"raw": raw, "parsed": {"ok": True}, "parsing_error": None}
        self.assertTrue(parse_structured_output(result, _Decision).ok)
        self.assertEqual(usage_metadata(result)["token_source"], "provider")
        self.assertEqual(usage_metadata(result)["input_tokens"], 12)

    def test_truncated_json_has_a_distinct_safe_diagnostic(self) -> None:
        result = {
            "raw": AIMessage(content="", response_metadata={"finish_reason": "length"}),
            "parsed": None,
            "parsing_error": ValueError("synthetic incomplete JSON"),
        }
        with self.assertRaises(ToolError) as raised:
            parse_structured_output(result, _Decision)
        self.assertEqual(getattr(raised.exception, "reason", None), "structured_output_truncated")

    def test_parsing_error_becomes_invalid_data(self) -> None:
        result = {"raw": None, "parsed": None, "parsing_error": ValueError("bad json")}
        with self.assertRaises(ToolError) as raised:
            parse_structured_output(result, _Decision)
        self.assertEqual(raised.exception.code, "invalid_data")
        self.assertEqual(usage_metadata(result), {"token_source": "unavailable"})


class _FakeModel:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[list[BaseMessage]] = []

    def structured(self, schema: type[BaseModel]):
        async def invoke(messages: list[BaseMessage]) -> Any:
            self.calls.append(messages)
            response = self._responses.pop(0)
            if isinstance(response, BaseException):
                raise response
            return response

        return RunnableLambda(invoke)


def _structured(extraction: TripProfileExtraction | None, error: Exception | None = None):
    return {"raw": AIMessage(content=""), "parsed": extraction, "parsing_error": error}


def _runtime(model: _FakeModel) -> tuple[AgentRuntime, list[TraceEvent]]:
    context = AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")
    events: list[TraceEvent] = []

    async def sink(event: TraceEvent) -> None:
        events.append(event)

    runtime = AgentRuntime(
        context=context,
        model=model,
        trace=TraceRecorder(context, sink),
        model_provider="openrouter",
        model_name="openrouter/free",
    )
    return runtime, events


class ModelAttemptTraceTests(unittest.IsolatedAsyncioTestCase):
    def _response(self, *, parsing_error=None, parsed=None):
        return {
            "raw": AIMessage(
                content="private raw response",
                usage_metadata={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
                response_metadata={"id": "request-1", "model": "resolved/model", "cost": 0.125},
            ),
            "parsed": {"ok": True} if parsed is None else parsed,
            "parsing_error": parsing_error,
        }

    async def _call(self, responses, *, wrapped=True):
        model = _FakeModel(responses)
        runtime, events = _runtime(model)
        if wrapped:
            structured = model.structured
            model.structured = lambda schema: with_transient_retry(
                structured(schema), max_retries=1, delay_seconds=0
            )
        try:
            result = await invoke_structured_model(runtime, _Decision, [], node="test_model")
        except (ToolError, asyncio.CancelledError) as error:
            result = error
        return result, events, model

    async def test_retry_records_each_physical_attempt_once(self):
        for error in (TimeoutError(), _StatusError(429)):
            with self.subTest(error=type(error).__name__):
                result, events, model = await self._call([error, self._response()])
                self.assertTrue(result.output.ok)
                self.assertEqual(len(model.calls), 2)
                self.assertEqual([e.payload.status for e in events], ["error", "success"])
                self.assertEqual([e.payload.attempt for e in events], [1, 2])
                self.assertEqual([e.payload.retry_count for e in events], [0, 1])
                self.assertEqual(
                    [e.payload.cost_status for e in events], ["unavailable", "provider"]
                )
                self.assertEqual(sum(e.payload.input_tokens or 0 for e in events), 12)
                self.assertEqual(sum(e.payload.api_cost_usd or 0 for e in events), 0.125)
                self.assertEqual(len({e.run_id for e in events}), 1)
                self.assertTrue(all(e.event_type == "model_call" for e in events))
                self.assertTrue(all(e.destination_id == "da-lat" for e in events))

    async def test_parse_and_schema_failure_keep_usage_and_safe_provider_metadata(self):
        for response in (
            self._response(parsing_error=ValueError("private parse error")),
            self._response(parsed={"ok": "invalid boolean"}),
        ):
            for wrapped in (True, False):
                with self.subTest(response=response["parsing_error"], wrapped=wrapped):
                    result, events, model = await self._call([response], wrapped=wrapped)
                    self.assertIsInstance(result, ToolError)
                    self.assertEqual(result.code, "invalid_data")
                    self.assertEqual(len(model.calls), 1)
                    self.assertEqual(len(events), 1)
                    payload = events[0].payload
                    self.assertEqual(payload.input_tokens, 12)
                    self.assertEqual(payload.output_tokens, 3)
                    self.assertEqual(payload.provider_request_id, "request-1")
                    self.assertEqual(payload.resolved_model, "resolved/model")
                    self.assertEqual(payload.api_cost_usd, 0.125)
                    self.assertEqual(payload.cost_status, "provider")
                    self.assertEqual(payload.attempt, 1)
                    self.assertNotIn("private", events[0].model_dump_json())

    async def test_exhaustion_and_cancellation_do_not_add_logical_call_event(self):
        for errors, expected_calls in (
            ([TimeoutError(), TimeoutError()], 2),
            ([asyncio.CancelledError()], 1),
            ([_StatusError(401)], 1),
        ):
            with self.subTest(error=type(errors[0]).__name__):
                _, events, model = await self._call(errors)
                self.assertEqual(len(model.calls), expected_calls)
                self.assertEqual(len(events), expected_calls)
                self.assertEqual(
                    [e.payload.attempt for e in events], list(range(1, expected_calls + 1))
                )
                self.assertTrue(all(e.payload.token_source == "unavailable" for e in events))
                self.assertTrue(all(e.payload.cost_status == "unavailable" for e in events))

    async def test_fake_success_with_no_provider_cost_is_unavailable(self):
        result, events, _ = await self._call([_Decision(ok=True)], wrapped=False)
        self.assertTrue(result.output.ok)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].payload.cost_status, "unavailable")
        self.assertIsNone(events[0].payload.api_cost_usd)
        self.assertEqual(events[0].payload.retry_count, 0)

    async def test_cancelling_running_attempt_records_once_and_propagates(self):
        entered = asyncio.Event()
        model = _FakeModel([])

        async def hang(_):
            entered.set()
            await asyncio.Event().wait()

        model.structured = lambda schema: with_transient_retry(
            RunnableLambda(hang), max_retries=1, delay_seconds=0
        )
        runtime, events = _runtime(model)
        task = asyncio.create_task(
            invoke_structured_model(runtime, _Decision, [], node="cancel_test")
        )
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].payload.status, "error")
        self.assertEqual(events[0].payload.attempt, 1)
        self.assertEqual(events[0].payload.cost_status, "unavailable")

    async def test_trace_failure_never_retries_successful_provider_attempt(self):
        model = _FakeModel([self._response(), self._response()])
        structured = model.structured
        model.structured = lambda schema: with_transient_retry(
            structured(schema), max_retries=1, delay_seconds=0
        )
        runtime, _ = _runtime(model)

        async def fail_sink(_):
            raise TimeoutError("synthetic sink failure")

        runtime = AgentRuntime(
            context=runtime.context,
            model=model,
            trace=TraceRecorder(runtime.context, fail_sink),
            model_provider=runtime.model_provider,
            model_name=runtime.model_name,
        )
        with self.assertRaises(ToolError):
            await invoke_structured_model(runtime, _Decision, [], node="sink_test")
        self.assertEqual(len(model.calls), 1)

    async def test_concurrent_calls_keep_attempt_observers_isolated(self):
        first, second = await asyncio.gather(
            self._call([TimeoutError(), self._response()]),
            self._call([self._response()]),
        )
        self.assertEqual([e.payload.attempt for e in first[1]], [1, 2])
        self.assertEqual([e.payload.attempt for e in second[1]], [1])
        self.assertNotEqual(first[1][0].run_id, second[1][0].run_id)


class LangChainIntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_extraction_routes_to_plan_without_sending_pii(self) -> None:
        extraction = TripProfileExtraction.model_validate(
            {
                "destination_id": "da-lat",
                "requested_destination": "Đà Lạt",
                "start_date": date(2026, 12, 1),
                "end_date": date(2026, 12, 3),
                "travelers": {"adults": 2},
                "budget_vnd": {"total": 5_000_000},
            }
        )
        model = _FakeModel([_structured(extraction)])
        runtime, events = _runtime(model)

        result = await create_intake_agent(runtime).collect(
            "Đi Đà Lạt 1-3/12 cho 2 người, 5 triệu, email traveller@example.com"
        )

        self.assertIsNotNone(result.profile)
        assert result.profile is not None
        self.assertEqual(result.profile.route, "plan")
        sent = " ".join(str(message.content) for message in model.calls[0])
        self.assertNotIn("traveller@example.com", sent)
        self.assertIn("da-lat", sent)
        self.assertEqual([event.event_type for event in events], ["model_call"])
        self.assertEqual(events[0].node, "extract_profile")
        self.assertEqual(events[0].payload.provider, "openrouter")
        self.assertNotIn("traveller@example.com", events[0].model_dump_json())

    async def test_schema_errors_are_repaired_at_most_twice(self) -> None:
        model = _FakeModel([_structured(None, ValueError("bad json"))] * 3)
        runtime, events = _runtime(model)

        result = await create_intake_agent(runtime).collect("Trip details")

        self.assertIsNone(result.profile)
        assert result.error is not None
        self.assertEqual(result.error.code, "invalid_data")
        self.assertEqual(len(model.calls), 3)
        self.assertEqual(len(model.calls[1]), 3)
        self.assertEqual([event.payload.code for event in events], ["invalid_data"] * 3)

    async def test_provider_timeout_never_becomes_plan(self) -> None:
        model = _FakeModel([TimeoutError()])
        runtime, events = _runtime(model)

        result = await create_intake_agent(runtime).collect("Trip details")

        self.assertIsNone(result.profile)
        assert result.error is not None
        self.assertEqual(result.error.code, "timeout")
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(events[0].payload.code, "timeout")


if __name__ == "__main__":
    unittest.main()
