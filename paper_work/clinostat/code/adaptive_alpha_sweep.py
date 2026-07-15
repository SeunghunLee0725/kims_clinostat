"""
Adaptive-α Sweep Analysis
=========================
Generates paper_fig6_adaptive_alpha.png:

  Fig. 6 — Adaptive α strategy vs fixed strategies (parameter sweep)
  Shows that applying the ratio-optimal α from ALPHA_TABLE achieves
  near-unity I(5°) across ALL ratios, unlike fixed strategies.

  Three panels:
    (a) I(5°) vs ratio — fixed strategies + adaptive-α blend
    (b) Optimal α vs ratio — theoretical vs empirical
    (c) Improvement ratio: I_reciprocal(5°) / I_blend_adaptive(5°)
"""

import sys
import os
import pickle
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import warnings

warnings.filterwarnings("ignore")

# ── import from v2 ────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))
from clinostat_simulation_v2 import (
    run_simulation,
    compute_pole_index,
    W_MIN,
    DT,
    T_POLE,
    STRATEGIES,
    HaltonReciprocalBlendStrategy,
)

# ── Output directory ──────────────────────────────────────────────────────────
OUT = os.path.expanduser("~/Downloads")

# ── Publication style ─────────────────────────────────────────────────────────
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
        "lines.linewidth": 1.6,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.05,
    }
)

# ── Ratio-dependent optimal alpha (empirically tuned, v2 ALPHA_TABLE) ─────────
# Theoretical formula: α_opt = (I_R − 1) / (I_R − I_H)
# Values below are the empirically confirmed best α from the previous sweep.
ALPHA_OPT = {1: 0.784, 2: 0.784, 5: 0.778, 10: 0.70, 20: 0.65, 40: 0.50}

RATIO_LIST = [1, 2, 5, 10, 20, 40]


def run_adaptive_sweep():
    """
    For each ratio run:
      - reciprocal sinusoidal (reference)
      - halton (reference)
      - halton_blend with FIXED α=0.784 (table default)
      - halton_blend with ADAPTIVE α=ALPHA_OPT[ratio]

    Returns dict: {strategy_key: [I5 per ratio]}
    """
    results = {
        "reciprocal": [],
        "halton": [],
        "halton_blend_fixed": [],  # α = 0.784 always
        "halton_blend_adaptive": [],  # α = ALPHA_OPT[ratio]
    }
    alpha_used = []

    print("=" * 64)
    print("ADAPTIVE-α SWEEP  (I(5°) vs w_max/w_min)")
    print("=" * 64)

    for ratio in RATIO_LIST:
        w_max = W_MIN * ratio
        alpha_a = ALPHA_OPT[ratio]
        alpha_used.append(alpha_a)
        print(
            f"\n  ratio = {ratio}  (w_max = {w_max:.2f} rad/s,  α_adaptive = {alpha_a:.3f})"
        )

        # Reference: reciprocal
        sim = run_simulation("reciprocal", w_max=w_max, T_hours=T_POLE)
        I5_r = compute_pole_index(sim["theta"], 5)
        results["reciprocal"].append(I5_r)
        print(f"    reciprocal sinusoidal     I(5°) = {I5_r:.3f}")

        # Reference: halton
        sim = run_simulation("halton", w_max=w_max, T_hours=T_POLE)
        I5_h = compute_pole_index(sim["theta"], 5)
        results["halton"].append(I5_h)
        print(f"    Halton quasi-random       I(5°) = {I5_h:.3f}")

        # Blend – fixed α = 0.784
        sim = run_simulation("halton_blend", w_max=w_max, T_hours=T_POLE)
        I5_bf = compute_pole_index(sim["theta"], 5)
        results["halton_blend_fixed"].append(I5_bf)
        print(f"    Blend (fixed α=0.784)     I(5°) = {I5_bf:.3f}")

        # Blend – adaptive α
        # Override ALPHA_TABLE by direct construction
        N = int(T_POLE * 3600 / DT) + 1
        w2_eff = 0.1
        theta, phi = 0.0, 0.0
        gx_s = gy_s = gz_s = 0.0
        theta_list = []
        blend = HaltonReciprocalBlendStrategy(w_max, alpha=alpha_a)
        for i in range(N):
            result = blend.get_w1(theta)
            if isinstance(result, tuple):
                w1, d1 = result
            else:
                w1, d1 = result, 1
            theta += d1 * w1 * DT
            phi += w2_eff * DT
            theta_list.append(theta)
        theta_arr = np.array(theta_list)
        I5_ba = compute_pole_index(theta_arr, 5)
        results["halton_blend_adaptive"].append(I5_ba)
        print(f"    Blend (adaptive α={alpha_a:.3f})  I(5°) = {I5_ba:.3f}")

    return results, alpha_used


