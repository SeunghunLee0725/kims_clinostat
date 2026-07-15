"""
global_uniformity.py
====================
Additional global uniformity metrics for clinostat gravity-vector distributions.

Metrics:
  - D_std          : std of density-band D values  (ideal = 0)
  - H_norm         : normalised spherical Shannon entropy  (ideal = 1)
  - chi2, p_value  : chi-squared goodness-of-fit against isotropic expectation

Depends on clinostat_simulation_v2.py (same directory).
"""

import json
import math
import numpy as np
from scipy import stats

from clinostat_simulation_v2 import (
    run_simulation,
    compute_pole_index,
    compute_density_bands,
    W_MIN,
)

# ---------------------------------------------------------------------------
# Band geometry helper (mirrors clinostat_simulation_v2 area formula)
# ---------------------------------------------------------------------------
_BANDS = [(t1, t1 + 10) for t1 in range(0, 90, 10)]  # 9 bands

def _area_fraction(t1_deg, t2_deg):
    """Fractional solid-angle of a latitude band using the sin formula."""
    return abs(math.sin(math.radians(t2_deg)) - math.sin(math.radians(t1_deg)))


# ---------------------------------------------------------------------------
# 1. D_std
# ---------------------------------------------------------------------------
def compute_D_std(theta_arr):
    """
    Compute the standard deviation of the 9 latitude-band D values.

    A perfectly uniform distribution gives D_i = 1 for all bands, so
    D_std = 0 is ideal.

    Parameters
    ----------
    theta_arr : np.ndarray
        Motor-1 angle time-series (radians).

    Returns
    -------
    float
        Standard deviation of the 9 D values.
    """
    bands = compute_density_bands(theta_arr)
    d_values = [bands[(t1, t2)] for t1, t2 in _BANDS]
    return float(np.std(d_values))


# ---------------------------------------------------------------------------
# 2. Spherical Shannon entropy (normalised)
# ---------------------------------------------------------------------------
def compute_spherical_entropy(theta_arr):
    """
    Normalised spherical Shannon entropy.

    Each latitude band i contributes probability mass
        p_i = D_i * area_fraction_i
    After normalisation so that sum(p_i) = 1, the Shannon entropy is
        H = -sum(p_i * log(p_i))
    and we return H / log(9) so that 1.0 means perfectly uniform.

    Parameters
    ----------
    theta_arr : np.ndarray
        Motor-1 angle time-series (radians).

    Returns
    -------
    float
        Normalised entropy in [0, 1].  1.0 is ideal (uniform).
    """
    bands = compute_density_bands(theta_arr)

    # Raw probability mass for each band
    p_raw = np.array(
        [bands[(t1, t2)] * _area_fraction(t1, t2) for t1, t2 in _BANDS],
        dtype=float,
    )

    total = p_raw.sum()
    if total == 0.0:
        return 0.0

    p = p_raw / total  # normalise to probability distribution

    # Shannon entropy (skip zero-probability bins to avoid log(0))
    mask = p > 0.0
    H = -float(np.sum(p[mask] * np.log(p[mask])))

    H_max = math.log(9)  # 9 equal-weight bands → max entropy
    return H / H_max


# ---------------------------------------------------------------------------
# 3. Chi-squared uniformity test
# ---------------------------------------------------------------------------
def compute_chi2_uniformity(theta_arr):
    """
    Chi-squared goodness-of-fit test against isotropic expectation.

    Observed counts O_i are the number of time-step samples in each 10°
    latitude band.  Expected counts E_i = N_total * area_fraction_i, where
    area_fraction_i uses the sin-based spherical geometry.

    Parameters
    ----------
    theta_arr : np.ndarray
        Motor-1 angle time-series (radians).

    Returns
    -------
    (chi2_stat, p_value) : (float, float)
        chi2_stat : chi-squared statistic (lower is more uniform)
        p_value   : survival-function p-value (df = 8);
                    large p-value means consistent with uniform.
    """
    N = len(theta_arr)
    if N == 0:
        return (float("nan"), float("nan"))

    theta_norm = theta_arr % (2 * np.pi)
    lat_deg = np.abs(np.degrees(np.arcsin(np.sin(theta_norm))))

    chi2_stat = 0.0
    for t1, t2 in _BANDS:
        O_i = float(np.sum((lat_deg >= t1) & (lat_deg < t2)))
        E_i = N * _area_fraction(t1, t2)
        if E_i > 0:
            chi2_stat += (O_i - E_i) ** 2 / E_i

    p_value = float(stats.chi2.sf(chi2_stat, df=8))
    return (float(chi2_stat), p_value)


# ---------------------------------------------------------------------------
# Main: compare strategies
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    STRATEGIES = [
        "constant",
        "reciprocal",
        "smooth_sat",
        "halton",
        "halton_blend",
        "motor2_comod",
    ]

    RATIO = 5          # w_max / W_MIN
    W_MAX = W_MIN * RATIO
    T_HOURS = 2.0

    np.random.seed(42)

    results = {}

    # ---- simulated strategies ----
    for strat in STRATEGIES:
        sim = run_simulation(strat, W_MAX, T_hours=T_HOURS, n_trials=1)
        theta = sim["theta"]

        pole_idx  = compute_pole_index(theta, 5.0)
        d_std     = compute_D_std(theta)
        h_norm    = compute_spherical_entropy(theta)
        chi2, pv  = compute_chi2_uniformity(theta)

        results[strat] = {
            "pole_index_5deg": pole_idx,
            "D_std":           d_std,
            "H_norm":          h_norm,
            "chi2":            chi2,
            "p_value":         pv,
        }

    # ---- ideal reference: uniform random latitudes on a sphere ----
    # To sample uniform latitudes on a sphere: lat = arcsin(U(-1,1))
    N_ref = int(T_HOURS * 3600 / 0.01) + 1  # same sample count as simulation
    u = np.random.uniform(-1.0, 1.0, N_ref)
    theta_ref = np.arcsin(u)                  # latitude angles (rad)

    pole_idx  = compute_pole_index(theta_ref, 5.0)
    d_std     = compute_D_std(theta_ref)
    h_norm    = compute_spherical_entropy(theta_ref)
    chi2, pv  = compute_chi2_uniformity(theta_ref)

    results["ideal_uniform"] = {
        "pole_index_5deg": pole_idx,
        "D_std":           d_std,
        "H_norm":          h_norm,
        "chi2":            chi2,
        "p_value":         pv,
    }

    # ---- save JSON (all keys are strings) ----
    out_path = "/Users/lee_ai_labtop/dev/Research/20260311_clinostat_paper/global_uniformity_results.json"
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"Results saved to {out_path}\n")

    # ---- formatted table ----
    header = f"{'Strategy':<20} {'I(5°)':>8} {'D_std':>8} {'H_norm':>8} {'χ²':>12} {'p-value':>10}"
    sep    = "-" * len(header)
    print(header)
    print(sep)

    row_order = STRATEGIES + ["ideal_uniform"]
    for name in row_order:
        r = results[name]
        print(
            f"{name:<20} "
            f"{r['pole_index_5deg']:>8.4f} "
            f"{r['D_std']:>8.4f} "
            f"{r['H_norm']:>8.4f} "
            f"{r['chi2']:>12.2f} "
            f"{r['p_value']:>10.4f}"
        )
