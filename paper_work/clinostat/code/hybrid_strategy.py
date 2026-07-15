"""
hybrid_strategy.py
==================
Hybrid clinostat simulation: HaltonReciprocalBlend (Phase 1) →
motor2 co-modulation (Phase 2).

Depends on clinostat_simulation_v2.py (must be in the same directory or on
PYTHONPATH).
"""

import json
import sys
import time

import numpy as np

# ── Import from the reference simulation module ───────────────────────────────
from clinostat_simulation_v2 import (
    DT,
    TASMG_THRESHOLD,
    W2_BASE,
    HaltonReciprocalBlendStrategy,
    compute_density_bands,
    compute_pole_index,
    gravity_vector,
    run_simulation,
    strategy_motor2_comod,
)

# ─────────────────────────────────────────────────────────────────────────────
# Core hybrid simulation
# ─────────────────────────────────────────────────────────────────────────────

def run_hybrid_simulation(
    w_max,
    T_total_hours,
    T_blend_hours,
    alpha=None,
    T_switch=30.0,
):
    """
    Two-phase hybrid simulation.

    Phase 1  [0 → T_blend_hours]:
        HaltonReciprocalBlendStrategy for motor 1;
        motor 2 with ±2 % jitter.

    Phase 2  [T_blend_hours → T_total_hours]:
        motor2 co-modulation (strategy_motor2_comod).

    Parameters
    ----------
    w_max          : float  – motor 1 maximum angular velocity [rad/s]
    T_total_hours  : float  – total simulation duration [h]
    T_blend_hours  : float  – length of Phase 1 [h]
    alpha          : float | None – blend fraction (auto from lookup if None)
    T_switch       : float  – mode-switch period for blend strategy [s]

    Returns
    -------
    dict with keys:
        I5             : pole index I(5°)
        density_bands  : {(t1,t2): D, ...}
        tasmg_time     : first time |g_avg| < 1e-3  [h], or None if never
        tasmg_history  : list of (time_h, tasmg_val) sampled every 60 s
    """
    N_total = int(T_total_hours * 3600 / DT) + 1
    N_blend  = int(T_blend_hours  * 3600 / DT)

    # Phase 1 – blend strategy
    blend = HaltonReciprocalBlendStrategy(w_max, alpha=alpha, T_switch=T_switch)

    theta = 0.0
    phi   = 0.0
    gx_s  = gy_s = gz_s = 0.0

    theta_arr    = np.empty(N_total, dtype=np.float64)
    tasmg_time   = None        # first convergence time [h]
    tasmg_history = []         # sampled every 60 s

    sample_every = int(60.0 / DT)   # 60 s in steps
    report_every = int(3600.0 / DT) # 1 h in steps (for progress printing)

    t0_wall = time.time()

    for i in range(N_total):
        # ── select strategy for this step ────────────────────────────────────
        if i < N_blend:
            # Phase 1: blend
            w1, direction = blend.get_w1(theta)
            theta += direction * w1 * DT
            w2 = W2_BASE * (1.0 + np.random.uniform(-0.02, 0.02))
            phi += w2 * DT
        else:
            # Phase 2: motor2 co-mod
            w1, w2 = strategy_motor2_comod(theta, w_max)
            theta += w1 * DT
            phi   += w2 * DT

        # ── gravity accumulation ──────────────────────────────────────────────
        gx, gy, gz = gravity_vector(theta, phi)
        gx_s += gx
        gy_s += gy
        gz_s += gz
        cnt = i + 1
        g_avg_mag = np.sqrt(
            (gx_s / cnt) ** 2 + (gy_s / cnt) ** 2 + (gz_s / cnt) ** 2
        )

        # ── taSMG convergence (first time below threshold) ────────────────────
        if tasmg_time is None and g_avg_mag < TASMG_THRESHOLD:
            tasmg_time = cnt * DT / 3600.0   # convert to hours

        # ── store theta ───────────────────────────────────────────────────────
        theta_arr[i] = theta

        # ── sampled taSMG history (every 60 s) ───────────────────────────────
        if i % sample_every == 0:
            tasmg_history.append((cnt * DT / 3600.0, float(g_avg_mag)))

        # ── progress report (every 1 h of simulation time) ───────────────────
        if i > 0 and i % report_every == 0:
            sim_h   = cnt * DT / 3600.0
            wall_s  = time.time() - t0_wall
            phase   = "Phase 1 (blend)" if i < N_blend else "Phase 2 (comod)"
            converged = f"{tasmg_time:.3f} h" if tasmg_time else "not yet"
            print(
                f"  [{phase}]  sim={sim_h:.1f} h / {T_total_hours:.0f} h  "
                f"wall={wall_s:.1f} s  taSMG={g_avg_mag:.2e}  "
                f"converged={converged}"
            )
            sys.stdout.flush()

    # ── metrics ──────────────────────────────────────────────────────────────
    I5            = compute_pole_index(theta_arr, 5.0)
    density_bands = compute_density_bands(theta_arr)

    # serialise band keys to strings for JSON
    density_bands_str = {f"{k[0]}-{k[1]}": float(v) for k, v in density_bands.items()}

    return {
        "I5":            float(I5),
        "density_bands": density_bands_str,
        "tasmg_time":    float(tasmg_time) if tasmg_time is not None else None,
        "tasmg_history": tasmg_history,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Main block
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    np.random.seed(42)

    W_MAX = 0.5          # ratio = W_MAX / W_MIN = 0.5 / 0.1 = 5

    results = {}

    # ── Hybrid runs ──────────────────────────────────────────────────────────
    hybrid_configs = [
        {"T_blend_hours": 2,  "T_total_hours": 8},
        {"T_blend_hours": 4,  "T_total_hours": 8},
        {"T_blend_hours": 2,  "T_total_hours": 24},
        {"T_blend_hours": 4,  "T_total_hours": 24},
    ]

    for cfg in hybrid_configs:
        label = f"hybrid_blend{cfg['T_blend_hours']}h_total{cfg['T_total_hours']}h"
        print(f"\n{'='*60}")
        print(f"Running: {label}")
        print(f"  Phase 1 (blend): 0 → {cfg['T_blend_hours']} h")
        print(f"  Phase 2 (comod): {cfg['T_blend_hours']} → {cfg['T_total_hours']} h")
        t_start = time.time()

        res = run_hybrid_simulation(
            w_max=W_MAX,
            T_total_hours=cfg["T_total_hours"],
            T_blend_hours=cfg["T_blend_hours"],
        )

        elapsed = time.time() - t_start
        results[label] = {
            "config":         cfg,
            "I5":             res["I5"],
            "density_bands":  res["density_bands"],
            "tasmg_time_h":   res["tasmg_time"],
            "tasmg_history":  res["tasmg_history"],
            "wall_time_s":    round(elapsed, 2),
        }

        conv_str = f"{res['tasmg_time']:.4f} h" if res["tasmg_time"] else "did not converge"
        print(f"  Done in {elapsed:.1f} s")
        print(f"  I(5°) = {res['I5']:.4f}  |  taSMG convergence: {conv_str}")

    # ── Pure motor2 co-mod (8 h) ─────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("Running: pure_motor2_comod_8h")
    t_start = time.time()
    np.random.seed(42)   # re-seed for reproducibility of this sub-run

    comod_res = run_simulation(
        "motor2_comod", W_MAX, T_hours=8.0, n_trials=1, compute_tasmg=True
    )
    elapsed_comod = time.time() - t_start

    # compute metrics on returned theta array
    theta_comod = comod_res["theta"]
    I5_comod    = compute_pole_index(theta_comod, 5.0)
    db_comod    = compute_density_bands(theta_comod)
    db_comod_str = {f"{k[0]}-{k[1]}": float(v) for k, v in db_comod.items()}

    # build sampled taSMG history from the full array
    sample_every_comod = int(60.0 / DT)
    tasmg_full  = np.array(comod_res["tasmg_arr"])
    tasmg_hist_comod = [
        (float(j * DT / 3600.0), float(tasmg_full[j]))
        for j in range(0, len(tasmg_full), sample_every_comod)
        if j < len(tasmg_full)
    ]

    results["pure_motor2_comod_8h"] = {
        "config":        {"T_total_hours": 8, "strategy": "motor2_comod"},
        "I5":            float(I5_comod),
        "density_bands": db_comod_str,
        "tasmg_time_h":  comod_res["tasmg_time"],
        "tasmg_history": tasmg_hist_comod,
        "wall_time_s":   round(elapsed_comod, 2),
    }
    conv_comod = (
        f"{comod_res['tasmg_time']:.4f} h"
        if comod_res["tasmg_time"] is not None
        else "did not converge"
    )
    print(f"  Done in {elapsed_comod:.1f} s")
    print(f"  I(5°) = {I5_comod:.4f}  |  taSMG convergence: {conv_comod}")

    # ── Pure blend (24 h) – expected non-convergence ─────────────────────────
    print(f"\n{'='*60}")
    print("Running: pure_blend_24h  (non-convergence expected)")
    t_start = time.time()
    np.random.seed(42)

    blend_res = run_simulation(
        "halton_blend", W_MAX, T_hours=24.0, n_trials=1, compute_tasmg=True
    )
    elapsed_blend = time.time() - t_start

    theta_blend = blend_res["theta"]
    I5_blend    = compute_pole_index(theta_blend, 5.0)
    db_blend    = compute_density_bands(theta_blend)
    db_blend_str = {f"{k[0]}-{k[1]}": float(v) for k, v in db_blend.items()}

    sample_every_blend = int(60.0 / DT)
    tasmg_full_blend   = np.array(blend_res["tasmg_arr"])
    tasmg_hist_blend   = [
        (float(j * DT / 3600.0), float(tasmg_full_blend[j]))
        for j in range(0, len(tasmg_full_blend), sample_every_blend)
        if j < len(tasmg_full_blend)
    ]

    results["pure_blend_24h"] = {
        "config":        {"T_total_hours": 24, "strategy": "halton_blend"},
        "I5":            float(I5_blend),
        "density_bands": db_blend_str,
        "tasmg_time_h":  blend_res["tasmg_time"],
        "tasmg_history": tasmg_hist_blend,
        "wall_time_s":   round(elapsed_blend, 2),
    }
    conv_blend = (
        f"{blend_res['tasmg_time']:.4f} h"
        if blend_res["tasmg_time"] is not None
        else "did not converge"
    )
    print(f"  Done in {elapsed_blend:.1f} s")
    print(f"  I(5°) = {I5_blend:.4f}  |  taSMG convergence: {conv_blend}")

    # ── Save JSON ─────────────────────────────────────────────────────────────
    out_path = "/Users/lee_ai_labtop/dev/Research/20260311_clinostat_paper/hybrid_tasmg_results.json"
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2)
    print(f"\nResults saved to {out_path}")

    # ── Summary table ─────────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"{'Run':<38} {'I(5°)':>8} {'taSMG conv.':>14} {'wall(s)':>8}")
    print("-" * 72)
    for key, val in results.items():
        tasmg_h = val["tasmg_time_h"]
        conv_str = f"{tasmg_h:.4f} h" if tasmg_h is not None else "no conv."
        print(
            f"{key:<38} {val['I5']:>8.4f} {conv_str:>14} {val['wall_time_s']:>8.1f}"
        )
    print("=" * 72)