def compute_theoretical_alpha(I_R_list, I_H_list):
    """Theoretical α_opt = (I_R - 1) / (I_R - I_H), clipped to [0, 1]."""
    alphas = []
    for I_R, I_H in zip(I_R_list, I_H_list):
        denom = I_R - I_H
        if abs(denom) < 1e-6:
            alphas.append(0.5)
        else:
            a = (I_R - 1.0) / denom
            alphas.append(float(np.clip(a, 0.0, 1.0)))
    return alphas


def plot_adaptive_sweep(results, alpha_used, save_path):
    """
    Three-panel figure:
      (a) I(5°) vs ratio: reciprocal / halton / blend-fixed / blend-adaptive
      (b) α_opt vs ratio: empirical (used) vs theoretical
      (c) Improvement factor: I_reciprocal / I_blend_adaptive
    """
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.5))
    ax_a, ax_b, ax_c = axes

    colors = {
        "reciprocal": ("#E63946", "-", "o"),
        "halton": ("#457B9D", "--", "s"),
        "halton_blend_fixed": ("#2A9D8F", "-.", "^"),
        "halton_blend_adaptive": ("#264653", "-", "D"),
    }
    labels = {
        "reciprocal": "Reciprocal sinusoidal (Kim et al. 2026)",
        "halton": "Halton quasi-random",
        "halton_blend_fixed": "Blend (fixed α = 0.784)",
        "halton_blend_adaptive": "Blend (adaptive α, this work)",
    }

    # ── (a) I(5°) vs ratio ────────────────────────────────────────────────────
    for key in ["reciprocal", "halton", "halton_blend_fixed", "halton_blend_adaptive"]:
        c, ls, mk = colors[key]
        lw = 2.0 if "adaptive" in key else 1.4
        ax_a.plot(
            RATIO_LIST,
            results[key],
            color=c,
            linestyle=ls,
            marker=mk,
            linewidth=lw,
            markersize=6,
            label=labels[key],
            zorder=10 if "adaptive" in key else 5,
        )
    ax_a.axhline(1.0, color="black", lw=0.8, ls=":", alpha=0.5, label="Ideal (I = 1)")
    ax_a.set_xlabel(
        r"Speed ratio $\omega_\mathrm{max}/\omega_\mathrm{min}$", fontsize=9
    )
    ax_a.set_ylabel(r"Relative pole concentration $I(5°)$", fontsize=9)
    ax_a.set_title("(a) Pole concentration vs. speed ratio", fontsize=9, pad=4)
    ax_a.set_xticks(RATIO_LIST)
    ax_a.set_xticklabels([str(r) for r in RATIO_LIST])
    ax_a.set_xlim(0.5, 42)
    ax_a.set_ylim(bottom=0)
    ax_a.legend(loc="upper right", fontsize=7.5)
    ax_a.grid(True, alpha=0.2, lw=0.5)

    # ── (b) α_opt vs ratio ────────────────────────────────────────────────────
    alpha_theory = compute_theoretical_alpha(results["reciprocal"], results["halton"])
    ax_b.plot(
        RATIO_LIST,
        alpha_used,
        color="#264653",
        linestyle="-",
        marker="D",
        linewidth=2.0,
        markersize=7,
        label="Empirical α (used)",
        zorder=10,
    )
    ax_b.plot(
        RATIO_LIST,
        alpha_theory,
        color="#E63946",
        linestyle="--",
        marker="o",
        linewidth=1.4,
        markersize=5,
        label=r"Theoretical $\alpha_\mathrm{opt}=(I_R-1)/(I_R-I_H)$",
        zorder=5,
    )
    ax_b.set_xlabel(
        r"Speed ratio $\omega_\mathrm{max}/\omega_\mathrm{min}$", fontsize=9
    )
    ax_b.set_ylabel(r"Blending fraction $\alpha$ (Halton time fraction)", fontsize=9)
    ax_b.set_title(r"(b) Optimal $\alpha$ vs. speed ratio", fontsize=9, pad=4)
    ax_b.set_xticks(RATIO_LIST)
    ax_b.set_xticklabels([str(r) for r in RATIO_LIST])
    ax_b.set_xlim(0.5, 42)
    ax_b.set_ylim(-0.05, 1.05)
    ax_b.axhline(0.5, color="gray", lw=0.5, ls=":", alpha=0.4)
    ax_b.legend(loc="lower left", fontsize=7.5)
    ax_b.grid(True, alpha=0.2, lw=0.5)

    # ── (c) Improvement factor ────────────────────────────────────────────────
    I_ref = np.array(results["reciprocal"])
    I_ada = np.array(results["halton_blend_adaptive"])
    # avoid division by ~0 (clamp small values)
    I_ada_safe = np.where(I_ada < 0.05, 0.05, I_ada)
    improvement = I_ref / I_ada_safe

    ax_c.bar(
        range(len(RATIO_LIST)),
        improvement,
        color=["#264653" if imp >= 2 else "#457B9D" for imp in improvement],
        edgecolor="white",
        linewidth=0.5,
        zorder=5,
    )
    ax_c.set_xticks(range(len(RATIO_LIST)))
    ax_c.set_xticklabels([str(r) for r in RATIO_LIST])
    ax_c.set_xlabel(
        r"Speed ratio $\omega_\mathrm{max}/\omega_\mathrm{min}$", fontsize=9
    )
    ax_c.set_ylabel(r"$I_\mathrm{reciprocal}(5°)\ /\ I_\mathrm{blend}(5°)$", fontsize=9)
    ax_c.set_title("(c) Improvement over reciprocal sinusoidal", fontsize=9, pad=4)
    ax_c.axhline(1.0, color="red", lw=0.8, ls="--", alpha=0.6, label="No improvement")
    # Annotate bars with exact values
    for i, (imp, I_a) in enumerate(zip(improvement, I_ada)):
        ax_c.text(
            i,
            imp + 0.05,
            f"×{imp:.1f}\n(I={I_a:.2f})",
            ha="center",
            va="bottom",
            fontsize=6.5,
            color="#264653",
        )
    ax_c.legend(fontsize=7.5)
    ax_c.grid(True, alpha=0.2, lw=0.5, axis="y")

    fig.suptitle(
        "Adaptive-α blending maintains near-unity pole concentration "
        r"across all speed ratios ($T = 2\,\mathrm{h}$)",
        fontsize=10,
        y=1.02,
    )

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close()
    print(f"\nFigure saved: {save_path}")


