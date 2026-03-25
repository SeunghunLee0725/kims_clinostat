"""Motor 2 co-modulation strategy."""

import math

from clinostat_rt.strategies.base import DualAxisStrategyBase


class Motor2ComodStrategy(DualAxisStrategyBase):
    """Motor 1: reciprocal sinusoidal. Motor 2: ω₂ = max(ω₂_base·|cos θ|, ω₂_min).

    Reduces outer-axis speed near the poles to improve taSMG convergence.
    """

    def get_omega_both(self, theta: float) -> tuple[float, int, float]:
        # Motor 1: reciprocal sinusoidal
        c = abs(math.cos(theta))
        if c < 1e-10:
            w1 = self.w_max
        else:
            w1 = min(self.w_min / c, self.w_max)

        # Motor 2: co-modulated
        w2 = max(self.w2_base * c, self.w2_min)

        return w1, 1, w2
