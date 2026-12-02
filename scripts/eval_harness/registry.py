"""Load and filter eval suites declared in evals/suites.json."""

import json
from pathlib import Path
from typing import Any

from eval_harness.contract import SuiteSpec

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SUITES_FILE = REPOSITORY_ROOT / "evals" / "suites.json"
_REQUIRED = {"suite_id", "uc", "title", "status", "adapter", "modes", "fixture", "gold"}


def load_suites(path: Path = SUITES_FILE) -> list[SuiteSpec]:
    document = json.loads(path.read_text(encoding="utf-8"))
    specs: list[SuiteSpec] = []
    seen: set[str] = set()
    for raw in document["suites"]:
        missing = _REQUIRED - raw.keys()
        if missing:
            raise ValueError(f"Suite {raw.get('suite_id', '<unknown>')} misses {sorted(missing)}")
        if raw["suite_id"] in seen:
            raise ValueError(f"Duplicate suite_id {raw['suite_id']}")
        if raw["status"] not in {"ready", "planned"}:
            raise ValueError(f"Suite {raw['suite_id']} has invalid status")
        if raw["status"] == "ready" and not raw["adapter"]:
            raise ValueError(f"Ready suite {raw['suite_id']} needs an adapter")
        if any(str(raw[key]).startswith("evals/legacy/") for key in ("fixture", "gold")):
            raise ValueError(f"Suite {raw['suite_id']} must not use legacy fixtures or gold")
        seen.add(raw["suite_id"])
        specs.append(
            SuiteSpec(
                suite_id=raw["suite_id"],
                uc=raw["uc"],
                title=raw["title"],
                status=raw["status"],
                adapter=raw["adapter"],
                modes=tuple(raw["modes"]),
                fixture=REPOSITORY_ROOT / raw["fixture"],
                gold=REPOSITORY_ROOT / raw["gold"],
                min_cases=int(raw.get("min_cases", 1)),
                thresholds=raw.get("thresholds", {}),
            )
        )
    return specs


def select_suites(
    specs: list[SuiteSpec], suite_ids: list[str] | None, ucs: list[str] | None
) -> list[SuiteSpec]:
    if suite_ids:
        known = {spec.suite_id for spec in specs}
        unknown = [suite_id for suite_id in suite_ids if suite_id not in known]
        if unknown:
            raise ValueError(f"Unknown suite_id: {', '.join(unknown)}")
        return [spec for spec in specs if spec.suite_id in suite_ids]
    if ucs:
        wanted = {uc.upper() for uc in ucs}
        selected = [spec for spec in specs if spec.uc.upper() in wanted]
        if not selected:
            raise ValueError(f"No suite for UC: {', '.join(ucs)}")
        return selected
    return specs


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
