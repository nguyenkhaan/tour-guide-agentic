"""Adapter registry: the "adapter" key in evals/suites.json maps to a factory here."""

from collections.abc import Callable

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.adapters.safety_attacks import SafetyAttacksAdapter
from eval_harness.adapters.uc01_intake import Uc01IntakeAdapter
from eval_harness.adapters.uc02_itinerary import Uc02ItineraryAdapter
from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter
from eval_harness.adapters.uc04_incident import Uc04IncidentAdapter
from eval_harness.adapters.uc06_review import Uc06ReviewAdapter
from eval_harness.adapters.uc06_review_comparison import Uc06ReviewComparisonAdapter
from eval_harness.adapters.uc07_memory import Uc07MemoryAdapter
from eval_harness.contract import Mode, SuiteSpec

AdapterFactory = Callable[[SuiteSpec, Mode], SuiteAdapter]

ADAPTER_FACTORIES: dict[str, AdapterFactory] = {
    "uc01_intake": Uc01IntakeAdapter,
    "uc02_itinerary": Uc02ItineraryAdapter,
    "uc03_narration": Uc03NarrationAdapter,
    "uc04_incident": Uc04IncidentAdapter,
    "uc06_review": Uc06ReviewAdapter,
    "uc06_review_comparison": Uc06ReviewComparisonAdapter,
    "uc07_memory": Uc07MemoryAdapter,
    "safety_attacks": SafetyAttacksAdapter,
}
