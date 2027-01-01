"""Base solver interface and timing/memory instrumentation."""

from __future__ import annotations

import time
import tracemalloc
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import TypeVar

from core.models import ProblemDataset, SoftConstraintWeights, TimetableSolution

T = TypeVar("T")


class BaseSolver(ABC):
    """Abstract base class for all ScheduleAI scheduling algorithms."""

    name: str = "BaseSolver"

    @abstractmethod
    def solve(
        self,
        problem: ProblemDataset,
        weights: SoftConstraintWeights | None = None,
        time_limit_s: float = 10.0,
        seed: int = 42,
    ) -> TimetableSolution:
        """Solve the scheduling problem and return a TimetableSolution."""

    @staticmethod
    def _measure(fn: Callable[[], T]) -> tuple[T, float, float]:
        """Run fn() and return (result, elapsed_seconds, peak_memory_kb)."""
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        start = time.perf_counter()
        try:
            result = fn()
            elapsed = time.perf_counter() - start
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return result, round(elapsed, 4), round(peak / 1024.0, 2)
