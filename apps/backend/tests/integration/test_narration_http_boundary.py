"""Real JWT/SQL/HTTP/graph integration; controlled external transport failures."""

import asyncio
import json
import unittest

import httpx

from src.core.setting import get_settings
from tests.narration_http_server import create_test_app


class NarrationHttpBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not get_settings().test_database_url:
            self.skipTest("Set TEST_DATABASE_URL to run PostgreSQL integration")
        self.app = create_test_app()
        self.lifespan = self.app.router.lifespan_context(self.app)
        await self.lifespan.__aenter__()
        self.addAsyncCleanup(self.lifespan.__aexit__, None, None, None)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        await self.login("traveler@example.test")
        response = await self.client.post("/api/agent-sessions", json={"destination_id": "da-lat"})
        self.assertEqual(response.status_code, 201)
        self.session_id = response.json()["agent_session_id"]

    async def login(self, email):
        result = await self.client.post(
            "/api/auth/login", json={"email": email, "password": "synthetic-password-123"}
        )
        self.assertEqual(result.status_code, 200)
        self.client.headers["Authorization"] = "Bearer " + result.json()["access_token"]

    async def run_case(self, case="valid", question="When was Ga Đà Lạt completed?", **overrides):
        await self.client.post("/__test__/case", json={"case": case})
        started = await self.client.post(
            "/api/narration/runs",
            json={
                "destination_id": "da-lat",
                "agent_session_id": self.session_id,
                "question": question,
                "poi_ids": ["da-lat:poi:002"],
                **overrides,
            },
        )
        if started.status_code != 202:
            return started, None
        run_id = started.json()["run_id"]
        for _ in range(150):
            response = await self.client.get(
                f"/api/narration/runs/{run_id}", params={"destination_id": "da-lat"}
            )
            body = response.json()
            if body["status"] != "running":
                self.assertIsNotNone(body["result"], "Worker must return a typed narration result")
                return started, body
            await asyncio.sleep(0.03)
        self.fail("Narration job did not finish")

    async def test_real_sql_persistence_trace_citations_and_no_answer(self):
        for language, question in (
            ("vi", "Ga Đà Lạt hoàn thành năm nào?"),
            ("en", "When was Ga Đà Lạt completed?"),
        ):
            _, job = await self.run_case(question=question)
            self.assertEqual(job["result"]["status"], "completed")
            self.assertEqual(job["result"]["language"], language)
            self.assertIn("1938", job["result"]["answer"])
            self.assertTrue(job["result"]["citations"][0]["source_url"].startswith("https://"))
            stages = [item["stage"] for item in job["progress"]]
            self.assertIn("checking_citation", stages)
        _, job = await self.run_case("no_answer", "An unknown fact about Ga Đà Lạt?")
        self.assertEqual(job["result"]["status"], "insufficient_evidence")
        self.assertFalse(job["result"]["citations"])
        messages = (
            await self.client.get(f"/api/agent-sessions/{self.session_id}/messages")
        ).json()["items"]
        self.assertEqual(len(messages), 6)
        self.assertFalse(messages[-1]["citations_json"])
        audit = (await self.client.get("/__test__/audit")).json()
        self.assertTrue(audit["trace"])
        self.assertTrue(all(row["destination_id"] == "da-lat" for row in audit["trace"]))
        self.assertEqual(
            {row["node"] for row in audit["trace"]}
            & {"narration_retrieve", "narration_generate", "narration_check"},
            {"narration_retrieve", "narration_generate", "narration_check"},
        )

    async def test_auto_and_knowledge_place_questions_preserve_verified_citations(self):
        for intent in ("auto", "knowledge"):
            with self.subTest(intent=intent):
                _, job = await self.run_case(intent=intent)
                answer = job["result"]
                self.assertEqual(answer["status"], "completed")
                self.assertTrue(answer["citations"])
                self.assertTrue(
                    all(item["source_type"] == "knowledge" for item in answer["citations"])
                )
                self.assertIsNone(answer.get("plan_proposal"))
                self.assertFalse(answer.get("created_plans"))

    async def test_faults_and_foreign_evidence_never_publish_unverified_answer(self):
        for case, expected in (
            ("qdrant_timeout", "provider_unavailable"),
            ("embedding_429", "provider_unavailable"),
            ("model_429", "provider_unavailable"),
            ("checker_failure", "generation_failed"),
            ("foreign_hit", "insufficient_evidence"),
            ("foreign_citation", "insufficient_evidence"),
        ):
            with self.subTest(case=case):
                _, job = await self.run_case(case)
                result = job["result"]
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["citations"])
                self.assertNotIn("1938", result["answer"] or "")
        audit = (await self.client.get("/__test__/audit")).json()
        errors = [(row["node"], row["payload"].get("code")) for row in audit["trace"]]
        self.assertIn(("narration_retrieve", "timeout"), errors)

    async def test_owner_destination_and_job_replay_are_isolated(self):
        started, job = await self.run_case(client_turn_id="synthetic-http-turn-1")
        again, _ = await self.run_case(client_turn_id="synthetic-http-turn-1")
        self.assertEqual(started.json()["run_id"], again.json()["run_id"])
        run_id = started.json()["run_id"]
        bad, _ = await self.run_case(poi_ids=["nha-trang:poi:005"])
        self.assertEqual(bad.status_code, 422)
        wrong_city = await self.client.get(
            f"/api/narration/runs/{run_id}", params={"destination_id": "nha-trang"}
        )
        self.assertEqual(wrong_city.status_code, 404)
        await self.login("other@example.test")
        for path in (
            f"/api/narration/runs/{run_id}?destination_id=da-lat",
            f"/api/agent-sessions/{self.session_id}/messages",
        ):
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 404)
            self.assertNotIn("1938", response.text)
        denied, _ = await self.run_case()
        self.assertEqual(denied.status_code, 404)

    async def test_coordinate_redaction_reaches_embedding_model_storage_and_trace(self):
        latitude, longitude = str(10 + 123456 / 1_000_000), str(100 + 654321 / 1_000_000)
        _, job = await self.run_case(
            question=f"Ga Đà Lạt hoàn thành năm nào? {latitude}, {longitude}"
        )
        self.assertEqual(job["result"]["status"], "completed")
        audit = (await self.client.get("/__test__/audit")).json()
        history = (await self.client.get(f"/api/agent-sessions/{self.session_id}/messages")).json()
        self.assertFalse(audit["model_input_contains_location"])
        for body in (audit, history, job):
            content = json.dumps(body)
            self.assertNotIn(latitude, content)
            self.assertNotIn(longitude, content)
