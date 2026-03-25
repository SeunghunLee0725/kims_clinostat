"""Adaptive bias-complementary blending strategy."""

import math

from clinostat_rt.strategies.base import StrategyBase
from clinostat_rt.strategies.halton import HaltonStrategy


# Empirically validated α values per speed ratio (from paper Table 2, α_emp column)
ALPHA_TABLE: dict[int, float] = {
    1: 0.86, 2: 0.84, 3: 0.79, 4: 0.90, 5: 0.778,
    7: 0.75, 10: 0.70, 15: 0.74, 20: 0.65, 30: 0.51, 40: 0.48,
}

# Reference simulation used different values for ratios 1, 2, 40:
# {1: 0.784, 2: 0.784, 40: 0.50}
# The table above uses the paper's empirically swept α_emp values which
# supersede the reference simulation's limited ALPHA_TABLE.


class AdaptiveBlendStrategy(StrategyBase):
    """Switch between Halton and reciprocal sinusoidal every T_switch seconds.

    Fraction α of each period is spent in Halton mode; (1−α) in reciprocal.
    """

    def __init__(
        self,
        w_max: float,
        w_min: float = 0.1,
        dt: float = 0.01,
        alpha: float | None = None,
        speed_ratio: int = 5,
        t_switch: float = 30.0,
    ):
        super().__init__(w_max, w_min, dt)
        self.alpha = alpha if alpha is not None else ALPHA_TABLE.get(speed_ratio, 0.784)
        self.t_switch = t_switch
        self.halton = HaltonStrategy(w_max, w_min, dt)
        self._mode = "halton"
        self._t_mode = 0.0

    def get_omega(self, theta: float) -> tuple[float, int]:
        self._t_mode += self.dt
        t_h = self.alpha * self.t_switch
        t_r = (1.0 - self.alpha) * self.t_switch

        if self._mode == "halton" and self._t_mode >= t_h:
            self._mode = "reciprocal"
            self._t_mode = 0.0
        elif self._mode == "reciprocal" and self._t_mode >= t_r:
            self._mode = "halton"
            self._t_mode = 0.0

        if self._mode == "halton":
            return self.halton.get_omega(theta)

        # Reciprocal sinusoidal — always forward direction
        c = abs(math.cos(theta))
        if c < 1e-10:
            return self.w_max, 1
        omega = min(self.w_min / c, self.w_max)
        return omega, 1
