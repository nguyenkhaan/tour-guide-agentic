import unittest
from datetime import date
from typing import Literal
from unittest.mock import Mock
from uuid import uuid4

from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.modules.narration.narration_service import _proposal_summary
from src.services.destination_registry import DestinationRegistry


class ChatPlanLocalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.destinations = Mock(spec=DestinationRegistry)
        self.destinations.list_pois.return_value = [
            {"poi_id": "da-lat:poi:hotel", "name_vi": "Nhà nghỉ Đà Lạt", "name_en": "Dalat Hotel"},
        ]
        self.plan = PlanProposalSpecDTO(
            plan_index=1,
            destination_id="da-lat",
            destination_name="Đà Lạt",
            start_date=date(2027, 1, 2),
            end_date=date(2027, 1, 3),
            adults=2,
            budget_total_vnd=2_000_000,
            budget_includes=("stay", "food", "tickets", "transport"),
            pace="relaxed",
            transport="motorbike",
            interests=(
                "history",
                "food",
                "nature",
                "craft",
                "nightlife",
                "beach",
                "photography",
                "cafe",
                "wellness",
                "family",
            ),
            lodging_mode="auto",
        )

    def summary(self, language: Literal["vi", "en"], **overrides: str | tuple[str, ...] | None):
        plan = self.plan.model_copy(update=overrides)
        proposal = PlanProposalDTO(
            proposal_id=uuid4(), status="awaiting_approval", plan_count=1, plans=(plan,)
        )
        original = proposal.model_dump()
        summary = _proposal_summary(proposal, language, self.destinations)
        self.assertEqual(proposal.model_dump(), original)
        self.destinations.list_pois.assert_called_with("da-lat")
        return summary.splitlines()

    def test_vietnamese_displays_all_known_category_labels(self) -> None:
        self.assertTrue(
            {
                "Ngân sách gồm: Lưu trú, Ăn uống, Vé tham quan, Di chuyển",
                "Nhịp độ: Thong thả",
                "Di chuyển: Xe máy",
                "Sở thích: Văn hóa - Lịch sử, Ẩm thực, Thiên nhiên, Thủ công, Về đêm, "
                "Biển, Nhiếp ảnh, Cà phê, Nghỉ dưỡng, Gia đình",
            }.issubset(self.summary("vi"))
        )

    def test_english_displays_all_known_category_labels(self) -> None:
        self.assertTrue(
            {
                "Budget includes: Lodging, Food, Tickets, Transport",
                "Pace: Relaxed",
                "Transport: Motorbike",
                "Interests: History & Culture, Food, Nature, Crafts, Nightlife, Beach, "
                "Photography, Cafe, Wellness, Family",
            }.issubset(self.summary("en"))
        )

    def test_remaining_paces_and_transport_modes_are_localized(self) -> None:
        for language, pace, transport, pace_line, transport_line in (
            ("vi", "moderate", "car", "Nhịp độ: Cân bằng", "Di chuyển: Xe ô tô / Taxi"),
            ("vi", "packed", "bus", "Nhịp độ: Nhanh · Check-in", "Di chuyển: Xe khách"),
            ("en", "moderate", "car", "Pace: Moderate", "Transport: Car / Taxi"),
            ("en", "packed", "bus", "Pace: Packed", "Transport: Bus"),
        ):
            with self.subTest(language=language, pace=pace, transport=transport):
                summary = self.summary(language, pace=pace, transport=transport)
                self.assertIn(pace_line, summary)
                self.assertIn(transport_line, summary)
        self.assertIn("Di chuyển: Đi bộ", self.summary("vi", transport="walking"))
        self.assertIn("Transport: Walking", self.summary("en", transport="walking"))

    def test_lodging_modes_resolve_in_both_languages(self) -> None:
        for language, mode, lodging_id, expected in (
            ("vi", "auto", None, "Chỗ ở: Tự động chọn"),
            ("vi", "none", None, "Chỗ ở: Không cần lưu trú"),
            ("vi", None, None, "Chỗ ở: Không cần lưu trú"),
            ("vi", "selected", "da-lat:poi:hotel", "Chỗ ở: Nhà nghỉ Đà Lạt"),
            ("vi", "selected", "da-lat:poi:missing", "Chỗ ở: Đã chọn chỗ ở"),
            ("en", "auto", None, "Lodging: Choose automatically"),
            ("en", "none", None, "Lodging: No lodging"),
            ("en", None, None, "Lodging: No lodging"),
            ("en", "selected", "da-lat:poi:hotel", "Lodging: Dalat Hotel"),
            ("en", "selected", None, "Lodging: Selected lodging"),
        ):
            with self.subTest(language=language, mode=mode, lodging_id=lodging_id):
                self.assertIn(
                    expected,
                    self.summary(language, lodging_mode=mode, accommodation_poi_id=lodging_id),
                )

    def test_unknown_tokens_are_preserved(self) -> None:
        summary = self.summary(
            "en",
            budget_includes=("stay", "parking"),
            pace="flexible",
            transport="train",
            interests=("nature", "stargazing"),
        )
        self.assertIn("Budget includes: Lodging, parking", summary)
        self.assertIn("Pace: flexible", summary)
        self.assertIn("Transport: train", summary)
        self.assertIn("Interests: Nature, stargazing", summary)

    def test_unspecified_optional_preferences_are_omitted(self) -> None:
        summary = self.summary("en", pace=None, transport=None, budget_includes=(), interests=())
        self.assertFalse(
            any(
                line.startswith(("Budget includes:", "Pace:", "Transport:", "Interests:"))
                for line in summary
            )
        )
