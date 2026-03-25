"""Unit tests for all 6 clinostat control strategies."""

import math
import random

import numpy as np
import pytest

from clinostat_rt.strategies.adaptive_blend import AdaptiveBlendStrategy
from clinostat_rt.strategies.constant import ConstantStrategy
from clinostat_rt.strategies.halton import HaltonStrategy, halton
from clinostat_rt.strategies.motor2_comod import Motor2ComodStrategy
from clinostat_rt.strategies.reciprocal_sinusoidal import ReciprocalSinusoidalStrategy
from clinostat_rt.strategies.sinusoidal import SinusoidalStrategy

W_MAX = 0.5
W_MIN = 0.1
DT = 0.01


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _random_thetas(n: int = 100, seed: int = 42) -> list[float]:
    rng = random.Random(seed)
    return [rng.uniform(-math.pi / 2, math.pi / 2) for _ in range(n)]


# ---------------------------------------------------------------------------
# ConstantStrategy
# ---------------------------------------------------------------------------

class TestConstantStrategy:
    def setup_method(self):
        self.s = ConstantStrategy(W_MAX, W_MIN, DT)

    def test_always_returns_w_max(self):
        omega, direction = self.s.get_omega(0.0)
        assert omega == W_MAX

    def test_always_returns_direction_plus_one(self):
        omega, direction = self.s.get_omega(0.0)
        assert direction == 1

    @pytest.mark.parametrize("theta", [0.0, 0.5, -0.5, math.pi / 2, -math.pi / 2, 1.23])
    def test_omega_constant_for_any_theta(self, theta):
        omega, direction = self.s.get_omega(theta)
        assert omega == W_MAX
        assert direction == 1


# ---------------------------------------------------------------------------
# SinusoidalStrategy
# ---------------------------------------------------------------------------

class TestSinusoidalStrategy:
    def setup_method(self):
        self.s = SinusoidalStrategy(W_MAX, W_MIN, DT)

    def test_at_theta_zero_returns_w_min(self):
        # cos(0)=1, so 1-|cos|=0, omega = w_min
        omega, _ = self.s.get_omega(0.0)
        assert math.isclose(omega, W_MIN, rel_tol=1e-9)

    def test_at_theta_pi_over_2_returns_w_max(self):
        # cos(pi/2)=0, so 1-|cos|=1, omega = w_max
        omega, _ = self.s.get_omega(math.pi / 2)
        assert math.isclose(omega, W_MAX, rel_tol=1e-6)

    def test_at_negative_theta_pi_over_2_returns_w_max(self):
        omega, _ = self.s.get_omega(-math.pi / 2)
        assert math.isclose(omega, W_MAX, rel_tol=1e-6)

    def test_direction_always_plus_one(self):
        for theta in [0.0, 0.5, -0.5, math.pi / 4]:
            _, direction = self.s.get_omega(theta)
            assert direction == 1

    def test_formula_correctness(self):
        theta = math.pi / 4
        expected = W_MIN + (W_MAX - W_MIN) * (1.0 - abs(math.cos(theta)))
        omega, _ = self.s.get_omega(theta)
        assert math.isclose(omega, expected, rel_tol=1e-9)

    def test_monotone_from_equator_to_pole(self):
        # omega should increase as |theta| increases from 0 to pi/2
        thetas = [i * (math.pi / 2) / 10 for i in range(11)]
        omegas = [self.s.get_omega(t)[0] for t in thetas]
        for i in range(len(omegas) - 1):
            assert omegas[i] <= omegas[i + 1] + 1e-12


# ---------------------------------------------------------------------------
# ReciprocalSinusoidalStrategy
# ---------------------------------------------------------------------------