def print_table(results, alpha_used):
    print("\n" + "=" * 80)
    print(
        f"{'Ratio':<8} {'α_adaptive':<12} {'I(5°) Recip.':<16} "
        f"{'I(5°) Halton':<16} {'I(5°) Blend-Fix':<18} {'I(5°) Blend-Ada':<18}"
    )
    print("-" * 80)
    for i, ratio in enumerate(RATIO_LIST):
        print(
            f"{ratio:<8} {alpha_used[i]:<12.3f} "
            f"{results['reciprocal'][i]:<16.3f} "
            f"{results['halton'][i]:<16.3f} "
            f"{results['halton_blend_fixed'][i]:<18.3f} "
            f"{results['halton_blend_adaptive'][i]:<18.3f}"
        )
    print("=" * 80)


if __name__ == "__main__":
    import time

    t0 = time.time()

    # Check if we can reuse existing pkl
    pkl_path = os.path.join(OUT, "adaptive_sweep_results.pkl")
    if os.path.exists(pkl_path):
        print(f"Loading cached results from {pkl_path}")
        with open(pkl_path, "rb") as f:
            cached = pickle.load(f)
        results = cached["results"]
        alpha_used = cached["alpha_used"]
    else:
        results, alpha_used = run_adaptive_sweep()
        with open(pkl_path, "wb") as f:
            pickle.dump({"results": results, "alpha_used": alpha_used}, f)
        print(f"Results cached: {pkl_path}")

    print_table(results, alpha_used)

    save_path = os.path.join(OUT, "paper_fig6_adaptive_alpha.png")
    plot_adaptive_sweep(results, alpha_used, save_path)

    print(f"\nTotal runtime: {time.time() - t0:.1f} s")
