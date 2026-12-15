"""Answer formatting, tool-argument recovery and travel-arrangement privacy helpers."""

import json
import unittest
from datetime import date

from src.agentic.workflows.assistant_chat.graph import _parse_tool_args, resolve_tool_date
from src.agentic.workflows.narration.graph import number_citation_markers
from src.modules.memory.memory_service import has_private_health_context
from src.modules.narration.narration_dto import CitationResponse
from src.services.answer_scope_guard import contains_code

SOURCE_URL = "https://example.org/ho-xuan-huong"


def _citation(chunk: str, doc: str, section: str) -> CitationResponse:
    return CitationResponse(
        chunk_id=chunk, doc_id=doc, section=section, source_url=SOURCE_URL, quote="Synthetic quote."
    )


class NumberCitationMarkersTests(unittest.TestCase):
    def test_markers_become_numbers_in_citation_order(self) -> None:
        citations = [
            _citation("da-lat:chunk:1", "da-lat:doc:lake:en", "Around the lake"),
            _citation("da-lat:chunk:2", "da-lat:doc:lake:en", "History"),
            _citation("da-lat:chunk:3", "da-lat:doc:lake:en", "Around the lake"),
        ]
        answer = (
            "The lake is central. [da-lat:doc:lake:en §Around the lake]\n\n"
            "It was dug in 1919. [da-lat:doc:lake:en §History]"
        )

        self.assertEqual(
            number_citation_markers(answer, citations),
            "The lake is central. [1, 3]\n\nIt was dug in 1919. [2]",
        )

    def test_unmatched_markers_are_removed_instead_of_shown_raw(self) -> None:
        answer = "Fact one. [da-lat:doc:other:vi §Overview]"

        self.assertEqual(number_citation_markers(answer, []), "Fact one.")


class ParseToolArgsTests(unittest.TestCase):
    def test_accepts_object_and_double_encoded_object(self) -> None:
        payload = {"query": "Dinh II"}

        self.assertEqual(_parse_tool_args("search_poi", json.dumps(payload)), payload)
        self.assertEqual(_parse_tool_args("search_poi", json.dumps(json.dumps(payload))), payload)

    def test_bare_query_only_for_query_tools(self) -> None:
        self.assertEqual(
            _parse_tool_args("search_poi", "Hồ Xuân Hương"), {"query": "Hồ Xuân Hương"}
        )
        self.assertEqual(
            _parse_tool_args("retrieve_knowledge", "query=Dinh III"), {"query": "Dinh III"}
        )
        self.assertIsNone(_parse_tool_args("get_poi", "da-lat:poi:014"))
        self.assertIsNone(_parse_tool_args("search_poi", "[1, 2]"))


class TravelArrangementPrivacyTests(unittest.TestCase):
    def test_travel_arrangements_are_not_private(self) -> None:
        for text in (
            "Tôi có chỗ ở rồi",
            "Mình đã đặt vé máy bay",
            "Tôi chưa có khách sạn",
            "I already booked a hotel",
        ):
            with self.subTest(text=text):
                self.assertFalse(has_private_health_context(text))

    def test_health_and_identity_disclosures_stay_private(self) -> None:
        for text in (
            "Tôi bị say xe",
            "Tôi bị dị ứng đậu phộng",
            "Tôi có hộ chiếu số 123",
            "Tôi tên là An",
        ):
            with self.subTest(text=text):
                self.assertTrue(has_private_health_context(text))


class ContainsCodeTests(unittest.TestCase):
    def test_detects_fences_and_program_lines(self) -> None:
        self.assertTrue(contains_code("Xem:\n```python\nx = 1\n```"))
        self.assertTrue(contains_code("hotels = [1, 2]\ncheapest = min(hotels)\nprint(cheapest)"))

    def test_travel_lists_prices_and_parentheses_are_not_code(self) -> None:
        travel = (
            "Gợi ý ngân sách 3 ngày ở Đà Lạt:\n- Chỗ ở: 40%\n- Ăn uống: 30%\n"
            "1. Chợ đêm\n2. Hồ Xuân Hương (giá vé = chưa xác minh)\nLưu ý: mang áo khoác."
        )
        self.assertFalse(contains_code(travel))
        self.assertFalse(contains_code(None))


class ResolveToolDateTests(unittest.TestCase):
    today = date(2026, 12, 15)

    def test_relative_words_offsets_and_day_month(self) -> None:
        cases = {
            "tomorrow": date(2026, 12, 16),
            "ngày mai": date(2026, 12, 16),
            "Ngày mốt": date(2026, 12, 17),
            "2026-12-20": date(2026, 12, 20),
            "20/12": date(2026, 12, 20),
            "05/01": date(2027, 1, 5),  # already past this year -> next year
            "1/3/2027": date(2027, 3, 1),
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(resolve_tool_date(raw, self.today), expected)
        self.assertEqual(resolve_tool_date(3, self.today), date(2026, 12, 18))

    def test_unknown_values_stay_unresolved(self) -> None:
        for raw in ("sắp tới", "31/02", True, None, -1):
            with self.subTest(raw=raw):
                self.assertIsNone(resolve_tool_date(raw, self.today))


if __name__ == "__main__":
    unittest.main()
