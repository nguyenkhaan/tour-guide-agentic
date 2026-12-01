import json
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.modules.auth.auth_dto import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
)
from src.modules.conversation.agent_session_dto import (
    AgentSessionResponse,
    CreateAgentSessionRequest,
    verify_agent_session_binding,
)
from src.modules.conversation.message_dto import CreateMessageRequest, MessageResponse
from src.modules.trip_profile.trip_profile_request_dto import (
    CreateTripProfileRequest,
    UpdateTripProfileRequest,
)
from src.modules.trip_profile.trip_profile_response_dto import TripProfileResponse
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile

# Giá trị giả cho test DTO auth, không phải token thật.
SYNTHETIC_REFRESH_VALUE = "refresh-token-value-123456"
SYNTHETIC_ACCESS_VALUE = "jwt-access-token"


class TripProfileDtoTests(unittest.TestCase):
    def test_selected_calendar_dates_are_validated_on_create_and_update(self) -> None:
        for dto, base in (
            (CreateTripProfileRequest, {"request_text": "Synthetic request"}),
            (
                UpdateTripProfileRequest,
                {
                    "request_text": "Synthetic request",
                    "destination_id": "da-lat",
                    "expected_version": 1,
                },
            ),
        ):
            with self.subTest(dto=dto.__name__):
                body = dto.model_validate(
                    {**base, "start_date": "2026-11-13", "end_date": "2026-11-17"}
                )
                self.assertEqual(body.start_date, date(2026, 11, 13))
                for dates in (
                    {"start_date": "2026-11-13"},
                    {"end_date": "2026-11-15"},
                    {"start_date": "2026-11-15", "end_date": "2026-11-13"},
                    {"start_date": "2026-11-13", "end_date": "2026-11-18"},
                    {"start_date": "2026-02-30", "end_date": "2026-03-01"},
                ):
                    with self.subTest(dates=dates), self.assertRaises(ValidationError):
                        dto.model_validate({**base, **dates})

    def test_valid_da_lat_and_nha_trang_profiles_route_to_plan(self) -> None:
        da_lat_profile = TripProfile(
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 22),
            travelers=Travelers(adults=2, children=[7], mobility_notes="Có xe đẩy trẻ em"),
            budget_vnd=BudgetVnd(total=8_500_000, includes=["stay", "food", "tickets"]),
            interests=["nature", "food", "cafe"],
            pace="relaxed",
            language="vi",
            hard_constraints=["Tránh leo dốc cao quanh Hồ Xuân Hương"],
            missing_info=[],
            route="plan",
        )
        nha_trang_profile = TripProfile(
            destination_id="nha-trang",
            requested_destination="Nha Trang",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 4),
            travelers=Travelers(adults=4, children=[5, 10]),
            budget_vnd=BudgetVnd(
                total=15_000_000, includes=["stay", "food", "tickets", "transport"]
            ),
            interests=["beach", "food", "family"],
            pace="moderate",
            language="en",
            hard_constraints=["No spicy seafood", "Must visit Tháp Bà Ponagar"],
            missing_info=[],
            route="plan",
        )

        self.assertEqual(da_lat_profile.destination_id, "da-lat")
        self.assertEqual(da_lat_profile.route, "plan")
        self.assertEqual(nha_trang_profile.destination_id, "nha-trang")
        self.assertEqual(nha_trang_profile.route, "plan")

    def test_missing_date_or_budget_routes_to_ask_user_without_guessed_defaults(self) -> None:
        missing_dates_and_budget = TripProfile(
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            start_date=None,
            end_date=None,
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=None, includes=["food", "stay"]),
            interests=["nature", "photography"],
            pace="relaxed",
            language="vi",
            hard_constraints=[],
            missing_info=["start_date", "end_date", "budget_vnd"],
            route="ask_user",
        )

        self.assertEqual(missing_dates_and_budget.route, "ask_user")
        self.assertIsNone(missing_dates_and_budget.start_date)
        self.assertIsNone(missing_dates_and_budget.end_date)
        self.assertIsNone(missing_dates_and_budget.budget_vnd.total)
        self.assertEqual(
            missing_dates_and_budget.missing_info,
            ["start_date", "end_date", "budget_vnd"],
        )

        with self.assertRaises(ValidationError):
            TripProfile(
                destination_id="da-lat",
                requested_destination="Đà Lạt",
                start_date=None,
                end_date=None,
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=None),
                missing_info=[],
                route="plan",
            )

    def test_duration_conflict_stays_in_extraction_state_and_public_limits_are_enforced(
        self,
    ) -> None:
        extraction = TripProfileExtraction(
            stated_duration_days=2,
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 23),
        )
        self.assertEqual(extraction.stated_duration_days, 2)

        with self.assertRaises(ValidationError):
            TripProfile(
                destination_id="da-lat",
                requested_destination="Đà Lạt",
                start_date=date(2026, 11, 25),
                end_date=date(2026, 11, 20),
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=5_000_000),
                missing_info=[],
                route="plan",
            )

        with self.assertRaises(ValidationError):
            Travelers(adults=4, children=[4, 8, 12])

        with self.assertRaises(ValidationError):
            TripProfile(
                destination_id="nha-trang",
                requested_destination="Nha Trang",
                start_date=date(2026, 11, 10),
                end_date=date(2026, 11, 16),
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=10_000_000),
                missing_info=[],
                route="plan",
            )

    def test_out_of_scope_destination_routes_to_unsupported(self) -> None:
        unsupported_profile = TripProfile(
            destination_id=None,
            requested_destination="Bangkok",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 12),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=12_000_000),
            language="en",
            missing_info=[],
            route="unsupported",
        )

        self.assertIsNone(unsupported_profile.destination_id)
        self.assertEqual(unsupported_profile.requested_destination, "Bangkok")
        self.assertEqual(unsupported_profile.route, "unsupported")

        with self.assertRaises(ValidationError):
            TripProfile(
                destination_id="bangkok",
                requested_destination="Bangkok",
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 12),
                travelers=Travelers(adults=2),
                budget_vnd=BudgetVnd(total=12_000_000),
                missing_info=[],
                route="plan",
            )

    def test_vietnamese_english_and_accented_proper_nouns_are_preserved(self) -> None:
        vi_profile = TripProfile(
            destination_id="da-lat",
            requested_destination="Thành phố Đà Lạt",
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 21),
            travelers=Travelers(adults=2, mobility_notes="Người lớn tuổi đi chậm"),
            budget_vnd=BudgetVnd(total=6_000_000, includes=["stay", "food"]),
            language="vi",
            hard_constraints=[
                "Gần Hồ Xuân Hương và Chợ Đêm Đà Lạt",
                "Không đi Đỉnh Langbiang vào buổi tối",
            ],
            missing_info=[],
            route="plan",
        )
        en_profile = TripProfile(
            destination_id="nha-trang",
            requested_destination="Nha Trang, Khánh Hòa",
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 22),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=9_000_000, includes=["stay", "food", "tickets"]),
            language="en",
            hard_constraints=["Visit Tháp Bà Ponagar and Hòn Chồng before noon"],
            missing_info=[],
            route="plan",
        )

        self.assertEqual(vi_profile.language, "vi")
        self.assertIn("Hồ Xuân Hương", vi_profile.hard_constraints[0])
        self.assertEqual(en_profile.language, "en")
        self.assertIn("Tháp Bà Ponagar", en_profile.hard_constraints[0])

    def test_request_and_response_dtos_reject_user_id_and_support_agent_session_id(self) -> None:
        session_id = uuid4()
        trip_id = uuid4()
        run_id = uuid4()

        create_req = CreateTripProfileRequest(
            request_text="Cho mình đi Đà Lạt 3 ngày 2 người ngân sách 7 triệu",
            destination_id="da-lat",
            language="vi",
            agent_session_id=session_id,
        )
        self.assertEqual(create_req.destination_id, "da-lat")
        self.assertEqual(create_req.agent_session_id, session_id)
        self.assertNotIn("user_id", create_req.model_dump())

        with self.assertRaises(ValidationError):
            CreateTripProfileRequest(
                request_text="Cho mình đi Bangkok",
                destination_id="bangkok",
            )

        with self.assertRaises(ValidationError):
            CreateTripProfileRequest.model_validate(
                {
                    "request_text": "Đi Đà Lạt",
                    "user_id": "spoofed-user-id",
                }
            )

        update_req = UpdateTripProfileRequest(
            destination_id="da-lat",
            expected_version=1,
            request_text="Bổ sung ngày đi từ 20/11 đến 22/11",
            title="Chuyến đi Đà Lạt",
            agent_session_id=session_id,
        )
        self.assertEqual(update_req.expected_version, 1)
        self.assertEqual(update_req.destination_id, "da-lat")
        self.assertEqual(update_req.title, "Chuyến đi Đà Lạt")
        self.assertNotIn("user_id", update_req.model_dump())

        with self.assertRaises(ValidationError):
            UpdateTripProfileRequest(destination_id="da-lat", expected_version=1)

        with self.assertRaises(ValidationError):
            UpdateTripProfileRequest.model_validate(
                {
                    "destination_id": "da-lat",
                    "expected_version": 1,
                    "request_text": "Cập nhật ngân sách 10 triệu",
                    "user_id": "spoofed-user-id",
                }
            )

        profile = TripProfile(
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            start_date=None,
            end_date=None,
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=7_000_000),
            missing_info=["start_date", "end_date"],
            route="ask_user",
        )
        response = TripProfileResponse(
            trip_id=trip_id,
            run_id=run_id,
            agent_session_id=session_id,
            destination_id="da-lat",
            status="clarifying",
            version=1,
            profile=profile,
            clarification_questions=[
                "Bạn dự định khởi hành ngày nào?",
                "Ngày kết thúc chuyến đi là ngày nào?",
            ],
        )
        self.assertEqual(response.agent_session_id, session_id)
        self.assertNotIn("user_id", response.model_dump())

        with self.assertRaises(ValidationError):
            TripProfileResponse.model_validate(
                {
                    **response.model_dump(),
                    "user_id": "spoofed-user-id",
                }
            )

        with self.assertRaises(ValidationError):
            TripProfileResponse(
                trip_id=trip_id,
                run_id=run_id,
                agent_session_id=session_id,
                destination_id="da-lat",
                status="clarifying",
                version=1,
                profile=profile,
                clarification_questions=["Q1?", "Q2?", "Q3?", "Q4?"],
            )

    def test_verify_agent_session_binding_checks_owner_and_destination(self) -> None:
        verify_agent_session_binding(
            authenticated_subject="user-jwt-123",
            session_owner_user_id="user-jwt-123",
            session_destination_id="da-lat",
            resolved_destination_id="da-lat",
        )

        with self.assertRaises(PermissionError):
            verify_agent_session_binding(
                authenticated_subject="user-jwt-123",
                session_owner_user_id="other-user-456",
                session_destination_id="da-lat",
                resolved_destination_id="da-lat",
            )

        with self.assertRaises(ValueError):
            verify_agent_session_binding(
                authenticated_subject="user-jwt-123",
                session_owner_user_id="user-jwt-123",
                session_destination_id="da-lat",
                resolved_destination_id="nha-trang",
            )

    def test_auth_agent_session_and_message_dtos_forbid_user_id_and_secret_hashes(self) -> None:
        now = datetime.now(UTC)
        session_id = uuid4()
        message_id = uuid4()

        register_req = RegisterRequest(
            email="traveler@example.com",
            password="StrongPassword123!",
            display_name="Nguyễn Văn A",
            locale="vi",
        )
        login_req = LoginRequest(
            email="traveler@example.com",
            password="StrongPassword123!",
        )
        with self.assertRaises(ValidationError):
            LoginRequest.model_validate(
                {
                    "email": "traveler@example.com",
                    "password": "StrongPassword123!",
                    "device_label": "iPhone 16",
                }
            )
        self.assertEqual(
            LoginRequest.model_json_schema()["properties"]["email"]["examples"],
            ["example@gmail.com"],
        )
        refresh_req = RefreshTokenRequest(refresh_token=SYNTHETIC_REFRESH_VALUE)
        logout_req = LogoutRequest(refresh_token=SYNTHETIC_REFRESH_VALUE)
        auth_resp = AuthTokenResponse(
            email="traveler@example.com",
            display_name="Nguyễn Văn A",
            access_token=SYNTHETIC_ACCESS_VALUE,
            refresh_token=SYNTHETIC_REFRESH_VALUE,
            expires_at=now,
        )

        for dto in (register_req, login_req, refresh_req, logout_req, auth_resp):
            dumped = dto.model_dump()
            self.assertNotIn("user_id", dumped)
            self.assertNotIn("password_hash", dumped)
            self.assertNotIn("refresh_token_hash", dumped)

        for forbidden_field in ("user_id", "password_hash", "refresh_token_hash"):
            with self.assertRaises(ValidationError):
                RegisterRequest.model_validate(
                    {
                        "email": "traveler@example.com",
                        "password": "StrongPassword123!",
                        forbidden_field: "forbidden-value",
                    }
                )
            with self.assertRaises(ValidationError):
                AuthTokenResponse.model_validate(
                    {
                        **auth_resp.model_dump(),
                        forbidden_field: "forbidden-value",
                    }
                )

        create_session_req = CreateAgentSessionRequest(
            destination_id="da-lat",
            title="Tư vấn chuyến đi Đà Lạt",
        )
        session_resp = AgentSessionResponse(
            agent_session_id=session_id,
            destination_id="da-lat",
            title="Tư vấn chuyến đi Đà Lạt",
            status="active",
            created_at=now,
            updated_at=now,
        )
        create_msg_req = CreateMessageRequest(content="Mình muốn đi Đà Lạt 3 ngày")
        msg_resp = MessageResponse(
            message_id=message_id,
            agent_session_id=session_id,
            role="user",
            content="Mình muốn đi Đà Lạt 3 ngày",
            run_id=str(uuid4()),
            created_at=now,
        )

        for dto in (create_session_req, session_resp, create_msg_req, msg_resp):
            self.assertNotIn("user_id", dto.model_dump())

        with self.assertRaises(ValidationError):
            CreateAgentSessionRequest.model_validate(
                {"destination_id": "da-lat", "user_id": "spoofed-user"}
            )
        with self.assertRaises(ValidationError):
            CreateMessageRequest.model_validate({"content": "Xin chào", "user_id": "spoofed-user"})

    def test_trip_request_fixtures_and_gold_constraints_are_isolated_and_valid(self) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        fixtures_path = repo_root / "evals" / "legacy" / "fixtures" / "trip_requests.json"
        gold_path = repo_root / "evals" / "legacy" / "gold" / "trip_requests.json"

        fixtures_doc = json.loads(fixtures_path.read_text(encoding="utf-8"))
        gold_doc = json.loads(gold_path.read_text(encoding="utf-8"))

        cases = fixtures_doc["cases"]
        gold_cases = gold_doc["cases"]

        self.assertGreaterEqual(len(cases), 15)
        p1_gate_cases = [case for case in cases if case.get("p1_gate") is True]
        self.assertGreaterEqual(len(p1_gate_cases), 10)

        allowed_fixture_keys = {"case_id", "version", "synthetic", "p1_gate", "input"}
        forbidden_gold_keys = {"gold_constraints", "expected", "assertions", "route"}

        for case in cases:
            case_id = case["case_id"]
            self.assertNotIn("uc01", case_id)
            self.assertTrue(case.get("synthetic") is True)
            self.assertEqual(set(case.keys()), allowed_fixture_keys)
            self.assertTrue(forbidden_gold_keys.isdisjoint(case.keys()))
            self.assertTrue(forbidden_gold_keys.isdisjoint(case["input"].keys()))

            req = CreateTripProfileRequest.model_validate(case["input"])
            self.assertTrue(bool(req.request_text.strip()))

            self.assertIn(case_id, gold_cases)
            gold_entry = gold_cases[case_id]
            self.assertTrue(gold_entry.get("synthetic") is True)
            gold_profile = TripProfile.model_validate(gold_entry["gold_constraints"])
            self.assertIn(gold_profile.route, {"plan", "ask_user", "unsupported"})


