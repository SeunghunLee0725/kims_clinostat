"""
alpha_regression.py
====================
Fits α(ratio) regression models to empirical optimal blend fractions.

For each w_max/w_min ratio in [1, 2, 3, 4, 5, 7, 10, 15, 20, 30, 40]:
  1. Run reciprocal and Halton reference simulations.
  2. Coarse sweep α ∈ [0.0, 1.0] step 0.05 → find candidate with min |I(5°) - 1|.
  3. Fine sweep α in (coarse_best ± 0.05) step 0.01 → α_opt (empirical).
  4. Compute theoretical α_th = (I_R - 1) / (I_R - I_H).

Fits two models:
  Model 1: α(r) = a * exp(-b * r) + c
  Model 2: α(r) = a / (1 + (r/b)^c)

Outputs:
  alpha_regression_results.json
  fig_alpha_regression.png
"""

import sys
import os
import json
import warnings

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit
from scipy.stats import pearsonr

warnings.filterwarnings("ignore")

np.random.seed(42)

# ── project root on path ──────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clinostat_simulation_v2 import (
    run_simulation,
    compute_pole_index,
    HaltonReciprocalBlendStrategy,
    W_MIN,
    W2_BASE,
    DT,
)

# ── Publication-style rcParams ────────────────────────────────────────────────
matplotlib.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "legend.framealpha": 0.85,
        "axes.linewidth": 0.8,
        "lines.linewidth": 1.5,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,
    }
)

# ── Constants ─────────────────────────────────────────────────────────────────
RATIO_LIST = [1, 2, 3, 4, 5, 7, 10, 15, 20, 30, 40]
T_HOURS = 2.0


# ── Helper: run blend with a specific alpha ───────────────────────────────────
def run_blend_alpha(w_max, alpha, T_hours=T_HOURS):
    """Simulate HaltonReciprocalBlend with explicit alpha; returns theta array."""
    n_steps = int(T_hours * 3600 / DT)
    blend = HaltonReciprocalBlendStrategy(w_max, alpha=alpha, T_switch=30.0)
    theta, phi = 0.0, 0.0
    thetas = np.empty(n_steps)
    for i in range(n_steps):
        w1, direction = blend.get_w1(theta)
        theta += direction * w1 * DT
        phi += W2_BASE * DT
        thetas[i] = theta
    return thetas


# ── R² helper ─────────────────────────────────────────────────────────────────
def r_squared(y_true, y_pred):
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0


# ── Regression models ─────────────────────────────────────────────────────────
def model_exp(r, a, b, c):
    """α(r) = a * exp(-b * r) + c"""
    return a * np.exp(-b * r) + c


def model_hill(r, a, b, c):
    """α(r) = a / (1 + (r / b)^c)"""
    return a / (1.0 + (r / b) ** c)


