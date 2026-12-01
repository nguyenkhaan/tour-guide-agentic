"""Adapter registry: the "adapter" key in evals/suites.json maps to a factory here."""

from collections.abc import Callable

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import Mode, SuiteSpec

AdapterFactory = Callable[[SuiteSpec, Mode], SuiteAdapter]

# Add one entry per implemented suite, e.g.:
#   from eval_harness.adapters.uc03_narration import Uc03NarrationAdapter
#   "uc03_narration": Uc03NarrationAdapter,
ADAPTER_FACTORIES: dict[str, AdapterFactory] = {}
