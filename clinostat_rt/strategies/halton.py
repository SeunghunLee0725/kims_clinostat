"""Halton quasi-random target-seeking strategy."""

import math

import numpy as np

from clinostat_rt.strategies.base import StrategyBase


def halton(n: int, base: int) -> float:
    """Compute the n-th element of the Halton sequence in the given base."""
    result = 0.0
    f = 1.0 / base
    i = n
    while i > 0:
        result += f * (i % base)
        i //= base
        f /= base
    return result


class HaltonStrategy(StrategyBase):
    """Quasi-random target traversal using the Halton sequence.

    Generates target angles from Halton(base=2), moves proportionally
    toward target with speed ω₁ = min(|Δθ| / (2·dt), w_max).
    """

    THRESHOLD = 0.01  # rad — switch target when closer than this

    def __init__(self, w_max: float, w_min: float = 0.1, dt: float = 0.01):
        super().__init__(w_max, w_min, dt)
        self.n = 1  # Halton sequence index (skip 0)
        self.target_theta = self._next_target()

    def _next_target(self) -> float:
        h2 = halton(self.n, 2)
        self.n += 1
        return math.acos(max(-1.0, min(1.0, 1.0 - 2.0 * h2))) - math.pi / 2

    def get_omega(self, theta: float) -> tuple[float, int]:
        diff = self.target_theta - theta
        if abs(diff) < self.THRESHOLD:
            self.target_theta = self._next_target()
            diff = self.target_theta - theta

        direction = int(np.sign(diff)) if diff != 0 else 1
        omega = min(max(abs(diff) / (2.0 * self.dt), self.w_min), self.w_max)
        return omega, direction
