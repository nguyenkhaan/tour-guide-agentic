import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import yaml
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, ValidationError

from src.api.routes.destinations import get_destination_registry
from src.app import app
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.services.skill_registry import SkillRegistry
from src.services.trace import DatabaseTraceSink, RunContext, TraceEvent, TraceRecorder
from src.tools.contracts import SearchPoiInput, ToolError, WeatherInput
from src.tools.gemini_client import GeminiClient, PublicModelInput
from src.tools.http_client import ProviderHttpClient
from src.tools.poi_search import PoiSearch
from src.tools.tool_registry import ToolRegistry
from src.tools.weather_forecast import WEATHER_URL, WeatherForecast
from src.workflows.harness import Harness


def forecast_date():
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()


def weather_payload(day=None):
    day = day or forecast_date()
    return {
        "timezone": "Asia/Ho_Chi_Minh",
        "hourly_units": {"temperature_2m": "°C", "precipitation": "mm", "weather_code": "wmo code"},
        "hourly": {
            "time": [f"{day.isoformat()}T{hour:02}:00" for hour in range(24)],
            "temperature_2m": [22.0] * 24,
            "precipitation": [0.0] * 24,
            "weather_code": [1] * 24,
        },
    }


class SyntheticModelOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ready_for_validation: bool


def gemini_payload(content='{"ready_for_validation":true}'):
    return {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
        "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 5},
    }


def make_harness(destination_id, handler, events, actor="planner"):
    destinations = DestinationRegistry()
    http = ProviderHttpClient(httpx.MockTransport(handler), sleep=AsyncMock())
    weather = WeatherForecast(destinations, http)

    async def sink(event):
        events.append(event)

    return Harness(
        ToolRegistry(destinations, PoiSearch(destinations), weather),
        SkillRegistry(),
        GeminiClient(http),
        TraceRecorder(RunContext(trip_id=uuid4(), destination_id=destination_id), sink),
        actor,
    )


async def sample_run(destination_id):
    events = []

    def handler(request):
        if request.url.host == "api.open-meteo.com":
            return httpx.Response(200, json=weather_payload())
        return httpx.Response(200, json=gemini_payload())

    harness = make_harness(destination_id, handler, events)
    preparation = await harness.call_skill("itinerary-planning", forecast_date())
    with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
        result = await harness.call_model(preparation, SyntheticModelOutput)
    return preparation, result, events


class DestinationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "data"
        shutil.copytree(REPOSITORY_ROOT / "data", self.root)

    def change_manifest(self, **updates):
        path = self.root / "destinations/da-lat/manifest.yaml"
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        document.update(updates)
        path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")

    def test_catalog_excludes_disabled_destination_and_internal_paths(self):
        self.change_manifest(enabled=False)
        registry = DestinationRegistry(self.root)
        self.assertEqual([item.destination_id for item in registry.catalog()], ["nha-trang"])
        with self.assertRaises(ValueError):
            registry.get("da-lat")
        app.dependency_overrides[get_destination_registry] = lambda: registry
        self.addCleanup(app.dependency_overrides.clear)
        response = TestClient(app).get("/api/destinations")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()["items"][0]),
            {"destination_id", "name_vi", "name_en", "timezone", "data_version"},
        )

    def test_invalid_namespace_timezone_bounds_and_escaping_paths_fail_closed(self):
        for update in (
            {"destination_id": "other"},
            {"timezone": "invalid/zone"},
            {"bounds": {"north": 0, "south": 1, "west": 0, "east": 1}},
            {"poi_path": "../../../outside.yaml"},
            {"enabled": "true"},
        ):
            with self.subTest(update=update):
                original = (self.root / "destinations/da-lat/manifest.yaml").read_text(
                    encoding="utf-8"
                )
                self.change_manifest(**update)
                with self.assertRaises(ValueError):
                    DestinationRegistry(self.root)
                (self.root / "destinations/da-lat/manifest.yaml").write_text(
                    original, encoding="utf-8"
                )

    def test_missing_or_malformed_manifests_return_safe_unavailable(self):
        with patch(
            "src.api.routes.destinations.DestinationRegistry",
            side_effect=yaml.YAMLError("private-value"),
        ):
            response = TestClient(app).get("/api/destinations")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
        self.assertNotIn("private-value", response.text)
        with self.assertRaises(ValueError):
            DestinationRegistry(self.root / "absent")

    def test_enabled_manifest_rejects_missing_or_wrong_type_resources(self):
        path = self.root / "destinations/da-lat/manifest.yaml"
        original = path.read_bytes()
        for field, value in (
            ("poi_path", "missing-pois.yaml"),
            ("poi_path", "corpus/"),
            ("restrictions_path", "missing-restrictions.yaml"),
            ("sources_path", "missing-sources.yaml"),
            ("corpus_path", "missing-corpus/"),
            ("corpus_path", "pois.yaml"),
        ):
            with self.subTest(field=field, value=value):
                path.write_bytes(original)
                self.change_manifest(**{field: value})
                with self.assertRaisesRegex(ValueError, field):
                    DestinationRegistry(self.root)

    def test_catalog_returns_safe_error_when_enabled_poi_file_is_missing(self):
        self.change_manifest(poi_path="missing-pois.yaml")
        with patch(
            "src.api.routes.destinations.DestinationRegistry",
            lambda: DestinationRegistry(self.root),
        ):
            response = TestClient(app).get("/api/destinations")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Destination catalog is unavailable")

    def test_current_manifests_remain_available(self):
        registry = DestinationRegistry(self.root)
        self.assertEqual(
            [item.destination_id for item in registry.catalog()], ["da-lat", "nha-trang"]
        )

    def test_openapi_catalog_contract(self):
        schema = app.openapi()
        responses = schema["paths"]["/api/destinations"]["get"]["responses"]
        self.assertEqual(
            responses["200"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/DestinationCatalogResponse",
        )
        self.assertEqual(
            responses["503"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorEnvelope",
        )


class PoiTests(unittest.IsolatedAsyncioTestCase):
    async def test_ps125_demo_pois_resolve_to_reviewed_sources(self):
        data = REPOSITORY_ROOT / "data"
        seed = yaml.safe_load((data / "ps1.2.5-seed.yaml").read_text(encoding="utf-8"))
        inventory = yaml.safe_load((data / "sources/inventory.yaml").read_text(encoding="utf-8"))
        sources = {source["source_id"]: source for source in inventory["sources"]}
        search = PoiSearch(DestinationRegistry())

        self.assertEqual(set(seed["destinations"]), {"da-lat", "nha-trang"})
        for destination_id, selection in seed["destinations"].items():
            with self.subTest(destination=destination_id):
                result = await search(SearchPoiInput(destination_id=destination_id, limit=30))
                pois = {poi.poi_id: poi for poi in result.items}
                self.assertGreaterEqual(len(selection["pois"]), 5)
                reviewed = [sources[source_id] for source_id in selection["reviewed_source_ids"]]
                self.assertGreaterEqual(len({source["url"] for source in reviewed}), 10)
                for source in reviewed:
                    self.assertEqual(source["destination_id"], destination_id)
                    self.assertEqual(source["status"], "approved")
                    self.assertTrue(source["reviewer"])

                for poi_id, source_id in selection["pois"].items():
                    poi, source = pois[poi_id], sources[source_id]
                    self.assertEqual(poi.destination_id, destination_id)
                    self.assertEqual(source["destination_id"], destination_id)
                    self.assertEqual(source["status"], "approved")
                    self.assertTrue(source["reviewer"])
                    self.assertEqual(str(poi.source_url), source["url"])
                    self.assertEqual(poi.license, source["license"])
                    if poi.ticket_price_vnd is not None:
                        self.assertIn("ticket_price_vnd", source["extracted_fields"])
                    if poi.opening_hours is not None:
                        self.assertIn("opening_hours", source["extracted_fields"])

    async def test_search_filters_preserve_sources_nulls_and_destination(self):
        search = PoiSearch(DestinationRegistry())
        result = await search(SearchPoiInput(destination_id="da-lat", query="ga da lat"))
        station = next(item for item in result.items if item.poi_id == "da-lat:poi:002")
        self.assertIsNone(station.ticket_price_vnd)
        self.assertEqual(station.price_status, "unverified")
        self.assertIsNotNone(station.source_url)
        railway = await search(SearchPoiInput(destination_id="da-lat", query="railway"))
        self.assertEqual([item.poi_id for item in railway.items], ["da-lat:poi:002"])
        for destination_id in ("da-lat", "nha-trang"):
            result = await search(SearchPoiInput(destination_id=destination_id, limit=2))
            self.assertLessEqual(len(result.items), 2)
            self.assertTrue(
                all(
                    item.destination_id == destination_id
                    and item.poi_id.startswith(destination_id + ":poi:")
                    for item in result.items
                )
            )
        self.assertEqual(
            (await search(SearchPoiInput(destination_id="da-lat", query="no-match-xyz"))).items, ()
        )
        tagged = await search(SearchPoiInput(destination_id="da-lat", tags=("history",)))
        self.assertTrue(tagged.items)
        self.assertTrue(all("history" in item.tags for item in tagged.items))

    async def test_corrupt_cross_destination_seed_and_duplicate_ids_are_rejected(self):
        for change in (
            {"destination_id": "nha-trang"},
            {"poi_id": "nha-trang:poi:001"},
            {"ticket_price_vnd": -1},
        ):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary) / "data"
                shutil.copytree(REPOSITORY_ROOT / "data", root)
                path = root / "destinations/da-lat/pois.yaml"
                document = yaml.safe_load(path.read_text(encoding="utf-8"))
                document["pois"][0].update(change)
                path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
                with self.assertRaises(ToolError) as caught:
                    await PoiSearch(DestinationRegistry(root))(
                        SearchPoiInput(destination_id="da-lat")
                    )
                self.assertEqual(caught.exception.code, "invalid_data")


class HttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_retries_only_once(self):
        attempts = []

        def handler(request):
            attempts.append(request)
            self.assertEqual(request.extensions["timeout"]["read"], 10)
            raise httpx.ReadTimeout("secret-upstream-error", request=request)

        http = ProviderHttpClient(httpx.MockTransport(handler))
        with self.assertRaises(ToolError) as caught:
            await http.request("GET", WEATHER_URL, source="open-meteo")
        self.assertEqual(len(attempts), 2)
        self.assertEqual(caught.exception.code, "timeout")
        self.assertNotIn("secret", str(caught.exception.as_dict()))

    async def test_retry_after_short_delay_and_persistent_rate_limit(self):
        for statuses in ([429, 200], [503, 200], [429, 429]):
            calls = []
            sleep = AsyncMock()

            def handler(request):
                status = statuses[len(calls)]
                calls.append(request)
                return httpx.Response(status, json={}, headers={"Retry-After": "2"})

            http = ProviderHttpClient(httpx.MockTransport(handler), sleep)
            if statuses[-1] == 200:
                self.assertEqual(await http.request("GET", WEATHER_URL, source="weather"), {})
            else:
                with self.assertRaises(ToolError):
                    await http.request("GET", WEATHER_URL, source="weather")
            self.assertEqual(len(calls), 2)
            sleep.assert_awaited_once_with(2)

    async def test_long_retry_after_returns_unavailable_without_early_retry(self):
        handler = unittest.mock.Mock(
            return_value=httpx.Response(429, headers={"Retry-After": "60"})
        )
        with self.assertRaises(ToolError):
            await ProviderHttpClient(httpx.MockTransport(handler)).request(
                "GET", WEATHER_URL, source="weather"
            )
        self.assertEqual(handler.call_count, 1)

    async def test_unallowlisted_urls_and_redirects_are_never_followed(self):
        handler = unittest.mock.Mock(
            return_value=httpx.Response(302, headers={"Location": "http://localhost/private"})
        )
        http = ProviderHttpClient(httpx.MockTransport(handler))
        for url in (
            "http://api.open-meteo.com/v1/forecast",
            "https://localhost/v1/forecast",
            WEATHER_URL + "?key=secret",
            "https://api.open-meteo.com/private",
        ):
            with self.assertRaises(ToolError) as caught:
                await http.request("GET", url, source="weather")
            self.assertEqual(caught.exception.code, "permission_denied")
        handler.assert_not_called()
        with self.assertRaises(ToolError):
            await http.request("GET", WEATHER_URL, source="weather")
        self.assertEqual(handler.call_count, 1)

    async def test_nontransient_and_malformed_payload_do_not_retry(self):
        for response in (
            httpx.Response(400, text="private"),
            httpx.Response(200, text="not-json"),
            httpx.Response(200, json=[]),
        ):
            handler = unittest.mock.Mock(return_value=response)
            with self.assertRaises(ToolError):
                await ProviderHttpClient(httpx.MockTransport(handler)).request(
                    "GET", WEATHER_URL, source="weather"
                )
            self.assertEqual(handler.call_count, 1)


class WeatherTests(unittest.IsolatedAsyncioTestCase):
    async def test_public_coordinates_cache_expiry_and_destination_isolation(self):
        calls = []
        clock = [0]

        def handler(request):
            calls.append(request)
            self.assertEqual(request.url.params["timezone"], "Asia/Ho_Chi_Minh")
            return httpx.Response(200, json=weather_payload())

        weather = WeatherForecast(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(handler)),
            lambda: clock[0],
        )
        request = WeatherInput(destination_id="da-lat", date=forecast_date())
        first = await weather(request)
        cached = await weather(request)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(first.hours), 24)
        self.assertIsNotNone(cached.cache_at)
        await weather(WeatherInput(destination_id="nha-trang", date=forecast_date()))
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0].url.params["latitude"], calls[1].url.params["latitude"])
        clock[0] = 1800
        await weather(request)
        self.assertEqual(len(calls), 3)

    async def test_stale_cache_never_masks_provider_failure(self):
        clock = [0]
        fail = [False]

        def handler(request):
            if fail[0]:
                raise httpx.ReadTimeout("timeout", request=request)
            return httpx.Response(200, json=weather_payload())

        weather = WeatherForecast(
            DestinationRegistry(),
            ProviderHttpClient(httpx.MockTransport(handler)),
            lambda: clock[0],
        )
        request = WeatherInput(destination_id="da-lat", date=forecast_date())
        await weather(request)
        fail[0] = True
        clock[0] = 1801
        with self.assertRaises(ToolError):
            await weather(request)

    async def test_anomalous_missing_units_duplicate_hours_and_partial_data_rejected(self):
        for field, value in (
            ("temperature_2m", [48] * 24),
            ("precipitation", [-1] * 24),
            ("weather_code", [True] * 24),
            ("weather_code", [4] * 24),
            ("time", ["2026-01-01T00:00"] * 24),
            ("temperature_2m", [22] * 23),
        ):
            payload = weather_payload()
            payload["hourly"][field] = value
            weather = WeatherForecast(
                DestinationRegistry(),
                ProviderHttpClient(
                    httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
                ),
            )
            with self.subTest(field=field, value=value[0]), self.assertRaises(ToolError) as caught:
                await weather(WeatherInput(destination_id="da-lat", date=forecast_date()))
            self.assertEqual(caught.exception.code, "invalid_data")

    async def test_unsupported_destinations_and_out_of_horizon_do_not_call_http(self):
        handler = unittest.mock.Mock()
        weather = WeatherForecast(
            DestinationRegistry(), ProviderHttpClient(httpx.MockTransport(handler))
        )
        for destination_id, day in (
            ("other", forecast_date()),
            ("da-lat", forecast_date() + timedelta(days=16)),
        ):
            with self.assertRaises(ToolError):
                await weather(WeatherInput(destination_id=destination_id, date=day))
        handler.assert_not_called()


class GeminiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.facts = PublicModelInput(
            destination_id="da-lat", poi_ids=("da-lat:poi:001",), weather_status="available"
        )

    async def test_schema_sent_secret_in_header_and_provider_usage_preserved(self):
        calls = []

        def handler(request):
            calls.append(request)
            body = json.loads(request.content)
            self.assertEqual(
                body["generationConfig"]["responseJsonSchema"],
                SyntheticModelOutput.model_json_schema(),
            )
            self.assertEqual(request.headers["x-goog-api-key"], "synthetic-test-only")
            self.assertNotIn("synthetic-test-only", str(request.url) + request.content.decode())
            return httpx.Response(200, json=gemini_payload())

        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
            result = await GeminiClient(ProviderHttpClient(httpx.MockTransport(handler))).generate(
                self.facts, SyntheticModelOutput
            )
        self.assertTrue(result.output.ready_for_validation)
        self.assertEqual(result.input_tokens, 20)
        self.assertEqual(result.token_source, "provider")
        self.assertEqual(len(calls), 1)

    async def test_invalid_output_blocked_output_and_missing_usage(self):
        for payload in (
            gemini_payload("not json"),
            gemini_payload('{"other":true}'),
            {"candidates": []},
            {"candidates": ["unexpected"]},
        ):
            with (
                self.subTest(payload=payload),
                patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}),
            ):
                with self.assertRaises(ToolError) as caught:
                    await GeminiClient(
                        ProviderHttpClient(
                            httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
                        )
                    ).generate(self.facts, SyntheticModelOutput)
                self.assertEqual(caught.exception.code, "invalid_data")
        payload = gemini_payload()
        del payload["usageMetadata"]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
            result = await GeminiClient(
                ProviderHttpClient(
                    httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
                )
            ).generate(self.facts, SyntheticModelOutput)
        self.assertIsNone(result.input_tokens)
        self.assertEqual(result.token_source, "unavailable")

    async def test_missing_key_and_private_or_cross_destination_input_never_sent(self):
        handler = unittest.mock.Mock()
        client = GeminiClient(ProviderHttpClient(httpx.MockTransport(handler)))
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaises(ToolError):
                await client.generate(self.facts, SyntheticModelOutput)
        with self.assertRaises(ValidationError):
            PublicModelInput(
                destination_id="da-lat", poi_ids=(), weather_status="available", health="private"
            )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-only"}):
            for poi_id in ("nha-trang:poi:001", "da-lat:poi:001\nprivate-health"):
                with self.assertRaises(ToolError):
                    await client.generate(
                        self.facts.model_copy(update={"poi_ids": (poi_id,)}), SyntheticModelOutput
                    )
        handler.assert_not_called()


