"""Reciprocal sinusoidal strategy (Eq. 3)."""

import math

from clinostat_rt.strategies.base import StrategyBase


class ReciprocalSinusoidalStrategy(StrategyBase):
    """ω₁ = min(w_min / |cos θ|, w_max)

    Compensates for the cosine-weighted dwell time near the equator.
    """

    def get_omega(self, theta: float) -> tuple[float, int]:
        c = abs(math.cos(theta))
        if c < 1e-10:
            return self.w_max, 1
        omega = min(self.w_min / c, self.w_max)
        return omega, 1
