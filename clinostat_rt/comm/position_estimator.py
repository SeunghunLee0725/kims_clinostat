"""Software-based position estimator (velocity integration fallback)."""

import math


class SoftwarePositionEstimator:
    """Estimate shaft angle by integrating commanded angular velocity.

    Used as fallback when Modbus encoder reading is unavailable.
    """

    def __init__(self, initial_theta: float = 0.0):
        self._theta = initial_theta

    @property
    def theta(self) -> float:
        return self._theta

    def update(self, omega: float, direction: int, dt: float) -> float:
        """Advance angle estimate by one timestep.

        Args:
            omega: Angular velocity magnitude (rad/s).
            direction: +1 or -1.
            dt: Timestep (seconds).

        Returns:
            Updated angle wrapped to (-π, π].
        """
        self._theta += direction * omega * dt
        self._theta = self._wrap(self._theta)
        return self._theta

    def reset(self, theta: float = 0.0) -> None:
        self._theta = theta

    def sync(self, measured_theta: float) -> None:
        """Synchronize estimator to a measured encoder reading."""
        self._theta = self._wrap(measured_theta)

    @staticmethod
    def _wrap(angle: float) -> float:
        """Wrap angle to (-π, π]."""
        return (angle + math.pi) % (2.0 * math.pi) - math.pi


class HybridPositionSource:
    """Try Modbus encoder first; fall back to software estimation.

    When a Modbus reading succeeds, the estimator is re-synchronized.
    """

    def __init__(self, modbus_reader, estimator: SoftwarePositionEstimator):
        self._reader = modbus_reader
        self._estimator = estimator
        self._last_source = "estimator"

    @property
    def last_source(self) -> str:
        return self._last_source

    def get_theta(self, omega: float = 0.0, direction: int = 1, dt: float = 0.01) -> float:
        """Get best available angle estimate.

        Always updates the software estimator. If Modbus succeeds,
        re-syncs the estimator to hardware truth.
        """
        # Always advance estimator for continuity
        est_theta = self._estimator.update(omega, direction, dt)

        # Try hardware reading
        if self._reader is not None:
            hw_theta = self._reader.read_position()
            if hw_theta is not None:
                # Convert [0, 2π) to (-π, π] for consistency
                wrapped = SoftwarePositionEstimator._wrap(hw_theta)
                self._estimator.sync(wrapped)
                self._last_source = "modbus"
                return wrapped

        self._last_source = "estimator"
        return est_theta
