"""Constant angular velocity strategy."""

from clinostat_rt.strategies.base import StrategyBase


class ConstantStrategy(StrategyBase):
    """Motor 1 runs at constant w_max."""

    def get_omega(self, theta: float) -> tuple[float, int]:
        return self.w_max, 1
