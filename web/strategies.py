"""
Clinostat control strategies — direct ports of the strategies analysed in
Kim et al. (2026) and the Fibonacci-derived latitude-dwell strategy of this
project's npj Microgravity manuscript.

Every Strategy exposes the same interface

    s.reset()
    s.step(t, theta_inner_rad) -> (outer_rpm, inner_rpm)

where (outer_rpm, inner_rpm) are *output-shaft* RPMs (post-gear, the same
units used everywhere in control_loop.py).  Values may be NEGATIVE when the
strategy requires reverse rotation (Halton, Adaptive Blend, Fibonacci);
control_loop.py is responsible for either honouring the sign (bidirectional
motors) or clamping to non-negative (unidirectional motors — only the
non-targeting strategies will then reproduce paper values).

The inner axis = Motor 1 = θ of the paper; the outer axis = Motor 2 = φ.

Default operating point (paper Methods §"Simulation framework"):
    ω_min = 0.1 rad/s     (output-shaft) ≈ 0.955 RPM
    ω_max = 0.5 rad/s     (ratio r = 5)  ≈ 4.775 RPM
    ω₂,base = 0.1 rad/s   (outer base)   ≈ 0.955 RPM
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

RAD_S_TO_RPM = 60.0 / (2.0 * math.pi)   # ≈ 9.5493

# Paper defaults (rad/s, output-shaft)
W_MIN_DEFAULT = 0.1
W_MAX_DEFAULT = 0.5     # ratio = 5
W2_BASE_DEFAULT = 0.1
W2_MIN_DEFAULT = 0.01   # Motor 2 floor (Eq. 11)

# Adaptive blend α lookup (Table 1, empirical)
ALPHA_TABLE = {
    1: 0.86, 2: 0.84, 3: 0.79, 4: 0.90, 5: 0.778,
    7: 0.75, 10: 0.70, 15: 0.74, 20: 0.65, 30: 0.51, 40: 0.48,
}

PHI_GOLDEN = (1.0 + math.sqrt(5.0)) / 2.0
TASMG_THRESHOLD = 1e-3


def _alpha_for_ratio(ratio: float) -> float:
    """Hill-regression fallback for ratios not in ALPHA_TABLE. Paper Eq. 1."""
    return 0.867 / (1.0 + (ratio / 45.0) ** 1.26)


# ─────────────────────────────────────────────────────────────────────────────
# Base
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Strategy:
    """Stateless base. Override step()."""
    w_min: float = W_MIN_DEFAULT
    w_max: float = W_MAX_DEFAULT
    w2_base: float = W2_BASE_DEFAULT

    name: str = "base"

    def reset(self) -> None:
        pass

    def step(self, t: float, theta_inner_rad: float) -> tuple[float, float]:
        return (self.w2_base * RAD_S_TO_RPM, self.w_max * RAD_S_TO_RPM)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Constant
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class ConstantStrategy(Strategy):
    inner_rad_s: float = W_MAX_DEFAULT
    outer_rad_s: float = W2_BASE_DEFAULT
    name: str = "constant"

    def step(self, t, theta_inner_rad):
        return (self.outer_rad_s * RAD_S_TO_RPM,
                self.inner_rad_s * RAD_S_TO_RPM)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Reciprocal sinusoidal (paper Eq. 3 / Kim et al.)
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class ReciprocalSinusoidalStrategy(Strategy):
    name: str = "reciprocal_sinusoidal"

    def _w1(self, theta: float) -> float:
        c = abs(math.cos(theta))
        if c < 1e-10:
            return self.w_max
        return min(self.w_min / c, self.w_max)

    def step(self, t, theta_inner_rad):
        w1 = self._w1(theta_inner_rad)
        return (self.w2_base * RAD_S_TO_RPM, w1 * RAD_S_TO_RPM)


# ─────────────────────────────────────────────────────────────────────────────
# 3. Halton quasi-random target chasing (paper Methods)
# ─────────────────────────────────────────────────────────────────────────────
def _halton(n: int, base: int = 2) -> float:
    """n-th element of the Halton sequence."""
    result, f, i = 0.0, 1.0 / base, n
    while i > 0:
        result += f * (i % base)
        i //= base
        f /= base
    return result


@dataclass
class HaltonStrategy(Strategy):
    """Paper Eq. 10:  w1 = |θ_target − θ| / (2 Δt)  clipped to [ω_min, ω_max].
    Δt is the paper's 10 ms simulation tick, so in practice this saturates
    at ω_max almost always — the motor "jumps" to each Halton target."""
    name: str = "halton"
    arrival_tol_rad: float = 0.01      # ≈ 0.57° (paper)
    approach_horizon_s: float = 0.02   # = 2·Δt with Δt=0.01 (paper)
    _idx: int = 0
    _target_theta: float = 0.0
    _direction: int = 1

    def reset(self):
        self._idx = 0
        self._target_theta = self._next_target()

    def _next_target(self) -> float:
        h = _halton(self._idx + 1, base=2)
        # inverse CDF for spherical-uniform latitude: arccos(1-2h) - π/2
        theta = math.acos(max(-1.0, min(1.0, 1.0 - 2.0 * h))) - math.pi / 2.0
        self._idx += 1
        return theta

    def step(self, t, theta_inner_rad):
        diff = self._target_theta - theta_inner_rad
        # Wrap to [-π, π] to find shortest path
        diff = (diff + math.pi) % (2.0 * math.pi) - math.pi

        if abs(diff) < self.arrival_tol_rad:
            self._target_theta = self._next_target()
            diff = self._target_theta - theta_inner_rad
            diff = (diff + math.pi) % (2.0 * math.pi) - math.pi

        w1 = abs(diff) / self.approach_horizon_s
        w1 = max(self.w_min, min(w1, self.w_max))
        sign = 1.0 if diff >= 0 else -1.0
        return (self.w2_base * RAD_S_TO_RPM, sign * w1 * RAD_S_TO_RPM)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Adaptive bias-complementary blend (paper §"Adaptive blending")
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class AdaptiveBlendStrategy(Strategy):
    """Time-interleaves Halton mode (fraction α of T_switch) with reciprocal
    sinusoidal mode (1-α). α is looked up by current ω_max/ω_min ratio."""
    name: str = "adaptive_blend"
    t_switch_s: float = 30.0
    alpha: float | None = None   # None ⇒ derive from ratio

    _halton: HaltonStrategy = field(default_factory=HaltonStrategy)
    _recip: ReciprocalSinusoidalStrategy = field(default_factory=ReciprocalSinusoidalStrategy)

    def reset(self):
        if self.alpha is None:
            ratio = self.w_max / max(self.w_min, 1e-6)
            self.alpha = ALPHA_TABLE.get(
                int(round(ratio)), _alpha_for_ratio(ratio)
            )
        self._halton.w_min = self._recip.w_min = self.w_min
        self._halton.w_max = self._recip.w_max = self.w_max
        self._halton.w2_base = self._recip.w2_base = self.w2_base
        self._halton.reset()
        self._recip.reset()

    def step(self, t, theta_inner_rad):
        if self.alpha is None:
            self.reset()
        phase = (t % self.t_switch_s) / self.t_switch_s   # 0..1
        if phase < self.alpha:
            return self._halton.step(t, theta_inner_rad)
        return self._recip.step(t, theta_inner_rad)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Fibonacci lattice target-dwell (this work)
# ─────────────────────────────────────────────────────────────────────────────
def _fibonacci_lattice(N: int) -> tuple[list[float], list[float]]:
    """N near-uniform points on the sphere via the golden-angle spiral.
    Returns (lat_rad, lon_rad) lists."""
    lats, lons = [], []
    for i in range(N):
        z = 1.0 - 2.0 * i / max(1, N - 1)
        z = max(-1.0, min(1.0, z))
        lats.append(math.asin(z))
        lons.append((2.0 * math.pi * i / PHI_GOLDEN) % (2.0 * math.pi))
    return lats, lons


def _antipodal_order(lats: list[float], lons: list[float]) -> list[int]:
    """Greedy antipodal-pairing order. After each point, jump to the unused
    point closest to its antipode, then nearest neighbour, repeating."""
    N = len(lats)
    coords = [
        (math.cos(la) * math.cos(lo),
         math.cos(la) * math.sin(lo),
         math.sin(la))
        for la, lo in zip(lats, lons)
    ]
    used = [False] * N
    order = [0]
    used[0] = True
    while len(order) < N:
        cx, cy, cz = coords[order[-1]]
        # Nearest to antipode = max distance to current point
        best_idx, best_dist = -1, -1.0
        for j in range(N):
            if used[j]:
                continue
            dx, dy, dz = coords[j][0] + cx, coords[j][1] + cy, coords[j][2] + cz
            # dist² to antipode of current = |coords[j] − (−curr)|²
            d2 = dx * dx + dy * dy + dz * dz
            # we want min, but careful: want min distance to antipode
            # = min |coords[j] + curr|²
            # Actually let me redo: antipode of curr is -curr. dist² = |j - (-curr)|² = |j + curr|².
            # That's exactly d2. So pick min d2.
            if best_idx < 0 or d2 < best_dist:
                best_dist = d2
                best_idx = j
        used[best_idx] = True
        order.append(best_idx)
        if len(order) >= N:
            break
        # Nearest-neighbour to the just-added antipode point
        cx2, cy2, cz2 = coords[best_idx]
        nxt_idx, nxt_dist = -1, -1.0
        for j in range(N):
            if used[j]:
                continue
            dx = coords[j][0] - cx2
            dy = coords[j][1] - cy2
            dz = coords[j][2] - cz2
            d2 = dx * dx + dy * dy + dz * dz
            if nxt_idx < 0 or d2 < nxt_dist:
                nxt_dist = d2
                nxt_idx = j
        used[nxt_idx] = True
        order.append(nxt_idx)
    return order


@dataclass
class FibonacciLatticeDwellStrategy(Strategy):
    """N=500, T_dwell=5 s, antipodal order, equal dwell — paper's
    recommended latitude-band-uniform configuration.

    Motor 1 visits each Fibonacci latitude target in antipodal order and
    dwells for T_dwell seconds at that target latitude.  Motor 2 runs
    continuously at ω₂,base — azimuth is sampled by continuous Motor 2
    rotation during dwell (no φ target)."""
    name: str = "fibonacci_lattice_dwell"
    N_points: int = 500
    T_dwell_s: float = 5.0
    arrival_tol_rad: float = 0.01
    approach_horizon_s: float = 0.02   # paper: |diff|/(2·Δt), Δt=0.01

    _targets: list[float] = field(default_factory=list)
    _idx: int = 0
    _dwell_until: float = 0.0
    _in_transit: bool = True

    def reset(self):
        lats, lons = _fibonacci_lattice(self.N_points)
        order = _antipodal_order(lats, lons)
        # Only latitudes used as targets (paper: lon sampled by continuous M2)
        self._targets = [lats[i] for i in order]
        self._idx = 0
        self._dwell_until = 0.0
        self._in_transit = True

    def step(self, t, theta_inner_rad):
        if not self._targets:
            self.reset()
        target = self._targets[self._idx % len(self._targets)]
        diff = (target - theta_inner_rad + math.pi) % (2.0 * math.pi) - math.pi
        sign = 1.0 if diff >= 0 else -1.0

        if self._in_transit:
            if abs(diff) < self.arrival_tol_rad:
                self._in_transit = False
                self._dwell_until = t + self.T_dwell_s
                w1 = 0.0   # hold (continuous M2 keeps azimuth changing)
                sign = 1.0
            else:
                w1 = abs(diff) / self.approach_horizon_s
                w1 = max(self.w_min, min(w1, self.w_max))
        else:
            if t >= self._dwell_until:
                self._idx += 1
                self._in_transit = True
                target = self._targets[self._idx % len(self._targets)]
                diff = (target - theta_inner_rad + math.pi) % (2.0 * math.pi) - math.pi
                sign = 1.0 if diff >= 0 else -1.0
                w1 = abs(diff) / self.approach_horizon_s
                w1 = max(self.w_min, min(w1, self.w_max))
            else:
                w1 = 0.0   # dwell — motor held
                sign = 1.0

        return (self.w2_base * RAD_S_TO_RPM, sign * w1 * RAD_S_TO_RPM)


# ─────────────────────────────────────────────────────────────────────────────
# 6. Motor 2 co-modulation (paper Eq. 11)
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Motor2ComodulationStrategy(Strategy):
    """Motor 1 follows reciprocal sinusoidal; Motor 2 speed is co-modulated:

        ω₂(t) = max(ω₂,base · |cos θ(t)|, ω₂,min)        (Eq. 11)

    Reduces taSMG settling 6.01h → 4.15h without changing the Motor 1
    latitude distribution."""
    name: str = "motor2_comodulation"
    w2_min: float = W2_MIN_DEFAULT

    _recip: ReciprocalSinusoidalStrategy = field(default_factory=ReciprocalSinusoidalStrategy)

    def reset(self):
        self._recip.w_min = self.w_min
        self._recip.w_max = self.w_max
        self._recip.w2_base = self.w2_base
        self._recip.reset()

    def step(self, t, theta_inner_rad):
        _, inner_rpm = self._recip.step(t, theta_inner_rad)
        w2 = max(self.w2_base * abs(math.cos(theta_inner_rad)), self.w2_min)
        return (w2 * RAD_S_TO_RPM, inner_rpm)


# ─────────────────────────────────────────────────────────────────────────────
# Registry + factory
# ─────────────────────────────────────────────────────────────────────────────
STRATEGY_REGISTRY: dict[str, type[Strategy]] = {
    "constant": ConstantStrategy,
    "reciprocal_sinusoidal": ReciprocalSinusoidalStrategy,
    "halton": HaltonStrategy,
    "adaptive_blend": AdaptiveBlendStrategy,
    "fibonacci_lattice_dwell": FibonacciLatticeDwellStrategy,
    "motor2_comodulation": Motor2ComodulationStrategy,
}


STRATEGY_PRESETS = {
    # name : (description_kr, default kwargs producing the paper's recommended op-point)
    "constant": {
        "description": "상수 속도 (재현용 baseline) — I(5°)≈14.6, D_std≈2.03",
        "params": {"inner_rad_s": 0.5, "outer_rad_s": 0.1},
        "formula": [
            "Outer: ω2 = outer_rad_s",
            "Inner: ω1 = inner_rad_s",
        ],
    },
    "reciprocal_sinusoidal": {
        "description": "Kim et al. (2026) 권장 — I(5°)≈4.50, D_std≈0.40",
        "params": {"w_min": 0.1, "w_max": 0.5, "w2_base": 0.1},
        "formula": [
            "Outer: ω2 = ω2,base",
            "Inner: ω1(θ) = min(ω_min / |cos θ|, ω_max)",
        ],
    },
    "halton": {
        "description": "Halton 준난수 — 적도 과집중, I(5°)≈0.03",
        "params": {"w_min": 0.1, "w_max": 0.5, "w2_base": 0.1},
        "formula": [
            "Outer: ω2 = ω2,base",
            "Inner: ω1 = sign(Δθ) · clip(|Δθ| / T_horizon, ω_min, ω_max)",
        ],
    },
    "adaptive_blend": {
        "description": "극관 최적 — I(5°)≈0.99 (T_switch=30s, α=0.778)",
        "params": {"w_min": 0.1, "w_max": 0.5, "w2_base": 0.1,
                   "t_switch_s": 30.0, "alpha": 0.778},
        "formula": [
            "Outer: ω2 = ω2,base",
            "Inner: α·Halton + (1-α)·Reciprocal, switched every T_switch",
        ],
    },
    "fibonacci_lattice_dwell": {
        "description": "★ 권장 — 위도 균일도 최적 (D_std≈0.087, I(5°)≈1.17)",
        "params": {"w_min": 0.1, "w_max": 0.5, "w2_base": 0.1,
                   "N_points": 500, "T_dwell_s": 5.0},
        "formula": [
            "Outer: ω2 = ω2,base",
            "Inner: transit with clip(|Δθ| / T_horizon, ω_min, ω_max), then dwell for T_dwell",
        ],
    },
    "motor2_comodulation": {
        "description": "taSMG 최단 — settling 4.15h (단, I(5°)≈4.50)",
        "params": {"w_min": 0.1, "w_max": 0.5, "w2_base": 0.1, "w2_min": 0.01},
        "formula": [
            "Outer: ω2(θ) = max(ω2,base · |cos θ|, ω2,min)",
            "Inner: ω1(θ) = min(ω_min / |cos θ|, ω_max)",
        ],
    },
}


def make_strategy(name: str, **kwargs) -> Strategy:
    if name not in STRATEGY_REGISTRY:
        raise ValueError(f"Unknown strategy: {name}. Choices: {list(STRATEGY_REGISTRY)}")
    cls = STRATEGY_REGISTRY[name]
    # Filter kwargs the dataclass actually accepts
    import dataclasses as _dc
    accepted = {f.name for f in _dc.fields(cls)}
    filtered = {k: v for k, v in kwargs.items() if k in accepted}
    s = cls(**filtered)
    s.reset()
    return s
