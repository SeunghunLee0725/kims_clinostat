"""Abstract base class for clinostat control strategies."""

from abc import ABC, abstractmethod


class StrategyBase(ABC):
    """Base class for motor-1 angular velocity strategies.

    All strategies receive the current inner-axis angle theta (radians)
    and return (omega_rad_s, direction_sign).
    """

    def __init__(self, w_max: float, w_min: float = 0.1, dt: float = 0.01):
        self.w_max = w_max
        self.w_min = w_min
        self.dt = dt

    @abstractmethod
    def get_omega(self, theta: float) -> tuple[float, int]:
        """Return (angular_velocity_rad_s, direction_sign) for motor 1.

        Args:
            theta: Current inner-axis angle in radians.

        Returns:
            Tuple of (omega in rad/s clamped to [w_min, w_max], direction ±1).
        """


class DualAxisStrategyBase(StrategyBase):
    """Base for strategies that also modulate motor 2."""

    def __init__(
        self,
        w_max: float,
        w_min: float = 0.1,
        w2_base: float = 0.1,
        w2_min: float = 0.01,
        dt: float = 0.01,
    ):
        super().__init__(w_max, w_min, dt)
        self.w2_base = w2_base
        self.w2_min = w2_min

    @abstractmethod
    def get_omega_both(self, theta: float) -> tuple[float, int, float]:
        """Return (omega1_rad_s, direction_sign, omega2_rad_s)."""

    def get_omega(self, theta: float) -> tuple[float, int]:
        w1, d, _ = self.get_omega_both(theta)
        return w1, d
