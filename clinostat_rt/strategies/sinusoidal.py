"""Sinusoidal speed profile strategy (Eq. 4)."""

import math

from clinostat_rt.strategies.base import StrategyBase


class SinusoidalStrategy(StrategyBase):
    """ω₁ = w_min + (w_max − w_min)(1 − |cos θ|)

    Slow at equator (θ≈0), fast near poles (θ≈±π/2).
    """

    def get_omega(self, theta: float) -> tuple[float, int]:
        omega = self.w_min + (self.w_max - self.w_min) * (1.0 - abs(math.cos(theta)))
        return omega, 1
