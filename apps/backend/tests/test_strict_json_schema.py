# Schema gửi cho provider JSON Schema strict (OpenAI qua OpenRouter) phải khai báo mọi key trong required.
import unittest
from typing import Any

from src.agentic.model.structured_output import parse_structured_output, strict_json_schema
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.planning.contract import PlannerDraft
from src.agentic.workflows.trip_companion.contract import CompanionDecision


def _objects(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object" and "properties" in node:
            found.append(node)
        for value in node.values():
            found.extend(_objects(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_objects(value))
    return found


def _has_key(node: Any, key: str) -> bool:
    if isinstance(node, dict):
        return key in node or any(_has_key(value, key) for value in node.values())
    if isinstance(node, list):
        return any(_has_key(value, key) for value in node)
    return False


class StrictJsonSchemaTests(unittest.TestCase):
    def test_every_object_requires_all_properties_and_forbids_extra(self) -> None:
        for model in (PlannerDraft, TripProfileExtraction, CompanionDecision):
            with self.subTest(model=model.__name__):
                schema = strict_json_schema(model)
                objects = _objects(schema)
                self.assertTrue(objects)
                for node in objects:
                    self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
                    self.assertIs(node["additionalProperties"], False)
                self.assertFalse(_has_key(schema, "default"))
                self.assertEqual(schema["title"], model.__name__)

    def test_strict_output_with_nulls_still_validates_with_pydantic(self) -> None:
        raw = {
            "days": [
                {
                    "day_number": 1,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:001",
                            "start_time": "08:30",
                            "end_time": "10:00",
                            "note": None,
                        }
                    ],
                }
            ]
        }

        draft = parse_structured_output({"parsed": raw, "parsing_error": None}, PlannerDraft)

        self.assertEqual(draft.days[0].stops[0].poi_id, "da-lat:poi:001")
        self.assertIsNone(draft.days[0].stops[0].note)


if __name__ == "__main__":
    unittest.main()
