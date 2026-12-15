# Nạp và kiểm tra skill declarative từ allowlist, từ chối file hoặc nội dung có thể thực thi.
import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from src.agentic.skills.contract import SkillContract
from src.agentic.tools.shared.contract import ToolError

DEFAULT_SKILLS_ROOT = Path(__file__).resolve().parents[5] / "skills"
CHATBOT_SKILL_NAMES = frozenset({"itinerary-planning", "itinerary-adjustment", "location-qa"})
SKILL_ALLOWLIST = CHATBOT_SKILL_NAMES
ALLOWED_SKILL_TOOLS = frozenset(
    {
        "search_poi",
        "get_poi",
        "get_opening_hours",
        "check_restricted_area",
        "get_weather_forecast",
        "get_travel_time",
        "get_user_preferences",
        "get_trip_context",
        "validate_itinerary_candidate",
        "retrieve_knowledge",
    }
)
REQUIRED_SECTIONS = (
    "Description",
    "When to use",
    "Input",
    "Output",
    "Steps",
    "Constraints",
    "Examples",
    "Final check",
)
EXECUTABLE_CONTENT = re.compile(
    r"```(?:bash|sh|shell|powershell|cmd|python|javascript)|"
    r"<script|subprocess|os\.system|eval\(|exec\(",
    re.IGNORECASE,
)


def render_skill_prompt_catalog(contracts: Sequence[SkillContract]) -> str:
    return "\n".join(
        f"- {contract.name}: {contract.description} When to use: {contract.when_to_use}"
        for contract in contracts
    )


class SkillRegistry:
    def __init__(self, root: Path = DEFAULT_SKILLS_ROOT) -> None:
        self._root = root.resolve()

    def load(self, name: str) -> SkillContract:
        if name not in SKILL_ALLOWLIST:
            raise ToolError("permission_denied", "skill_registry")
        directory = (self._root / name).resolve()
        if not directory.is_relative_to(self._root):
            raise ToolError("permission_denied", "skill_registry")
        try:
            files = tuple(directory.rglob("*"))
            if {file.name for file in files} != {"SKILL.md", "contract.json"} or any(
                not file.is_file()
                or file.is_symlink()
                or not file.resolve().is_relative_to(directory)
                for file in files
            ):
                raise ValueError("Skill contains unreviewed files")
            markdown = (directory / "SKILL.md").read_text(encoding="utf-8")
            contract_text = (directory / "contract.json").read_text(encoding="utf-8")
            contract = SkillContract.model_validate_json(contract_text)
            if contract.name != name or markdown.splitlines()[0] != f"# {name}":
                raise ValueError("Skill name mismatch")
            if any(f"## {section}" not in markdown for section in REQUIRED_SECTIONS):
                raise ValueError("Incomplete skill contract")
            if EXECUTABLE_CONTENT.search(markdown + contract_text):
                raise ValueError("Executable skill content is forbidden")
            if set(contract.allowed_tools) - ALLOWED_SKILL_TOOLS:
                raise ValueError("Skill requests unavailable capabilities")
            for schema in (contract.input_schema, contract.output_schema):
                if (
                    schema.get("type") != "object"
                    or not schema.get("properties")
                    or not schema.get("required")
                ):
                    raise ValueError("Missing skill schema")
            return contract
        except (OSError, ValueError, IndexError, ValidationError):
            raise ToolError("invalid_data", "skill_registry") from None

    def check_all(self) -> tuple[SkillContract, ...]:
        return tuple(self.load(name) for name in sorted(SKILL_ALLOWLIST))

    def render_prompt_catalog(self, names: Sequence[str] | None = None) -> str:
        selected = sorted(CHATBOT_SKILL_NAMES) if names is None else names
        return render_skill_prompt_catalog(tuple(self.load(name) for name in selected))