# ─────────────────────────────────────────────────────────────────────────────
# Main sweep
# ─────────────────────────────────────────────────────────────────────────────
def main():
    table = []  # list of per-ratio dicts

    print("=" * 70)
    print("ALPHA REGRESSION SWEEP")
    print("=" * 70)

    for ratio in RATIO_LIST:
        w_max = ratio * W_MIN
        print(f"\n[ratio={ratio:>2d}]  w_max = {w_max:.3f} rad/s")

        # ── Reference simulations ─────────────────────────────────────────────
        sim_r = run_simulation("reciprocal", w_max=w_max, T_hours=T_HOURS)
        I_R = compute_pole_index(sim_r["theta"], 5.0)
        print(f"  reciprocal  I(5°) = {I_R:.4f}")

        sim_h = run_simulation("halton", w_max=w_max, T_hours=T_HOURS)
        I_H = compute_pole_index(sim_h["theta"], 5.0)
        print(f"  halton      I(5°) = {I_H:.4f}")

        # ── Theoretical α ─────────────────────────────────────────────────────
        denom = I_R - I_H
        if abs(denom) < 1e-6:
            alpha_th = 0.5
        else:
            alpha_th = float(np.clip((I_R - 1.0) / denom, 0.0, 1.0))
        print(f"  α_theoretical       = {alpha_th:.4f}")

        # ── Coarse sweep α ∈ [0.0, 1.0] step 0.05 ───────────────────────────
        coarse_alphas = np.arange(0.0, 1.0 + 1e-9, 0.05)
        coarse_I5 = []
        for a in coarse_alphas:
            th = run_blend_alpha(w_max, a)
            coarse_I5.append(compute_pole_index(th, 5.0))

        coarse_I5 = np.array(coarse_I5)
        coarse_best_idx = int(np.argmin(np.abs(coarse_I5 - 1.0)))
        coarse_best = float(coarse_alphas[coarse_best_idx])
        print(f"  coarse best α = {coarse_best:.2f}  (I(5°)={coarse_I5[coarse_best_idx]:.4f})")

        # ── Fine sweep ± 0.05 step 0.01 ──────────────────────────────────────
        fine_lo = max(0.0, coarse_best - 0.05)
        fine_hi = min(1.0, coarse_best + 0.05)
        fine_alphas = np.arange(fine_lo, fine_hi + 1e-9, 0.01)
        fine_I5 = []
        for a in fine_alphas:
            th = run_blend_alpha(w_max, a)
            fine_I5.append(compute_pole_index(th, 5.0))

        fine_I5 = np.array(fine_I5)
        fine_best_idx = int(np.argmin(np.abs(fine_I5 - 1.0)))
        alpha_opt = float(fine_alphas[fine_best_idx])
        I5_blend = float(fine_I5[fine_best_idx])
        print(f"  α_empirical   = {alpha_opt:.4f}  (I(5°)={I5_blend:.4f})")

        table.append(
            {
                "ratio": ratio,
                "alpha_empirical": round(alpha_opt, 4),
                "alpha_theoretical": round(alpha_th, 4),
                "I5_blend": round(I5_blend, 4),
                "I5_reciprocal": round(float(I_R), 4),
                "I5_halton": round(float(I_H), 4),
            }
        )

    # ── Fit regression models ─────────────────────────────────────────────────
    ratios_arr = np.array([row["ratio"] for row in table], dtype=float)
    alpha_emp = np.array([row["alpha_empirical"] for row in table], dtype=float)

    print("\n" + "=" * 70)
    print("FITTING REGRESSION MODELS")
    print("=" * 70)

    # Model 1 — exponential decay + offset
    try:
        p0_exp = [0.5, 0.1, 0.5]
        popt_exp, _ = curve_fit(
            model_exp,
            ratios_arr,
            alpha_emp,
            p0=p0_exp,
            maxfev=10000,
            bounds=([-2, 0, -1], [2, 10, 2]),
        )
        pred_exp = model_exp(ratios_arr, *popt_exp)
        r2_exp = r_squared(alpha_emp, pred_exp)
        a_e, b_e, c_e = popt_exp
        eq_exp = f"α(r) = {a_e:.4f}·exp(-{b_e:.4f}·r) + {c_e:.4f}"
        print(f"\nModel 1 (exp):  {eq_exp}")
        print(f"  R² = {r2_exp:.4f}")
    except Exception as exc:
        print(f"  Model 1 fit failed: {exc}")
        popt_exp = [float("nan")] * 3
        r2_exp = -np.inf
        eq_exp = "fit failed"
        pred_exp = np.full_like(alpha_emp, float("nan"))

    # Model 2 — Hill / generalised logistic decay
    try:
        p0_hill = [0.8, 5.0, 1.0]
        popt_hill, _ = curve_fit(
            model_hill,
            ratios_arr,
            alpha_emp,
            p0=p0_hill,
            maxfev=10000,
            bounds=([0, 0.01, 0.01], [2, 200, 10]),
        )
        pred_hill = model_hill(ratios_arr, *popt_hill)
        r2_hill = r_squared(alpha_emp, pred_hill)
        a_h, b_h, c_h = popt_hill
        eq_hill = f"α(r) = {a_h:.4f} / (1 + (r/{b_h:.4f})^{c_h:.4f})"
        print(f"\nModel 2 (Hill): {eq_hill}")
        print(f"  R² = {r2_hill:.4f}")
    except Exception as exc:
        print(f"  Model 2 fit failed: {exc}")
        popt_hill = [float("nan")] * 3
        r2_hill = -np.inf
        eq_hill = "fit failed"
        pred_hill = np.full_like(alpha_emp, float("nan"))

    # ── Select better model ───────────────────────────────────────────────────
    if r2_exp >= r2_hill:
        fit_model = "exponential"
        best_coeffs = list(popt_exp)
        best_r2 = r2_exp
        best_eq = eq_exp
        best_pred = pred_exp

        def best_model(r):
            return model_exp(r, *popt_exp)

    else:
        fit_model = "hill"
        best_coeffs = list(popt_hill)
        best_r2 = r2_hill
        best_eq = eq_hill
        best_pred = pred_hill

        def best_model(r):
            return model_hill(r, *popt_hill)

    print(f"\nSelected model: {fit_model}  (R² = {best_r2:.4f})")
    print(f"  Equation: {best_eq}")

    # ── Save JSON ─────────────────────────────────────────────────────────────
    out_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(out_dir, "alpha_regression_results.json")
    results_json = {
        "table": table,
        "fit_model": fit_model,
        "coefficients": {k: float(v) for k, v in zip(["a", "b", "c"], best_coeffs)},
        "R2": float(best_r2),
        "equation_str": best_eq,
    }
    with open(json_path, "w") as fh:
        json.dump(results_json, fh, indent=2)
    print(f"\nJSON saved: {json_path}")

    # ── Plot ──────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(7, 4.5))

    alpha_th = np.array([row["alpha_theoretical"] for row in table])

    # Theoretical α — open circles
    ax.plot(
        ratios_arr,
        alpha_th,
        marker="o",
        linestyle="none",
        markersize=7,
        markerfacecolor="none",
        markeredgecolor="#E63946",
        markeredgewidth=1.4,
        label=r"Theoretical $\alpha_\mathrm{th} = (I_R - 1)/(I_R - I_H)$",
        zorder=8,
    )

    # Empirical α — filled diamonds
    ax.plot(
        ratios_arr,
        alpha_emp,
        marker="D",
        linestyle="none",
        markersize=7,
        markerfacecolor="#264653",
        markeredgecolor="#264653",
        markeredgewidth=0.8,
        label=r"Empirical $\alpha_\mathrm{opt}$ (fine sweep)",
        zorder=9,
    )

    # Fitted curve — solid line over smooth range
    r_smooth = np.logspace(np.log10(ratios_arr.min()), np.log10(ratios_arr.max()), 300)
    alpha_smooth = best_model(r_smooth)
    ax.plot(
        r_smooth,
        alpha_smooth,
        linestyle="-",
        linewidth=2.0,
        color="#2A9D8F",
        label=f"Fitted ({fit_model}, $R^2 = {best_r2:.3f}$)\n{best_eq}",
        zorder=7,
    )

    ax.set_xscale("log")
    ax.set_xlabel(r"Speed ratio $r = \omega_\mathrm{max}/\omega_\mathrm{min}$", fontsize=9)
    ax.set_ylabel(r"Optimal blending fraction $\alpha$", fontsize=9)
    ax.set_title(
        r"Optimal $\alpha$ vs. speed ratio — empirical, theoretical, and fitted",
        fontsize=10,
        pad=6,
    )
    ax.set_ylim(-0.05, 1.10)
    ax.set_xlim(0.8, 50)
    ax.axhline(1.0, color="gray", lw=0.7, ls=":", alpha=0.5)
    ax.axhline(0.0, color="gray", lw=0.7, ls=":", alpha=0.5)
    ax.set_xticks(RATIO_LIST)
    ax.set_xticklabels([str(r) for r in RATIO_LIST])
    ax.tick_params(axis="x", which="minor", bottom=False)
    ax.legend(loc="upper right", fontsize=7.5)
    ax.grid(True, alpha=0.2, lw=0.5, which="major")

    fig.tight_layout()
    png_path = os.path.join(out_dir, "fig_alpha_regression.png")
    fig.savefig(png_path, dpi=300)
    plt.close(fig)
    print(f"Figure saved: {png_path}")

    # ── Summary table ─────────────────────────────────────────────────────────
    print("\n" + "=" * 80)
    print(
        f"{'ratio':<7} {'α_emp':<10} {'α_th':<10} "
        f"{'I5_blend':<12} {'I5_recip':<12} {'I5_halton':<12}"
    )
    print("-" * 80)
    for row in table:
        print(
            f"{row['ratio']:<7} {row['alpha_empirical']:<10.4f} "
            f"{row['alpha_theoretical']:<10.4f} "
            f"{row['I5_blend']:<12.4f} {row['I5_reciprocal']:<12.4f} "
            f"{row['I5_halton']:<12.4f}"
        )
    print("=" * 80)
    print("\nDone.")


if __name__ == "__main__":
    import time

    t0 = time.time()
    main()
    print(f"Total runtime: {time.time() - t0:.1f} s")
