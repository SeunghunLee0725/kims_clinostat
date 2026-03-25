"""Unit tests for clinostat_rt.metrics."""

import math

import numpy as np
import pytest

from clinostat_rt.metrics import gravity_vector, tasmg_magnitude


# ---------------------------------------------------------------------------
# gravity_vector
# ---------------------------------------------------------------------------

class TestGravityVector:
    def test_theta0_phi0(self):
        gx, gy, gz = gravity_vector(0.0, 0.0)
        # cos(0)*sin(0)=0, -sin(0)=0, -cos(0)*cos(0)=-1
        assert math.isclose(gx, 0.0, abs_tol=1e-12)
        assert math.isclose(gy, 0.0, abs_tol=1e-12)
        assert math.isclose(gz, -1.0, rel_tol=1e-9)

    def test_theta_pi_over2_phi0(self):
        gx, gy, gz = gravity_vector(math.pi / 2, 0.0)
        # cos(pi/2)*sin(0)=0, -sin(pi/2)=-1, -cos(pi/2)*cos(0)~0
        assert math.isclose(gx, 0.0, abs_tol=1e-9)
        assert math.isclose(gy, -1.0, rel_tol=1e-9)
        assert math.isclose(gz, 0.0, abs_tol=1e-9)

    def test_theta0_phi_pi_over2(self):
        gx, gy, gz = gravity_vector(0.0, math.pi / 2)
        # cos(0)*sin(pi/2)=1, -sin(0)=0, -cos(0)*cos(pi/2)~0
        assert math.isclose(gx, 1.0, rel_tol=1e-9)
        assert math.isclose(gy, 0.0, abs_tol=1e-12)
        assert math.isclose(gz, 0.0, abs_tol=1e-9)

    def test_magnitude_is_always_1g(self):
        """The gravity vector magnitude should always be 1."""
        test_cases = [
            (0.0, 0.0),
            (math.pi / 4, 0.0),
            (math.pi / 4, math.pi / 4),
            (-math.pi / 4, math.pi / 3),
            (math.pi / 2, math.pi),
            (0.0, math.pi / 2),
        ]
        for theta, phi in test_cases:
            gx, gy, gz = gravity_vector(theta, phi)
            mag = math.sqrt(gx**2 + gy**2 + gz**2)
            assert math.isclose(mag, 1.0, rel_tol=1e-9), (
                f"magnitude={mag} != 1.0 at theta={theta}, phi={phi}"
            )

    @pytest.mark.parametrize("theta,phi", [
        (0.0, 0.0),
        (math.pi / 6, 0.0),
        (math.pi / 4, math.pi / 4),
        (-math.pi / 3, math.pi / 6),
        (math.pi / 2, 0.0),
        (0.0, math.pi / 2),
        (0.0, math.pi),
    ])
    def test_formula_matches_manual_calculation(self, theta, phi):
        gx, gy, gz = gravity_vector(theta, phi)
        expected_gx = math.cos(theta) * math.sin(phi)
        expected_gy = -math.sin(theta)
        expected_gz = -math.cos(theta) * math.cos(phi)
        assert math.isclose(gx, expected_gx, abs_tol=1e-12), f"gx mismatch at theta={theta}, phi={phi}"
        assert math.isclose(gy, expected_gy, abs_tol=1e-12), f"gy mismatch at theta={theta}, phi={phi}"
        assert math.isclose(gz, expected_gz, abs_tol=1e-12), f"gz mismatch at theta={theta}, phi={phi}"


# ---------------------------------------------------------------------------
# tasmg_magnitude
# ---------------------------------------------------------------------------

class TestTasmgMagnitude:
    def test_count_zero_returns_1(self):
        result = tasmg_magnitude(0.0, 0.0, 0.0, 0)
        assert result == 1.0

    def test_count_zero_ignores_sums(self):
        result = tasmg_magnitude(100.0, -50.0, 200.0, 0)
        assert result == 1.0

    def test_constant_downward_g_accumulated_100_times(self):
        # Constant g=(0,0,-1) accumulated 100 times -> g_bar = (0,0,-1), |g_bar|=1.0
        n = 100
        gx_sum = 0.0 * n
        gy_sum = 0.0 * n
        gz_sum = -1.0 * n
        result = tasmg_magnitude(gx_sum, gy_sum, gz_sum, n)
        assert math.isclose(result, 1.0, rel_tol=1e-9)

    def test_opposite_vectors_cancel_to_near_zero(self):
        # Alternate (0,0,-1) and (0,0,+1) — net sum is zero
        n = 200  # even number
        gx_sum = 0.0
        gy_sum = 0.0
        gz_sum = 0.0  # equal positive and negative contributions
        result = tasmg_magnitude(gx_sum, gy_sum, gz_sum, n)
        assert math.isclose(result, 0.0, abs_tol=1e-12)

    def test_partial_cancellation(self):
        # 3 vectors at (0,0,-1) and 1 at (0,0,+1): net gz_sum = -2, g_bar = -0.5
        n = 4
        gx_sum = 0.0
        gy_sum = 0.0
        gz_sum = -2.0
        result = tasmg_magnitude(gx_sum, gy_sum, gz_sum, n)
        assert math.isclose(result, 0.5, rel_tol=1e-9)

    def test_x_only_component(self):
        n = 10
        gx_sum = 1.0 * n
        gy_sum = 0.0
        gz_sum = 0.0
        result = tasmg_magnitude(gx_sum, gy_sum, gz_sum, n)
        assert math.isclose(result, 1.0, rel_tol=1e-9)

    def test_vector_sum_formula(self):
        # Manual: g_bar = (gx_sum/n, gy_sum/n, gz_sum/n), |g_bar| via Pythagoras
        gx_sum, gy_sum, gz_sum, n = 3.0, 4.0, 0.0, 10
        expected = math.sqrt((3.0 / 10)**2 + (4.0 / 10)**2 + 0.0)
        result = tasmg_magnitude(gx_sum, gy_sum, gz_sum, n)
        assert math.isclose(result, expected, rel_tol=1e-9)

    def test_accumulated_rotation_reduces_tasmg(self):
        """A full rotation in the xz-plane should yield a small taSMG."""
        n_steps = 1000
        gx_s = gy_s = gz_s = 0.0
        for i in range(n_steps):
            phi = 2 * math.pi * i / n_steps
            gx, gy, gz = gravity_vector(0.0, phi)
            gx_s += gx
            gy_s += gy
            gz_s += gz
        result = tasmg_magnitude(gx_s, gy_s, gz_s, n_steps)
        # Over a full revolution the average should be near zero
        assert result < 0.05, f"taSMG={result} too high after full rotation"