class TestReciprocalSinusoidalStrategy:
    def setup_method(self):
        self.s = ReciprocalSinusoidalStrategy(W_MAX, W_MIN, DT)

    def test_at_theta_zero_returns_w_min(self):
        # cos(0)=1, so w_min/1 = w_min = 0.1
        omega, _ = self.s.get_omega(0.0)
        assert math.isclose(omega, W_MIN, rel_tol=1e-9)

    def test_near_pole_returns_w_max(self):
        # theta close to pi/2 -> cos(theta) near 0 -> clamped to w_max
        theta = math.pi / 2 - 0.001
        omega, _ = self.s.get_omega(theta)
        assert omega == W_MAX

    def test_exact_pole_returns_w_max(self):
        # cos(pi/2) < 1e-10 branch
        omega, _ = self.s.get_omega(math.pi / 2)
        assert omega == W_MAX

    def test_direction_always_plus_one(self):
        for theta in [0.0, 0.3, -0.3, math.pi / 4]:
            _, direction = self.s.get_omega(theta)
            assert direction == 1

    def test_formula_intermediate_angle(self):
        theta = math.pi / 4
        c = abs(math.cos(theta))
        expected = min(W_MIN / c, W_MAX)
        omega, _ = self.s.get_omega(theta)
        assert math.isclose(omega, expected, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# halton() function
# ---------------------------------------------------------------------------

class TestHaltonFunction:
    def test_halton_1_base2(self):
        assert math.isclose(halton(1, 2), 0.5, rel_tol=1e-9)

    def test_halton_2_base2(self):
        assert math.isclose(halton(2, 2), 0.25, rel_tol=1e-9)

    def test_halton_3_base2(self):
        assert math.isclose(halton(3, 2), 0.75, rel_tol=1e-9)

    def test_halton_4_base2(self):
        assert math.isclose(halton(4, 2), 0.125, rel_tol=1e-9)

    def test_halton_base3(self):
        assert math.isclose(halton(1, 3), 1.0 / 3, rel_tol=1e-9)
        assert math.isclose(halton(2, 3), 2.0 / 3, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# HaltonStrategy
# ---------------------------------------------------------------------------

class TestHaltonStrategy:
    def setup_method(self):
        self.s = HaltonStrategy(W_MAX, W_MIN, DT)

    def test_omega_in_range(self):
        for theta in _random_thetas(200):
            omega, _ = self.s.get_omega(theta)
            assert W_MIN <= omega <= W_MAX, f"omega={omega} out of [{W_MIN}, {W_MAX}]"

    def test_direction_is_plus_or_minus_one(self):
        for theta in _random_thetas(50):
            _, direction = self.s.get_omega(theta)
            assert direction in (-1, 1)

    def test_n_increments_over_calls(self):
        s = HaltonStrategy(W_MAX, W_MIN, DT)
        initial_n = s.n
        # Drive toward initial target until it changes, then n must have advanced
        for _ in range(5000):
            s.get_omega(0.0)
        assert s.n > initial_n


# ---------------------------------------------------------------------------
# AdaptiveBlendStrategy
# ---------------------------------------------------------------------------

class TestAdaptiveBlendStrategy:
    ALPHA = 0.778
    T_SWITCH = 30.0

    def _make_strategy(self):
        return AdaptiveBlendStrategy(
            W_MAX, W_MIN, DT,
            alpha=self.ALPHA,
            t_switch=self.T_SWITCH,
        )

    def test_initial_mode_is_halton(self):
        s = self._make_strategy()
        assert s._mode == "halton"

    def test_mode_switches_to_reciprocal_after_halton_phase(self):
        # Drive calls until the first mode change and verify the new mode.
        s = self._make_strategy()
        for _ in range(10_000):
            s.get_omega(0.0)
            if s._mode == "reciprocal":
                break
        assert s._mode == "reciprocal", "mode never switched to reciprocal"

    def test_mode_cycles_back_to_halton_after_full_period(self):
        # Drive calls until the mode has gone halton -> reciprocal -> halton.
        # Counting exact steps is fragile due to floating-point accumulation of
        # _t_mode inside the strategy, so we observe the state transitions directly.
        s = self._make_strategy()
        seen_reciprocal = False
        for _ in range(20_000):
            s.get_omega(0.0)
            if not seen_reciprocal and s._mode == "reciprocal":
                seen_reciprocal = True
            if seen_reciprocal and s._mode == "halton":
                break
        assert seen_reciprocal, "mode never reached reciprocal"
        assert s._mode == "halton", "mode never cycled back to halton"

    def test_omega_in_range_throughout(self):
        s = self._make_strategy()
        total_steps = int(2 * self.T_SWITCH / DT)
        thetas = _random_thetas(total_steps, seed=7)
        for theta in thetas:
            omega, _ = s.get_omega(theta)
            assert W_MIN <= omega <= W_MAX, f"omega={omega} out of [{W_MIN}, {W_MAX}]"


# ---------------------------------------------------------------------------
# Motor2ComodStrategy
# ---------------------------------------------------------------------------

class TestMotor2ComodStrategy:
    W2_BASE = 0.1
    W2_MIN = 0.01

    def setup_method(self):
        self.s = Motor2ComodStrategy(W_MAX, W_MIN, self.W2_BASE, self.W2_MIN, DT)

    def test_at_theta_zero_w2_equals_w2_base(self):
        # cos(0)=1, so w2 = max(w2_base * 1.0, w2_min) = w2_base
        _, _, w2 = self.s.get_omega_both(0.0)
        assert math.isclose(w2, self.W2_BASE, rel_tol=1e-9)

    def test_near_pole_w2_approaches_w2_min(self):
        # cos(theta) -> 0 near pole, w2 -> max(0, w2_min) = w2_min
        theta = math.pi / 2 - 1e-6
        _, _, w2 = self.s.get_omega_both(theta)
        assert math.isclose(w2, self.W2_MIN, rel_tol=1e-4)

    def test_at_theta_zero_w1_equals_w_min(self):
        # reciprocal sinusoidal: cos(0)=1 -> w_min/1 = w_min
        w1, _, _ = self.s.get_omega_both(0.0)
        assert math.isclose(w1, W_MIN, rel_tol=1e-9)

    def test_near_pole_w1_clamped_to_w_max(self):
        theta = math.pi / 2 - 1e-6
        w1, _, _ = self.s.get_omega_both(theta)
        assert w1 == W_MAX

    def test_direction_always_plus_one(self):
        for theta in _random_thetas(50):
            _, direction, _ = self.s.get_omega_both(theta)
            assert direction == 1

    def test_get_omega_delegates_to_get_omega_both(self):
        theta = 0.4
        w1_from_both, d_from_both, _ = self.s.get_omega_both(theta)
        # Reset to fresh instance so state matches
        s2 = Motor2ComodStrategy(W_MAX, W_MIN, self.W2_BASE, self.W2_MIN, DT)
        w1_from_single, d_from_single = s2.get_omega(theta)
        assert math.isclose(w1_from_both, w1_from_single, rel_tol=1e-9)
        assert d_from_both == d_from_single


# ---------------------------------------------------------------------------
# Parametrized range test for ALL strategies
# ---------------------------------------------------------------------------

STRATEGY_FACTORIES = [
    lambda: ConstantStrategy(W_MAX, W_MIN, DT),
    lambda: SinusoidalStrategy(W_MAX, W_MIN, DT),
    lambda: ReciprocalSinusoidalStrategy(W_MAX, W_MIN, DT),
    lambda: HaltonStrategy(W_MAX, W_MIN, DT),
    lambda: AdaptiveBlendStrategy(W_MAX, W_MIN, DT),
    lambda: Motor2ComodStrategy(W_MAX, W_MIN, 0.1, 0.01, DT),
]

STRATEGY_NAMES = [
    "ConstantStrategy",
    "SinusoidalStrategy",
    "ReciprocalSinusoidalStrategy",
    "HaltonStrategy",
    "AdaptiveBlendStrategy",
    "Motor2ComodStrategy",
]

_ALL_THETAS = _random_thetas(100, seed=99)


@pytest.mark.parametrize("factory,name", zip(STRATEGY_FACTORIES, STRATEGY_NAMES))
def test_omega_in_range_all_strategies(factory, name):
    """For every strategy, omega must stay in [w_min, w_max] for 100 random angles."""
    s = factory()
    out_of_range = []
    for theta in _ALL_THETAS:
        omega, _ = s.get_omega(theta)
        if not (W_MIN <= omega <= W_MAX):
            out_of_range.append((theta, omega))
    assert out_of_range == [], (
        f"{name}: omega out of [{W_MIN}, {W_MAX}] for theta/omega pairs: {out_of_range}"
    )
