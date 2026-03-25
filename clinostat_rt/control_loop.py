"""100Hz real-time control loop for 2-axis clinostat."""

import logging
import signal
import time

import numpy as np

from clinostat_rt.comm.dac_output import DACOutput
from clinostat_rt.comm.position_estimator import (
    HybridPositionSource,
    SoftwarePositionEstimator,
)
from clinostat_rt.logger import DataLogger
from clinostat_rt.metrics import gravity_vector, tasmg_magnitude
from clinostat_rt.strategies.base import DualAxisStrategyBase, StrategyBase

logger = logging.getLogger(__name__)

# Default motor 2 parameters
W2_BASE = 0.1   # rad/s
W2_JITTER = 0.02  # ±2% uniform jitter


class RealTimeController:
    """Execute a control strategy at 100Hz with position feedback.

    Args:
        strategy: Control strategy instance.
        position_source: Hybrid encoder/estimator for inner axis.
        dac: DAC output controller.
        data_logger: CSV data logger (optional).
        dt: Control loop timestep (seconds).
        w2_base: Motor 2 base angular velocity (rad/s).
        w2_jitter: Motor 2 jitter fraction (e.g. 0.02 = ±2%).
    """

    def __init__(
        self,
        strategy: StrategyBase,
        position_source: HybridPositionSource,
        dac: DACOutput,
        data_logger: DataLogger | None = None,
        dt: float = 0.01,
        w2_base: float = W2_BASE,
        w2_jitter: float = W2_JITTER,
    ):
        self.strategy = strategy
        self.position_source = position_source
        self.dac = dac
        self.data_logger = data_logger
        self.dt = dt
        self.w2_base = w2_base
        self.w2_jitter = w2_jitter

        self._running = False
        self._phi = 0.0  # outer axis angle (integrated)
        self._gx_sum = 0.0
        self._gy_sum = 0.0
        self._gz_sum = 0.0
        self._step_count = 0
        self._last_omega1: float = 0.0
        self._last_dir: int = 1

    def run(self, duration_s: float) -> None:
        """Run the control loop for the specified duration.

        Catches SIGINT for graceful shutdown.
        """
        self._running = True
        original_sigint = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, self._handle_sigint)

        total_steps = int(duration_s / self.dt)
        t = 0.0

        # Pre-compute motor 2 base speed with jitter
        rng = np.random.default_rng()

        logger.info(
            "Starting control loop: strategy=%s, duration=%.1fs, dt=%.3fs",
            type(self.strategy).__name__, duration_s, self.dt,
        )

        try:
            for step in range(total_steps):
                if not self._running:
                    logger.info("Control loop interrupted at step %d", step)
                    break

                loop_start = time.perf_counter()

                # --- 1. Read position ---
                # Pass last commanded omega for estimator update
                theta = self.position_source.get_theta(
                    omega=self._last_omega1 if step > 0 else 0.0,
                    direction=self._last_dir if step > 0 else 1,
                    dt=self.dt,
                )

                # --- 2. Compute control output ---
                is_dual = isinstance(self.strategy, DualAxisStrategyBase)
                if is_dual:
                    omega1, direction, omega2 = self.strategy.get_omega_both(theta)
                else:
                    omega1, direction = self.strategy.get_omega(theta)
                    # Motor 2: constant with jitter
                    jitter = 1.0 + rng.uniform(-self.w2_jitter, self.w2_jitter)
                    omega2 = self.w2_base * jitter

                self._last_omega1 = omega1
                self._last_dir = direction

                # --- 3. Write to DAC ---
                self.dac.set_speed(omega1, omega2)

                # --- 4. Update outer axis angle ---
                self._phi += omega2 * self.dt

                # --- 5. Compute metrics ---
                gx, gy, gz = gravity_vector(theta, self._phi)
                self._gx_sum += gx
                self._gy_sum += gy
                self._gz_sum += gz
                self._step_count += 1
                tasmg = tasmg_magnitude(
                    self._gx_sum, self._gy_sum, self._gz_sum, self._step_count
                )

                # --- 6. Log ---
                if self.data_logger is not None:
                    self.data_logger.log(
                        t=t,
                        theta=theta,
                        phi=self._phi,
                        omega1=omega1 * direction,
                        omega2=omega2,
                        gx=gx, gy=gy, gz=gz,
                        tasmg_mag=tasmg,
                        position_source=self.position_source.last_source,
                    )

                t += self.dt

                # --- 7. Maintain timing ---
                elapsed = time.perf_counter() - loop_start
                sleep_time = self.dt - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

        finally:
            self._shutdown()
            signal.signal(signal.SIGINT, original_sigint)

    def _handle_sigint(self, sig, frame):
        logger.info("SIGINT received — stopping control loop")
        self._running = False

    def _shutdown(self) -> None:
        logger.info("Shutting down: zeroing DAC outputs")
        try:
            self.dac.stop()
        except Exception:
            logger.error("Failed to zero DAC on shutdown", exc_info=True)
        if self.data_logger is not None:
            self.data_logger.close()
        logger.info(
            "Session complete: %d steps, final taSMG=%.6f",
            self._step_count,
            tasmg_magnitude(
                self._gx_sum, self._gy_sum, self._gz_sum, self._step_count
            ),
        )