class SkillTests(unittest.TestCase):
    def test_reviewed_contract_is_complete_and_unknown_skill_denied(self):
        contracts = SkillRegistry().check_all()
        self.assertEqual(contracts[0].name, "itinerary-planning")
        for name in ("other", "../itinerary-planning", "/tmp/skill"):
            with self.assertRaises(ToolError) as caught:
                SkillRegistry().load(name)
            self.assertEqual(caught.exception.code, "permission_denied")

    def test_missing_section_extra_script_and_executable_text_rejected(self):
        for scenario in ("missing_section", "script", "executable", "missing_schema"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                directory = root / "itinerary-planning"
                shutil.copytree(REPOSITORY_ROOT / "skills/itinerary-planning", directory)
                path = directory / "SKILL.md"
                if scenario == "missing_section":
                    path.write_text(
                        path.read_text(encoding="utf-8").replace("## Final check", "## Missing"),
                        encoding="utf-8",
                    )
                elif scenario == "script":
                    (directory / "run.py").write_text("pass", encoding="utf-8")
                elif scenario == "executable":
                    path.write_text(
                        path.read_text(encoding="utf-8") + "\n```powershell\nwhoami\n```",
                        encoding="utf-8",
                    )
                else:
                    contract = json.loads((directory / "contract.json").read_text(encoding="utf-8"))
                    contract["input_schema"] = {}
                    (directory / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
                with self.assertRaises(ToolError) as caught:
                    SkillRegistry(root).load("itinerary-planning")
                self.assertEqual(caught.exception.code, "invalid_data")


class HarnessTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_tools_one_skill_one_model_for_both_destinations(self):
        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                preparation, result, events = await sample_run(destination_id)
                self.assertEqual(preparation.destination_id, destination_id)
                self.assertTrue(result.ready_for_validation)
                self.assertEqual(
                    [event.event_type for event in events], ["tool", "tool", "skill", "model"]
                )
                self.assertEqual(len({event.run_id for event in events}), 1)
                self.assertEqual(len({event.trip_id for event in events}), 1)
                self.assertTrue(
                    all(
                        event.destination_id == destination_id and event.status == "success"
                        for event in events
                    )
                )

    async def test_unallowlisted_tool_skill_and_cross_destination_calls_denied_and_traced(self):
        events = []
        handler = unittest.mock.Mock()
        harness = make_harness("da-lat", handler, events)
        for name, arguments in (
            ("arbitrary-secret-command", {}),
            ("confirm_booking", {}),
            ("search_poi", {"destination_id": "nha-trang"}),
            ("search_poi", {"destination_id": "da-lat", "limit": 1000}),
        ):
            with self.assertRaises(ToolError):
                await harness.call_tool(name, arguments)
        with self.assertRaises(ToolError):
            await harness.call_skill("private-health-skill", forecast_date())
        self.assertEqual(len(events), 5)
        self.assertTrue(all(event.status == "error" for event in events))
        serialized = "".join(event.model_dump_json() for event in events)
        self.assertNotIn("arbitrary-secret-command", serialized)
        self.assertNotIn("private-health", serialized)
        handler.assert_not_called()

    async def test_reviewer_only_receives_read_tools_and_cannot_invoke_planning_skill(self):
        events = []
        harness = make_harness("da-lat", unittest.mock.Mock(), events, "safety_reviewer")
        await harness.call_tool("search_poi", {"destination_id": "da-lat"})
        for name in ("memory_write", "state_write", "confirm_booking", "cancel_booking"):
            with self.assertRaises(ToolError):
                await harness.call_tool(name, {})
        with self.assertRaises(ToolError):
            await harness.call_skill("itinerary-planning", forecast_date())

    async def test_weather_failure_keeps_poi_facts_and_explicit_unavailable(self):
        events = []

        def handler(request):
            raise httpx.ReadTimeout("private-health-secret-11.123456", request=request)

        result = await make_harness("da-lat", handler, events).call_skill(
            "itinerary-planning", forecast_date()
        )
        self.assertTrue(result.poi_ids)
        self.assertEqual(result.weather_status, "unavailable")
        self.assertEqual(events[1].code, "timeout")
        self.assertNotIn("private-health", "".join(event.model_dump_json() for event in events))

    async def test_trace_omits_raw_arguments_results_and_injection_content(self):
        events = []
        harness = make_harness("da-lat", unittest.mock.Mock(), events)
        private = "approval-token-private-health-11.123456-108.123456"
        await harness.call_tool("search_poi", {"destination_id": "da-lat", "query": private})
        serialized = "".join(event.model_dump_json() for event in events)
        self.assertNotIn(private, serialized)
        self.assertNotIn("arguments", serialized)
        self.assertNotIn("result", serialized)
        with self.assertRaises(ValidationError):
            TraceEvent(**events[0].model_dump(), arguments_redacted={"secret": private})


class TracePersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_destination_and_retention_bound_on_insert_without_commit(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(rowcount=1)))
        context = RunContext(trip_id=uuid4(), destination_id="da-lat")
        event = TraceEvent(
            **context.model_dump(),
            duration_ms=1,
            event_type="tool",
            status="success",
            tool_name="search_poi",
        )
        await DatabaseTraceSink(session, "validated-jwt-subject")(event)
        statement, parameters = session.execute.await_args.args
        sql = str(statement)
        self.assertIn("user_id = :user_id", sql)
        self.assertIn("destination_id = :destination_id", sql)
        self.assertIn("trip_id = :trip_id", sql)
        self.assertEqual(parameters["user_id"], "validated-jwt-subject")
        self.assertEqual(parameters["expires_at"] - event.timestamp, timedelta(days=14))

    async def test_cross_owner_or_destination_insert_rejected(self):
        session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(rowcount=0)))
        event = TraceEvent(
            run_id=uuid4(),
            trip_id=uuid4(),
            destination_id="nha-trang",
            duration_ms=1,
            event_type="tool",
            status="success",
        )
        with self.assertRaises(ToolError) as caught:
            await DatabaseTraceSink(session, "different-owner")(event)
        self.assertEqual(caught.exception.code, "permission_denied")
