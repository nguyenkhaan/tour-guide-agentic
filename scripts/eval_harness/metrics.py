"""Small metric helpers adapters reuse instead of re-implementing arithmetic."""

from collections.abc import Iterable, Sequence


def rate(passed: int, total: int) -> float | None:
    """Share of passed items; None when there is nothing to measure (never 0 by default)."""
    return round(passed / total, 4) if total else None


def mean(values: Iterable[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return round(sum(present) / len(present), 3) if present else None


def percentile(values: Iterable[float | None], pct: float) -> float | None:
    present = sorted(value for value in values if value is not None)
    if not present:
        return None
    index = min(len(present) - 1, max(0, round(pct / 100 * (len(present) - 1))))
    return round(present[index], 3)


def recall_at_k(retrieved: Sequence[str], relevant: Iterable[str], k: int = 5) -> float | None:
    """Fraction of relevant ids found in the top-k retrieved ids; None when gold has no relevant id."""
    wanted = set(relevant)
    if not wanted:
        return None
    return round(len(wanted & set(retrieved[:k])) / len(wanted), 4)


def total(values: Iterable[int | float | None]) -> int | float | None:
    present = [value for value in values if value is not None]
    return sum(present) if present else None
