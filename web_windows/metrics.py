"""
Real-time gravity-vector metrics — npj Microgravity (Kim et al. 2026 + this work).

Each push() consumes a gravity-direction unit-vector sample (gx, gy, gz)
and updates the following metrics in O(1):

    I(5°)            relative pole concentration index               (Eq. 4)
    D[θ₁,θ₂] × 9     latitude-band density (10° bands)               (Eq. 5)
    D_std            std of D over the 9 bands                       (Eq. 15)
    H_norm           normalised Shannon entropy                      (Eq. 16)
    χ²               chi-squared discrepancy vs spherical-uniform    (Eq. 17)
    taSMG            ‖ḡ(t)‖ = ‖(1/T)∫g dt‖; settling time at <1e-3G

The gravity-vector latitude is computed as

    lat(g) = arcsin(-gy / ‖g‖)        (paper Eq. 11: gy = -sin θ)

so a sample at the rotation pole has |lat| → 90°.

The "9 bands" fold both hemispheres into 0-10, 10-20, …, 80-90 deg using |lat|.
This matches the paper's convention (Methods, Eq. 5 + Table 2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from collections import deque
from typing import Iterable

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────
N_BANDS = 9                              # 10° bands, |lat| ∈ [0, 90]
BAND_EDGES_DEG = tuple(range(0, 91, 10)) # (0,10,20,...,90)
POLE_CAP_DEG = 5.0                       # I(5°)
TASMG_THRESHOLD_G = 1e-3                 # paper: 10⁻³ G

# Pre-computed band sphere-area fractions: |sin θ₂ − sin θ₁| / 1.0
# (one hemisphere; both hemispheres folded into |lat| so the area fraction
# of |lat| ∈ [θ₁,θ₂] is exactly sin θ₂ − sin θ₁.)
_BAND_AREA_FRAC = tuple(
    math.sin(math.radians(BAND_EDGES_DEG[i + 1])) - math.sin(math.radians(BAND_EDGES_DEG[i]))
    for i in range(N_BANDS)
)
# Pole-cap area fraction for I(θ₀): for |lat| > 90°−θ₀, area frac = 1 − cos θ₀.
# Equivalently |lat| ≥ 90°−5° = 85° → 1 − cos(5°) ≈ 0.00381.
_POLE_AREA_FRAC = 1.0 - math.cos(math.radians(POLE_CAP_DEG))

# Latitude (deg) threshold above which a sample falls inside the 5° pole cap
_POLE_LAT_THRESHOLD_DEG = 90.0 - POLE_CAP_DEG  # = 85°


# ─────────────────────────────────────────────────────────────────────────────
# Core class
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class GravityMetrics:
    """Running gravity-vector statistics. Thread-unsafe — wrap with a lock
    if accessed from multiple threads simultaneously."""

    sphere_buffer_max: int = 50000
    sphere_decimate: int = 1  # only keep every Nth sample for sphere viz

    # ---- internal running state ----
    n_total: int = 0
    n_pole: int = 0
    band_counts: list[int] = field(default_factory=lambda: [0] * N_BANDS)

    # taSMG: cumulative sum of g vectors
    gx_sum: float = 0.0
    gy_sum: float = 0.0
    gz_sum: float = 0.0
    tasmg_settled_at: float | None = None   # first time |ḡ| < threshold (s)
    last_tasmg_G: float = 0.0
    t_first: float | None = None
    t_last: float = 0.0

    # ring buffer of sphere points
    _sphere_pts: deque = field(default_factory=lambda: deque())
    _push_count: int = 0

    # ─────────────────────────────────────────────────────────────────────
    def reset(self) -> None:
        self.n_total = 0
        self.n_pole = 0
        self.band_counts = [0] * N_BANDS
        self.gx_sum = self.gy_sum = self.gz_sum = 0.0
        self.tasmg_settled_at = None
        self.last_tasmg_G = 0.0
        self.t_first = None
        self.t_last = 0.0
        self._sphere_pts.clear()
        self._push_count = 0

    # ─────────────────────────────────────────────────────────────────────
    def push(self, gx: float, gy: float, gz: float, t: float) -> None:
        """Consume one gravity-direction sample.

        gx, gy, gz : components of the gravity unit-vector in lab/sample frame
                     (will be normalised internally).
        t          : timestamp in seconds (monotonic).
        """
        norm = math.sqrt(gx * gx + gy * gy + gz * gz)
        if norm < 1e-9:
            return
        ux, uy, uz = gx / norm, gy / norm, gz / norm

        # latitude in degrees, |lat| ∈ [0, 90]
        lat_rad = math.asin(max(-1.0, min(1.0, -uy)))  # paper convention
        lat_abs_deg = abs(math.degrees(lat_rad))

        # band index 0..N_BANDS-1 (clip the equator-edge case)
        b = int(lat_abs_deg // 10)
        if b >= N_BANDS:
            b = N_BANDS - 1
        self.band_counts[b] += 1
        self.n_total += 1

        if lat_abs_deg >= _POLE_LAT_THRESHOLD_DEG:
            self.n_pole += 1

        # taSMG
        self.gx_sum += ux
        self.gy_sum += uy
        self.gz_sum += uz
        n = self.n_total
        gbar_mag = math.sqrt(
            (self.gx_sum / n) ** 2
            + (self.gy_sum / n) ** 2
            + (self.gz_sum / n) ** 2
        )
        self.last_tasmg_G = gbar_mag

        if self.t_first is None:
            self.t_first = t
        self.t_last = t
        if self.tasmg_settled_at is None and gbar_mag < TASMG_THRESHOLD_G and n > 100:
            self.tasmg_settled_at = t - self.t_first

        # sphere ring buffer
        self._push_count += 1
        if self._push_count % self.sphere_decimate == 0:
            if len(self._sphere_pts) >= self.sphere_buffer_max:
                self._sphere_pts.popleft()
            self._sphere_pts.append((ux, uy, uz))

    # ─────────────────────────────────────────────────────────────────────
    # Derived metrics
    # ─────────────────────────────────────────────────────────────────────
    def I_pole(self) -> float:
        """I(5°) = (n_pole / n_total) / (1 - cos 5°). Eq. 4."""
        if self.n_total == 0:
            return 0.0
        return (self.n_pole / self.n_total) / _POLE_AREA_FRAC

    def band_density(self) -> list[float]:
        """D[i] for i=0..8 (10° bands, |lat| folded). Eq. 5.
        D=1 ⇔ ideal area-weighted uniform."""
        if self.n_total == 0:
            return [0.0] * N_BANDS
        return [
            (self.band_counts[i] / self.n_total) / _BAND_AREA_FRAC[i]
            for i in range(N_BANDS)
        ]

    def D_std(self) -> float:
        D = self.band_density()
        m = sum(D) / N_BANDS
        var = sum((d - m) ** 2 for d in D) / N_BANDS
        return math.sqrt(var)

    def H_norm(self) -> float:
        """Equal-band normalised Shannon entropy. Eq. 16.
        Note: spherical-uniform need not give H=1 (paper Discussion)."""
        if self.n_total == 0:
            return 0.0
        H = 0.0
        for c in self.band_counts:
            if c == 0:
                continue
            p = c / self.n_total
            H -= p * math.log(p)
        return H / math.log(N_BANDS)

    def chi2(self) -> float:
        """χ² discrepancy vs area-weighted uniform expectation. Eq. 17."""
        if self.n_total == 0:
            return 0.0
        s = 0.0
        for i in range(N_BANDS):
            E = self.n_total * _BAND_AREA_FRAC[i]
            if E > 0:
                s += (self.band_counts[i] - E) ** 2 / E
        return s

    def tasmg_G(self) -> float:
        return self.last_tasmg_G

    def sphere_points(self, max_points: int = 800) -> list[tuple[float, float, float]]:
        """Down-sample the ring buffer for plotly transmission."""
        if not self._sphere_pts:
            return []
        n = len(self._sphere_pts)
        if n <= max_points:
            return list(self._sphere_pts)
        step = n // max_points
        # take every `step` from a snapshot list to avoid mutating deque
        snap = list(self._sphere_pts)
        return snap[::step][:max_points]

    def snapshot(self, include_sphere: bool = True) -> dict:
        """JSON-serialisable summary for the WebSocket payload."""
        out = {
            "n": self.n_total,
            "I5": round(self.I_pole(), 4),
            "D": [round(d, 4) for d in self.band_density()],
            "D_std": round(self.D_std(), 4),
            "H_norm": round(self.H_norm(), 4),
            "chi2": round(self.chi2(), 1),
            "tasmg_G": round(self.last_tasmg_G, 6),
            "tasmg_settled_at": (
                round(self.tasmg_settled_at, 2) if self.tasmg_settled_at is not None else None
            ),
            "elapsed": round(self.t_last - (self.t_first or 0.0), 2),
        }
        if include_sphere:
            out["sphere"] = [
                [round(x, 4), round(y, 4), round(z, 4)]
                for (x, y, z) in self.sphere_points()
            ]
        return out


# ─────────────────────────────────────────────────────────────────────────────
# Coordinate helpers
# ─────────────────────────────────────────────────────────────────────────────
def gravity_vector_from_angles(theta: float, phi: float) -> tuple[float, float, float]:
    """Paper Eq. 11:
        g = (cos θ · sin φ,  −sin θ,  −cos θ · cos φ)
    θ : Motor 1 (inner) angle in rad
    φ : Motor 2 (outer) angle in rad
    Returns a unit-magnitude vector (the formula above already has |g|=1)."""
    ct = math.cos(theta)
    st = math.sin(theta)
    cp = math.cos(phi)
    sp = math.sin(phi)
    return (ct * sp, -st, -ct * cp)


def normalised_imu(ax: float, ay: float, az: float) -> tuple[float, float, float]:
    """Normalise an IMU accelerometer reading (in g units) to a unit vector.
    Returns (0,0,0) if magnitude is below 0.1 G (sensor off / freefall)."""
    n = math.sqrt(ax * ax + ay * ay + az * az)
    if n < 0.1:
        return (0.0, 0.0, 0.0)
    return (ax / n, ay / n, az / n)
