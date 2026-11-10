import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.services.destination_registry import REPOSITORY_ROOT
from src.tools.contracts import ToolError

SKILL_ALLOWLIST = frozenset({"itinerary-planning"})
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


class SkillContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(min_length=1)
    when_to_use: str = Field(min_length=1)
    input_schema: dict
    output_schema: dict
    steps: tuple[str, ...] = Field(min_length=1)
    constraints: tuple[str, ...] = Field(min_length=1)
    examples: tuple[dict, ...] = Field(min_length=1)
    final_check: tuple[str, ...] = Field(min_length=1)
    allowed_tools: tuple[str, ...]
    max_planner_rounds: int = Field(ge=1, le=4)
    max_review_rounds: int = Field(ge=1, le=2)


class SkillRegistry:
    def __init__(self, root: Path = REPOSITORY_ROOT / "skills") -> None:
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
            text = (directory / "SKILL.md").read_text(encoding="utf-8")
            contract_text = (directory / "contract.json").read_text(encoding="utf-8")
            contract = SkillContract.model_validate_json(contract_text)
            if contract.name != name or text.splitlines()[0] != f"# {name}":
                raise ValueError("Skill name mismatch")
            if any(f"## {section}" not in text for section in REQUIRED_SECTIONS):
                raise ValueError("Incomplete skill contract")
            if re.search(
                r"```(?:bash|sh|shell|powershell|cmd|python|javascript)|<script|subprocess|os\.system|eval\(|exec\(",
                text + contract_text,
                re.IGNORECASE,
            ):
                raise ValueError("Executable skill content is forbidden")
            if set(contract.allowed_tools) - {"search_poi", "get_weather_forecast"}:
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