class PlannerUxV2ClarificationAndRunDtoTests(unittest.TestCase):
    def test_clarification_question_supports_suggested_options_custom_flag_and_new_fields(
        self,
    ) -> None:
        from src.shared.trip_profile_dto import ClarificationQuestion

        default_q = ClarificationQuestion(
            question_id="q-budget",
            field="budget",
            prompt="Ngân sách dự kiến cho chuyến đi là bao nhiêu?",
            answer_type="integer",
        )
        self.assertEqual(default_q.suggested_options, [])
        self.assertTrue(default_q.allow_custom_input)

        for field_name in ("accommodation", "preferences"):
            with self.subTest(field_name=field_name):
                question = ClarificationQuestion(
                    question_id=f"q-{field_name}",
                    field=field_name,  # type: ignore[arg-type]
                    prompt="Bạn ưu tiên lưu trú khu vực nào?",
                    answer_type="text",
                    suggested_options=["Gần trung tâm", "Yên tĩnh ngoại ô"],
                    allow_custom_input=False,
                )
                self.assertEqual(question.field, field_name)
                self.assertEqual(question.suggested_options, ["Gần trung tâm", "Yên tĩnh ngoại ô"])
                self.assertFalse(question.allow_custom_input)

    def test_itinerary_run_status_supports_needs_clarification_and_questions(self) -> None:
        from src.shared.itinerary_dto import ItineraryRunStatusResponse
        from src.shared.trip_profile_dto import ClarificationQuestion

        question = ClarificationQuestion(
            question_id="q-stay",
            field="accommodation",  # type: ignore[arg-type]
            prompt="Chọn khu vực lưu trú?",
            answer_type="text",
            suggested_options=["Trung tâm Đà Lạt", "Hồ Tuyền Lâm"],
            allow_custom_input=True,
        )
        status_resp = ItineraryRunStatusResponse(
            run_id=uuid4(),
            trip_id=uuid4(),
            destination_id="da-lat",
            status="needs_clarification",  # type: ignore[arg-type]
            round=1,
            steps=(),
            clarification_questions=(question,),
            updated_at=datetime.now(UTC),
        )
        self.assertEqual(status_resp.status, "needs_clarification")
        self.assertEqual(len(status_resp.clarification_questions), 1)
        self.assertEqual(
            status_resp.clarification_questions[0].suggested_options,
            ["Trung tâm Đà Lạt", "Hồ Tuyền Lâm"],
        )


if __name__ == "__main__":
    unittest.main()
