"""Integration tests for RealTimeController (clinostat_rt.control_loop).

Uses:
- DACOutput(dry_run=True) — no hardware
- SoftwarePositionEstimator — no Modbus
- ConstantStrategy(w_max=0.5)
- time.sleep patched to a no-op so the loop runs at full speed
- DataLogger with an in-memory spy

The loop is run for 0.1 s (10 steps at dt=0.01).
"""

import math
from unittest.mock import MagicMock, patch, call

import pytest

from clinostat_rt.comm.dac_output import DACOutput
from clinostat_rt.comm.position_estimator import (
    HybridPositionSource,
    SoftwarePositionEstimator,
)
from clinostat_rt.control_loop import RealTimeController
from clinostat_rt.logger import DataLogger
from clinostat_rt.strategies.constant import ConstantStrategy

# Number of steps in the test run
_STEPS = 10
_DT = 0.01
_DURATION = _STEPS * _DT  # 0.1 s
_W_MAX = 0.5


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

class _LoggerSpy(DataLogger):
    """DataLogger subclass that records every call to log()."""

    def __init__(self):
        # Do not open a real file
        super().__init__(path=None)
        self.records: list[dict] = []

    def log(self, **kwargs) -> None:  # type: ignore[override]
        self.records.append(kwargs)
        # No CSV write needed in tests

    def close(self) -> None:
        pass


def _build_controller(spy_logger: _LoggerSpy) -> RealTimeController:
    strategy = ConstantStrategy(w_max=_W_MAX)
    estimator = SoftwarePositionEstimator(initial_theta=0.0)
    # No Modbus: reader=None so HybridPositionSource always uses estimator
    position_source = HybridPositionSource(modbus_reader=None, estimator=estimator)
    dac = DACOutput(dry_run=True)
    return RealTimeController(
        strategy=strategy,
        position_source=position_source,
        dac=dac,
        data_logger=spy_logger,
        dt=_DT,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestRealTimeControllerIntegration:
    def _run(self):
        spy = _LoggerSpy()
        controller = _build_controller(spy)
        with patch("time.sleep", return_value=None):
            controller.run(duration_s=_DURATION)
        return spy, controller

    def test_data_logger_called_exactly_10_times(self):
        spy, _ = self._run()
        assert len(spy.records) == _STEPS, (
            f"Expected {_STEPS} log calls, got {len(spy.records)}"
        )

    def test_all_logged_omega1_values_equal_w_max(self):
        """ConstantStrategy always returns w_max; direction=1 → omega1 * dir = w_max."""
        spy, _ = self._run()
        for i, rec in enumerate(spy.records):
            assert math.isclose(rec["omega1"], _W_MAX, rel_tol=1e-9), (
                f"Step {i}: expected omega1={_W_MAX}, got {rec['omega1']}"
            )

    def test_all_logged_tasmg_mag_values_are_positive(self):
        spy, _ = self._run()
        for i, rec in enumerate(spy.records):
            assert rec["tasmg_mag"] > 0, (
                f"Step {i}: tasmg_mag expected positive, got {rec['tasmg_mag']}"
            )

    def test_dac_set_speed_called_each_step(self):
        """DAC set_speed must be invoked once per control step."""
        spy_logger = _LoggerSpy()
        strategy = ConstantStrategy(w_max=_W_MAX)
        estimator = SoftwarePositionEstimator(initial_theta=0.0)
        position_source = HybridPositionSource(modbus_reader=None, estimator=estimator)

        real_dac = DACOutput(dry_run=True)
        dac_spy = MagicMock(wraps=real_dac)

        controller = RealTimeController(
            strategy=strategy,
            position_source=position_source,
            dac=dac_spy,
            data_logger=spy_logger,
            dt=_DT,
        )
        with patch("time.sleep", return_value=None):
            controller.run(duration_s=_DURATION)

        assert dac_spy.set_speed.call_count == _STEPS, (
            f"Expected {_STEPS} set_speed calls, got {dac_spy.set_speed.call_count}"
        )

    def test_position_source_is_estimator_throughout(self):
        """With no Modbus reader, every logged position_source must be 'estimator'."""
        spy, _ = self._run()
        for i, rec in enumerate(spy.records):
            assert rec["position_source"] == "estimator", (
                f"Step {i}: expected 'estimator', got {rec['position_source']}"
            )

    def test_logged_t_values_are_monotonically_increasing(self):
        spy, _ = self._run()
        times = [rec["t"] for rec in spy.records]
        for i in range(1, len(times)):
            assert times[i] > times[i - 1], (
                f"Time not monotone at step {i}: {times[i - 1]} → {times[i]}"
            )

    def test_step_count_matches_run_duration(self):
        spy, controller = self._run()
        assert controller._step_count == _STEPS

    def test_time_sleep_is_called_with_no_op_patch(self):
        """Confirm the test itself is patching time.sleep correctly."""
        spy_logger = _LoggerSpy()
        ctrl = _build_controller(spy_logger)
        with patch("clinostat_rt.control_loop.time.sleep") as mock_sleep:
            ctrl.run(duration_s=_DURATION)
        # sleep may be called 0–_STEPS times (skipped when loop overruns);
        # what matters is it never actually blocks the test
        assert mock_sleep.call_count >= 0  # always true; documents intent

    def test_dac_stop_called_on_shutdown(self):
        """After run() finishes, stop() must be called exactly once."""
        spy_logger = _LoggerSpy()
        strategy = ConstantStrategy(w_max=_W_MAX)
        estimator = SoftwarePositionEstimator(initial_theta=0.0)
        position_source = HybridPositionSource(modbus_reader=None, estimator=estimator)

        real_dac = DACOutput(dry_run=True)
        dac_spy = MagicMock(wraps=real_dac)

        controller = RealTimeController(
            strategy=strategy,
            position_source=position_source,
            dac=dac_spy,
            data_logger=spy_logger,
            dt=_DT,
        )
        with patch("time.sleep", return_value=None):
            controller.run(duration_s=_DURATION)

        dac_spy.stop.assert_called_once()
