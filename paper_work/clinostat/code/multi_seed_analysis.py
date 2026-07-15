"""
multi_seed_analysis.py
======================
Runs clinostat simulations across multiple random seeds to quantify
variability introduced by the unseeded ω₂ jitter in run_simulation().

Depends on: clinostat_simulation_v2.py (same directory)
"""

import json
import sys
import numpy as np
from scipy import stats

# Import from sibling module (no package install needed — same directory)
from clinostat_simulation_v2 import (
    run_simulation,
    compute_pole_index,
    compute_density_bands,
)

# ─────────────────────────────────────────────────────────────────────────────
# Constants (mirror clinostat_simulation_v2 defaults)
# ─────────────────────────────────────────────────────────────────────────────
W_MIN = 0.1          # rad/s  (matches clinostat_simulation_v2.W_MIN)
DEFAULT_RATIO = 5    # w_max / W_MIN
THETA0_DEG = 5.0     # pole-index cone half-angle [degrees]


# ─────────────────────────────────────────────────────────────────────────────
# 1. run_multi_seed
# ─────────────────────────────────────────────────────────────────────────────
def run_multi_seed(
    strategy_name,
    w_max,
    T_hours=2.0,
    n_seeds=10,
    compute_tasmg=False,
    T_tasmg_hours=8.0,
):
    """
    Run one strategy n_seeds times, each with a deterministic seed for ω₂ jitter.

    Parameters
    ----------
    strategy_name : str
        One of the strategy keys accepted by run_simulation().
    w_max : float
        Maximum angular velocity for motor 1 [rad/s].
    T_hours : float
        Simulation duration used when compute_tasmg=False.
    n_seeds : int
        Number of independent seeds.
    compute_tasmg : bool
        If True, use T_tasmg_hours and compute taSMG metrics.
    T_tasmg_hours : float
        Simulation duration used when compute_tasmg=True.

    Returns
    -------
    dict with keys:
        mean_I5, std_I5          : mean/std of I(5°) across seeds
        mean_D, std_D            : dicts with string keys for JSON serialisation
                                   keyed by "t1-t2" (e.g. "0-10")
        mean_tasmg, std_tasmg    : mean/std of taSMG time [h] (None if not computed)
        all_I5                   : list of per-seed I(5°) values
        all_tasmg                : list of per-seed taSMG times (empty if not computed)
        n_seeds                  : int
    """
    sim_T = T_tasmg_hours if compute_tasmg else T_hours

    all_I5 = []
    all_tasmg = []
    # Accumulate band densities: key -> list of per-seed values
    band_accum = {}

    for seed_idx in range(n_seeds):
        np.random.seed(seed_idx * 42 + 7)

        result = run_simulation(
            strategy_name,
            w_max,
            T_hours=sim_T,
            n_trials=1,
            compute_tasmg=compute_tasmg,
        )

        theta_arr = result["theta"]

        # Pole index I(5°)
        I5 = compute_pole_index(theta_arr, THETA0_DEG)
        all_I5.append(float(I5))

        # Density bands
        bands = compute_density_bands(theta_arr)
        for (t1, t2), d_val in bands.items():
            key = f"{t1}-{t2}"
            band_accum.setdefault(key, []).append(float(d_val))

        # taSMG
        if compute_tasmg and result["tasmg_time"] is not None:
            all_tasmg.append(float(result["tasmg_time"]))

    # Aggregate
    arr_I5 = np.array(all_I5)
    mean_I5 = float(np.mean(arr_I5))
    std_I5 = float(np.std(arr_I5, ddof=1)) if len(arr_I5) > 1 else 0.0

    mean_D = {k: float(np.mean(v)) for k, v in band_accum.items()}
    std_D = {
        k: float(np.std(v, ddof=1)) if len(v) > 1 else 0.0
        for k, v in band_accum.items()
    }

    if all_tasmg:
        arr_ta = np.array(all_tasmg)
        mean_tasmg = float(np.mean(arr_ta))
        std_tasmg = float(np.std(arr_ta, ddof=1)) if len(arr_ta) > 1 else 0.0
    else:
        mean_tasmg = None
        std_tasmg = None

    return {
        "mean_I5": mean_I5,
        "std_I5": std_I5,
        "mean_D": mean_D,
        "std_D": std_D,
        "mean_tasmg": mean_tasmg,
        "std_tasmg": std_tasmg,
        "all_I5": all_I5,
        "all_tasmg": all_tasmg,
        "n_seeds": n_seeds,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. compute_alpha_opt_ci
# ─────────────────────────────────────────────────────────────────────────────
def compute_alpha_opt_ci(n_seeds=10, w_max=0.5):
    """
    Compute the optimal blending weight α that minimises pole index by
    linearly mixing "reciprocal" (I_R) and "halton" (I_H) results.

        α_opt = (I_R - 1) / (I_R - I_H)

    Uses n_seeds paired runs (same seed for each pair).

    Parameters
    ----------
    n_seeds : int
    w_max   : float

    Returns
    -------
    dict with keys: mean, std, ci_lower, ci_upper (95 % CI, t-distribution)
    """
    all_alpha = []

    for seed_idx in range(n_seeds):
        # Reciprocal
        np.random.seed(seed_idx * 42 + 7)
        res_R = run_simulation("reciprocal", w_max, T_hours=2.0, n_trials=1)
        I_R = compute_pole_index(res_R["theta"], THETA0_DEG)

        # Halton (re-seed so jitter is independent but reproducible)
        np.random.seed(seed_idx * 42 + 7)
        res_H = run_simulation("halton", w_max, T_hours=2.0, n_trials=1)
        I_H = compute_pole_index(res_H["theta"], THETA0_DEG)

        denom = I_R - I_H
        if abs(denom) < 1e-12:
            # Strategies indistinguishable for this seed — skip
            continue

        alpha = (I_R - 1.0) / denom
        all_alpha.append(float(alpha))

    if len(all_alpha) < 2:
        return {"mean": None, "std": None, "ci_lower": None, "ci_upper": None}

    arr = np.array(all_alpha)
    n = len(arr)
    mean_a = float(np.mean(arr))
    std_a = float(np.std(arr, ddof=1))
    se = std_a / np.sqrt(n)
    # 95 % CI using two-tailed t-distribution
    t_crit = float(stats.t.ppf(0.975, df=n - 1))
    ci_lower = mean_a - t_crit * se
    ci_upper = mean_a + t_crit * se

    return {
        "mean": mean_a,
        "std": std_a,
        "ci_lower": float(ci_lower),
        "ci_upper": float(ci_upper),
        "n_valid": n,
        "all_alpha": all_alpha,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. Main block
# ─────────────────────────────────────────────────────────────────────────────
def main():
    W_MAX = W_MIN * DEFAULT_RATIO  # 0.5 rad/s
    N_SEEDS = 10

    results = {}

    # ── 3a. Multi-seed pole analysis (T=2 h) ──────────────────────────────────
    pole_strategies = ["reciprocal", "halton", "halton_blend", "motor2_comod"]
    print("=" * 60)
    print("Multi-seed pole analysis  (T=2 h, ratio=5, n_seeds=10)")
    print("=" * 60)

    for strat in pole_strategies:
        print(f"  [{strat}] running {N_SEEDS} seeds ...", end="", flush=True)
        res = run_multi_seed(
            strat,
            W_MAX,
            T_hours=2.0,
            n_seeds=N_SEEDS,
            compute_tasmg=False,
        )
        results[strat] = res
        print(
            f"  done  |  I(5°) = {res['mean_I5']:.4f} ± {res['std_I5']:.4f}"
        )

    # ── 3b. Multi-seed taSMG analysis (T=8 h) ────────────────────────────────
    tasmg_strategies = ["reciprocal", "motor2_comod"]
    print()
    print("=" * 60)
    print("Multi-seed taSMG analysis (T=8 h, ratio=5, n_seeds=10)")
    print("=" * 60)

    for strat in tasmg_strategies:
        key = f"{strat}_tasmg"
        print(f"  [{strat}] running {N_SEEDS} seeds (taSMG) ...", end="", flush=True)
        res = run_multi_seed(
            strat,
            W_MAX,
            T_hours=2.0,
            n_seeds=N_SEEDS,
            compute_tasmg=True,
            T_tasmg_hours=8.0,
        )
        results[key] = res
        tasmg_str = (
            f"{res['mean_tasmg']:.4f} ± {res['std_tasmg']:.4f} h"
            if res["mean_tasmg"] is not None
            else "N/A"
        )
        print(f"  done  |  taSMG = {tasmg_str}")

    # ── 3c. α_opt confidence interval ─────────────────────────────────────────
    print()
    print("=" * 60)
    print("α_opt confidence interval  (reciprocal vs halton, ratio=5)")
    print("=" * 60)
    print(f"  Running {N_SEEDS} seed pairs ...", end="", flush=True)
    alpha_ci = compute_alpha_opt_ci(n_seeds=N_SEEDS, w_max=W_MAX)
    results["alpha_opt_ci"] = alpha_ci
    if alpha_ci["mean"] is not None:
        print(
            f"  done  |  α_opt = {alpha_ci['mean']:.4f} ± {alpha_ci['std']:.4f}"
            f"  95% CI [{alpha_ci['ci_lower']:.4f}, {alpha_ci['ci_upper']:.4f}]"
        )
    else:
        print("  done  |  α_opt could not be computed (insufficient valid seeds)")

    # ── 3d. Save JSON ──────────────────────────────────────────────────────────
    out_path = "/Users/lee_ai_labtop/dev/Research/20260311_clinostat_paper/multi_seed_results.json"
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"\nResults saved to: {out_path}")

    # ── 3e. Summary table ──────────────────────────────────────────────────────
    print()
    print("=" * 60)
    print(
        f"{'Strategy':<22} {'I(5°) mean':>12} {'I(5°) std':>11}"
        f" {'taSMG mean [h]':>15} {'taSMG std':>10}"
    )
    print("-" * 72)
    for strat in pole_strategies:
        r = results[strat]
        # Pair with taSMG result if available
        tk = f"{strat}_tasmg"
        if tk in results and results[tk]["mean_tasmg"] is not None:
            ta_mean = f"{results[tk]['mean_tasmg']:.4f}"
            ta_std = f"{results[tk]['std_tasmg']:.4f}"
        else:
            ta_mean = "—"
            ta_std = "—"
        print(
            f"{strat:<22} {r['mean_I5']:>12.4f} {r['std_I5']:>11.4f}"
            f" {ta_mean:>15} {ta_std:>10}"
        )
    print()
    if alpha_ci["mean"] is not None:
        print(
            f"α_opt (reciprocal→halton):  {alpha_ci['mean']:.4f} ± {alpha_ci['std']:.4f}"
            f"  [95% CI: {alpha_ci['ci_lower']:.4f}, {alpha_ci['ci_upper']:.4f}]"
        )


if __name__ == "__main__":
    main()
