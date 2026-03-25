"""Integration tests for clinostat_rt/comm modules.

Covers:
- SoftwarePositionEstimator: update, direction, wrapping, reset, sync
- HybridPositionSource: fallback logic, source tracking, estimator sync
- DACOutput: voltage conversion, RPM safety limits, _write_voltage range check
"""

import math
import pytest

from clinostat_rt.comm.position_estimator import (
    SoftwarePositionEstimator,
    HybridPositionSource,
)
from clinostat_rt.comm.dac_output import (
    DACOutput,
    INNER_MAX_RPM,
    OUTER_MAX_RPM,
    _omega_to_voltage,
)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

class MockModbusReader:
    """Replay a pre-defined sequence of position readings.

    Returns None when the sequence is exhausted.
    """

    def __init__(self, readings: list):
        self._readings = iter(readings)

    def read_position(self) -> float | None:
        return next(self._readings, None)


# ---------------------------------------------------------------------------
# SoftwarePositionEstimator
# ---------------------------------------------------------------------------

class TestSoftwarePositionEstimator:
    def _make(self) -> SoftwarePositionEstimator:
        return SoftwarePositionEstimator(initial_theta=0.0)

    def test_update_positive_direction_increases_theta(self):
        est = self._make()
        result = est.update(omega=1.0, direction=1, dt=0.01)
        assert math.isclose(result, 0.01, rel_tol=1e-9)
        assert math.isclose(est.theta, 0.01, rel_tol=1e-9)

    def test_update_negative_direction_decreases_theta(self):
        est = self._make()
        result = est.update(omega=1.0, direction=-1, dt=0.01)
        assert math.isclose(result, -0.01, rel_tol=1e-9)
        assert math.isclose(est.theta, -0.01, rel_tol=1e-9)

    def test_update_wraps_past_pi(self):
        """Accumulating past π must wrap theta into (-π, π]."""
        est = SoftwarePositionEstimator(initial_theta=0.0)
        # Drive theta just above π in one large step
        # omega * dt = 3.2 > π so a single step from 0 crosses π
        est.update(omega=3.2, direction=1, dt=1.0)
        assert -math.pi < est.theta <= math.pi, (
            f"Expected theta in (-π, π], got {est.theta}"
        )

    def test_update_wraps_multiple_steps(self):
        """Repeated small steps that accumulate past π must remain wrapped."""
        est = self._make()
        # 320 steps × (1.0 rad/s × 0.01 s) = 3.2 rad > π
        for _ in range(320):
            est.update(omega=1.0, direction=1, dt=0.01)
        assert -math.pi < est.theta <= math.pi

    def test_reset_sets_theta_to_zero(self):
        est = self._make()
        est.update(omega=5.0, direction=1, dt=1.0)
        est.reset(0.0)
        assert est.theta == 0.0

    def test_reset_to_arbitrary_value(self):
        est = self._make()
        est.reset(1.5)
        assert math.isclose(est.theta, 1.5, rel_tol=1e-9)

    def test_sync_sets_theta_to_wrapped_measured(self):
        est = self._make()
        est.sync(0.0)
        assert est.theta == 0.0

    def test_sync_wraps_value_outside_range(self):
        est = self._make()
        # 5.0 rad is outside (-π, π]; should be wrapped
        est.sync(5.0)
        expected = (5.0 + math.pi) % (2.0 * math.pi) - math.pi
        assert math.isclose(est.theta, expected, rel_tol=1e-9)

    def test_sync_exact_pi_maps_to_negative_pi(self):
        """Verify the actual boundary behavior: sync(+π) stores -π.

        The wrap formula (angle + π) % (2π) - π maps +π → -π due to floating-
        point modular arithmetic (2π % 2π == 0).  This is a known edge case in
        the implementation: the docstring states (-π, π] but +π produces -π.
        This test documents the real behavior so regressions are caught if the
        implementation changes.
        """
        est = self._make()
        est.sync(math.pi)
        assert math.isclose(est.theta, -math.pi, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# HybridPositionSource
# ---------------------------------------------------------------------------

class TestHybridPositionSource:
    def _make(self, readings) -> tuple:
        estimator = SoftwarePositionEstimator(initial_theta=0.0)
        reader = MockModbusReader(readings)
        source = HybridPositionSource(modbus_reader=reader, estimator=estimator)
        return source, estimator

    def test_falls_back_to_estimator_when_modbus_returns_none(self):
        """10 consecutive None readings must always use the estimator."""
        source, _ = self._make([None] * 10)
        for _ in range(10):
            source.get_theta(omega=1.0, direction=1, dt=0.01)
        assert source.last_source == "estimator"

    def test_last_source_is_modbus_when_reading_succeeds(self):
        source, _ = self._make([1.0])
        source.get_theta(omega=0.0, direction=1, dt=0.01)
        assert source.last_source == "modbus"

    def test_last_source_is_estimator_when_modbus_returns_none(self):
        source, _ = self._make([None])
        source.get_theta(omega=0.0, direction=1, dt=0.01)
        assert source.last_source == "estimator"

    def test_modbus_sync_updates_estimator_theta(self):
        """After a successful Modbus read, the estimator must be synced."""
        measured = 2.0  # radians (within (-π, π] after wrapping)
        source, estimator = self._make([measured])
        returned = source.get_theta(omega=0.0, direction=1, dt=0.01)
        # Returned value should match wrapped measured
        expected = (measured + math.pi) % (2.0 * math.pi) - math.pi
        assert math.isclose(returned, expected, rel_tol=1e-9)
        assert math.isclose(estimator.theta, expected, rel_tol=1e-9)

    def test_fallback_sequence_transitions_sources_correctly(self):
        """Valid read → estimator reads → valid read transitions sources."""
        readings = [1.0, None, None, None, 2.5]
        source, _ = self._make(readings)

        source.get_theta(omega=0.5, direction=1, dt=0.01)
        assert source.last_source == "modbus"

        source.get_theta(omega=0.5, direction=1, dt=0.01)
        assert source.last_source == "estimator"

        source.get_theta(omega=0.5, direction=1, dt=0.01)
        assert source.last_source == "estimator"

        source.get_theta(omega=0.5, direction=1, dt=0.01)
        assert source.last_source == "estimator"

        source.get_theta(omega=0.5, direction=1, dt=0.01)
        assert source.last_source == "modbus"

    def test_returns_estimator_theta_when_no_modbus(self):
        """When Modbus returns None, returned theta equals estimator result."""
        estimator = SoftwarePositionEstimator(initial_theta=0.0)
        reader = MockModbusReader([None])
        source = HybridPositionSource(modbus_reader=reader, estimator=estimator)

        returned = source.get_theta(omega=1.0, direction=1, dt=0.05)
        assert math.isclose(returned, 0.05, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# DACOutput
# ---------------------------------------------------------------------------

class TestOmegaToVoltage:
    def test_zero_omega_gives_zero_voltage(self):
        assert _omega_to_voltage(0.0, gear_ratio=3) == 0.0

    def test_known_value_inner_axis(self):
        """Verify voltage for a concrete omega value with inner gear ratio."""
        # shaft_rpm = 1.0 * 60 / (2π) ≈ 9.549
        # motor_rpm = 9.549 * 3 ≈ 28.648
        # voltage = 28.648 / 600 * 10 ≈ 0.4775
        voltage = _omega_to_voltage(1.0, gear_ratio=3)
        expected = abs(1.0) * 60.0 / (2.0 * math.pi) * 3 / 600.0 * 10.0
        assert math.isclose(voltage, expected, rel_tol=1e-9)

    def test_known_value_outer_axis(self):
        voltage = _omega_to_voltage(0.5, gear_ratio=50)
        expected = abs(0.5) * 60.0 / (2.0 * math.pi) * 50 / 600.0 * 10.0
        assert math.isclose(voltage, expected, rel_tol=1e-9)

    def test_voltage_clamps_to_10v_maximum(self):
        # Very large omega should clamp at 10V
        v = _omega_to_voltage(1000.0, gear_ratio=50)
        assert v == 10.0

    def test_negative_omega_treated_as_magnitude(self):
        pos = _omega_to_voltage(1.0, gear_ratio=3)
        neg = _omega_to_voltage(-1.0, gear_ratio=3)
        assert math.isclose(pos, neg, rel_tol=1e-9)


class TestDACOutputDryRun:
    """All DACOutput tests use dry_run=True to avoid hardware imports."""

    def test_init_dry_run_does_not_raise(self):
        dac = DACOutput(dry_run=True)
        assert dac.dry_run is True

    def test_set_speed_within_limits_does_not_raise(self):
        dac = DACOutput(dry_run=True)
        # omega that maps to well below max RPM
        safe_omega = 1.0  # rad/s → ~9.5 RPM, far below 200 inner limit
        dac.set_speed(inner_omega=safe_omega, outer_omega=0.1)

    def test_set_speed_raises_when_inner_rpm_exceeds_limit(self):
        dac = DACOutput(dry_run=True)
        # INNER_MAX_RPM = 200; convert to rad/s and add margin
        # 200 RPM = 200 * 2π / 60 ≈ 20.94 rad/s
        over_limit_omega = INNER_MAX_RPM * 2.0 * math.pi / 60.0 * 1.1
        with pytest.raises(ValueError, match="Inner RPM"):
            dac.set_speed(inner_omega=over_limit_omega, outer_omega=0.1)

    def test_set_speed_raises_when_outer_rpm_exceeds_limit(self):
        dac = DACOutput(dry_run=True)
        # OUTER_MAX_RPM = 12; convert to rad/s and add margin
        # 12 RPM = 12 * 2π / 60 ≈ 1.257 rad/s
        over_limit_omega = OUTER_MAX_RPM * 2.0 * math.pi / 60.0 * 1.1
        with pytest.raises(ValueError, match="Outer RPM"):
            dac.set_speed(inner_omega=0.1, outer_omega=over_limit_omega)

    def test_write_voltage_raises_for_voltage_above_10(self):
        dac = DACOutput(dry_run=True)
        # _write_voltage is a private method; call directly with a dummy dac arg
        with pytest.raises(ValueError, match="out of range"):
            dac._write_voltage(None, 10.01)

    def test_write_voltage_raises_for_negative_voltage(self):
        dac = DACOutput(dry_run=True)
        with pytest.raises(ValueError, match="out of range"):
            dac._write_voltage(None, -0.001)

    def test_write_voltage_accepts_zero(self):
        dac = DACOutput(dry_run=True)
        dac._write_voltage(None, 0.0)  # must not raise

    def test_write_voltage_accepts_exactly_10(self):
        dac = DACOutput(dry_run=True)
        dac._write_voltage(None, 10.0)  # must not raise

    def test_stop_does_not_raise_in_dry_run(self):
        dac = DACOutput(dry_run=True)
        dac.stop()
