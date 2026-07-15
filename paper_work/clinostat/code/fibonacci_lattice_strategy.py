"""
fibonacci_lattice_strategy.py
==============================
Fibonacci Lattice Target-Dwell Strategy for Two-Axis Clinostats.

Hypothesis: Pre-computing N uniformly distributed points on the unit sphere
via the Fibonacci lattice, then visiting each point for equal dwell time,
achieves both I(5°) ≈ 1 AND D_std ≈ 0 simultaneously — without the
equatorial excess that plagues the adaptive blend.

Two visit-order variants are tested:
  1. Sequential (nearest-neighbor): minimises transit time
  2. Antipodal-alternating: visits opposing hemisphere points in sequence
     to enable rapid taSMG convergence

Comparison targets (from paper, ratio=5, T=2h):
  Reciprocal sinusoidal:  I(5°)=4.497, D_std=0.400, D[0-10]=0.979, D[80-90]=2.253
  Halton:                 I(5°)=0.034, D_std=0.489, D[0-10]=1.532, D[80-90]=0.062
  Adaptive blend:         I(5°)=0.994, D_std=0.385, D[0-10]=1.532, D[80-90]=0.550
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import json
import time as time_mod

from clinostat_simulation_v2 import (
    DT, W_MIN, W2_BASE, W2_JITTER,
    gravity_vector, compute_pole_index, compute_density_bands,
    run_simulation, TASMG_THRESHOLD,
)
from global_uniformity import compute_D_std, compute_spherical_entropy, compute_chi2_uniformity as compute_chi2

# Publication style
matplotlib.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 7.5,
    "legend.framealpha": 0.85,
    "axes.linewidth": 0.8,
    "lines.linewidth": 1.5,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.05,
})

PHI_GOLDEN = (1 + np.sqrt(5)) / 2


# ─────────────────────────────────────────────────────────────────────────────
# 1. Fibonacci lattice point generation
# ─────────────────────────────────────────────────────────────────────────────
def fibonacci_lattice(N):
    """
    Generate N near-uniformly distributed points on the unit sphere
    using the Fibonacci spiral / golden-angle method.

    Returns:
        lat : array of latitudes in radians [-pi/2, pi/2]
        lon : array of longitudes in radians [0, 2*pi)
    """
    indices = np.arange(N)
    # Latitude: inverse CDF of uniform solid angle
    lat = np.arcsin(1 - 2 * indices / (N - 1))
    # Longitude: golden angle increment
    lon = (2 * np.pi * indices / PHI_GOLDEN) % (2 * np.pi)
    return lat, lon


def nearest_neighbor_order(lat, lon):
    """
    Greedy nearest-neighbor ordering on the sphere to minimise transit time.
    Returns index permutation.
    """
    N = len(lat)
    # Convert to Cartesian for fast distance computation
    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.sin(lat)
    coords = np.column_stack([x, y, z])

    visited = np.zeros(N, dtype=bool)
    order = [0]
    visited[0] = True

    for _ in range(N - 1):
        curr = order[-1]
        dists = np.sum((coords - coords[curr]) ** 2, axis=1)
        dists[visited] = np.inf
        nxt = np.argmin(dists)
        order.append(nxt)
        visited[nxt] = True

    return np.array(order)


def antipodal_order(lat, lon):
    """
    Order points so that consecutive visits alternate hemispheres,
    maximising cancellation of the time-averaged gravity vector.

    Strategy: pair each point with its nearest antipodal point,
    then visit pairs sequentially.
    """
    N = len(lat)
    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.sin(lat)
    coords = np.column_stack([x, y, z])

    used = np.zeros(N, dtype=bool)
    order = []

    # Start from point 0
    current = 0
    used[current] = True
    order.append(current)

    while len(order) < N:
        curr_pos = coords[order[-1]]

        # Find nearest antipodal point (closest to -curr_pos)
        anti_dists = np.sum((coords + curr_pos) ** 2, axis=1)  # distance to antipode
        anti_dists[used] = np.inf
        if np.all(np.isinf(anti_dists)):
            break
        anti_idx = np.argmin(anti_dists)
        used[anti_idx] = True
        order.append(anti_idx)

        if len(order) >= N:
            break

        # From antipodal point, find nearest unused neighbor
        curr_pos2 = coords[anti_idx]
        dists = np.sum((coords - curr_pos2) ** 2, axis=1)
        dists[used] = np.inf
        if np.all(np.isinf(dists)):
            break
        nxt = np.argmin(dists)
        used[nxt] = True
        order.append(nxt)

    return np.array(order)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Fibonacci lattice simulation engine
# ─────────────────────────────────────────────────────────────────────────────
def run_fibonacci_simulation(
    w_max,
    N_points=500,
    T_hours=2.0,
    order_mode="nearest",     # "nearest" or "antipodal"
    T_dwell=5.0,              # dwell time at each target [s]
    n_trials=1,
    compute_tasmg=False,
):
    """
    Simulate the Fibonacci lattice target-dwell strategy.

    Motor 1 and Motor 2 are driven to visit each Fibonacci lattice point
    on the unit sphere for equal dwell time.

    The gravity vector g(θ,φ) = [cosθ sinφ, -sinθ, -cosθ cosφ]
    maps motor angles (θ,φ) to sphere coordinates.

    For a target (lat_t, lon_t) on the sphere:
      - sinθ = -gy → θ = arcsin(-gy) but actually lat = arcsin(sin(θ_norm))
      - We need θ_motor such that the gravity vector points to (lat_t, lon_t)

    From the gravity vector formula:
      gy = -sin(θ) → θ_target = arcsin(-gy_target)  ... but gy_target = sin(lat_t) when lon matters too

    Actually let's think about this more carefully.
    The gravity vector is: g = (cosθ sinφ, -sinθ, -cosθ cosφ)
    The latitude on the unit sphere = arcsin(gy_component... wait, the latitude
    of the gravity vector g:
      lat_g = arcsin(-sinθ) ... no, that's just -θ when projected.

    Actually from the paper's metrics, the "latitude" used for computing I(5°) is:
      lat = arcsin(sin(θ % 2π))

    And the azimuthal position comes from φ (Motor 2).

    So to target a specific (lat, lon) on the gravity sphere:
      θ_target = value such that arcsin(sin(θ % 2π)) = lat_target
      φ_target = lon_target (approximately)

    For the simplest mapping: θ_target ≈ lat_target (when |θ| < π/2)
    and φ_target = lon_target.
    """
    N_sim = int(T_hours * 3600 / DT) + 1

    # Generate Fibonacci lattice
    lat_fib, lon_fib = fibonacci_lattice(N_points)

    # Order points
    if order_mode == "nearest":
        idx_order = nearest_neighbor_order(lat_fib, lon_fib)
    elif order_mode == "antipodal":
        idx_order = antipodal_order(lat_fib, lon_fib)
    else:
        idx_order = np.arange(N_points)

    lat_ordered = lat_fib[idx_order]
    lon_ordered = lon_fib[idx_order]

    # Convert sphere targets to motor angle targets
    # From gravity_vector(θ, φ):
    #   g = (cosθ sinφ, -sinθ, -cosθ cosφ)
    # To reach gravity direction (lat, lon) on sphere:
    #   We need: latitude of g = lat_target
    #   The latitude in the metric is computed from θ via arcsin(sin(θ_norm))
    #   Simplest: θ_target = lat_target, φ_target = lon_target
    theta_targets = lat_ordered.copy()
    phi_targets = lon_ordered.copy()

    all_thetas, all_phis = [], []
    tasmg_arr_all, tasmg_times = [], []

    dwell_steps = int(T_dwell / DT)

    for _trial in range(n_trials):
        w2_eff = W2_BASE * (1.0 + np.random.uniform(-W2_JITTER, W2_JITTER))
        theta, phi = 0.0, 0.0
        gx_s = gy_s = gz_s = 0.0
        theta_list, phi_list, tasmg_list = [], [], []

        target_idx = 0
        dwell_counter = 0
        in_transit = True  # start by transiting to first target
        cycle_count = 0

        for i in range(N_sim):
            # Current target
            t_idx = target_idx % N_points
            theta_t = theta_targets[t_idx]
            phi_t = phi_targets[t_idx]

            # Adjust phi_t to be closest to current phi (handle wrapping)
            phi_diff_raw = phi_t - phi
            # Normalize to find equivalent target
            phi_t_adj = phi + ((phi_diff_raw + np.pi) % (2 * np.pi) - np.pi)

            if in_transit:
                # Move toward target at maximum speed
                theta_diff = theta_t - theta
                phi_diff = phi_t_adj - phi

                # Motor 1: move toward theta_target
                if abs(theta_diff) > 0.005:  # ~0.3 deg threshold
                    w1 = min(abs(theta_diff) / (2 * DT), w_max)
                    w1 = max(w1, W_MIN)
                    theta += np.sign(theta_diff) * w1 * DT
                else:
                    theta = theta_t  # snap to target

                # Motor 2: move toward phi_target
                if abs(phi_diff) > 0.005:
                    w2_move = min(abs(phi_diff) / (2 * DT), w_max)
                    w2_move = max(w2_move, W_MIN)
                    phi += np.sign(phi_diff) * w2_move * DT
                else:
                    phi = phi_t_adj

                # Check if arrived
                if abs(theta_t - theta) < 0.01 and abs(phi_t_adj - phi) < 0.01:
                    in_transit = False
                    dwell_counter = 0
            else:
                # Dwelling at target — hold position
                # Motor 2 stays at target phi (no continuous rotation)
                dwell_counter += 1

                if dwell_counter >= dwell_steps:
                    # Move to next target
                    target_idx += 1
                    if target_idx >= N_points:
                        target_idx = 0
                        cycle_count += 1
                    in_transit = True

            # Compute gravity vector and accumulate
            gx, gy, gz = gravity_vector(theta, phi)
            gx_s += gx
            gy_s += gy
            gz_s += gz
            cnt = i + 1
            g_ta_mag = np.sqrt(
                (gx_s / cnt) ** 2 + (gy_s / cnt) ** 2 + (gz_s / cnt) ** 2
            )

            theta_list.append(theta)
            phi_list.append(phi)
            if compute_tasmg:
                tasmg_list.append(g_ta_mag)

        all_thetas.extend(theta_list)
        all_phis.extend(phi_list)
        tasmg_arr_all.append(tasmg_list)

        if compute_tasmg and tasmg_list:
            ta = np.array(tasmg_list)
            exceed = np.where(ta >= TASMG_THRESHOLD)[0]
            tasmg_times.append(exceed[-1] * DT / 3600.0 if len(exceed) > 0 else 0.0)

    tasmg_mean = (
        np.mean(np.array(tasmg_arr_all), axis=0)
        if tasmg_arr_all and tasmg_arr_all[0]
        else []
    )
    return {
        "theta": np.array(all_thetas),
        "phi": np.array(all_phis),
        "tasmg_arr": tasmg_mean,
        "tasmg_time": np.mean(tasmg_times) if tasmg_times else None,
        "tasmg_std": np.std(tasmg_times) if tasmg_times else 0.0,
        "cycles_completed": cycle_count,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. Comprehensive comparison
# ─────────────────────────────────────────────────────────────────────────────
def evaluate_strategy(theta_arr, label=""):
    """Compute all metrics for a strategy."""
    I5 = compute_pole_index(theta_arr, 5.0)
    bands = compute_density_bands(theta_arr)
    D_std = compute_D_std(theta_arr)
    H_norm = compute_spherical_entropy(theta_arr)
    chi2, p_val = compute_chi2(theta_arr)

    D_0_10 = bands.get((0, 10), 0)
    D_80_90 = bands.get((80, 90), 0)

    if label:
        print(f"\n{'='*60}")
        print(f"  {label}")
        print(f"{'='*60}")
        print(f"  I(5°)       = {I5:.4f}   (ideal = 1.000)")
        print(f"  D[0°-10°]   = {D_0_10:.4f}   (ideal = 1.000)")
        print(f"  D[80°-90°]  = {D_80_90:.4f}   (ideal = 1.000)")
        print(f"  D_std       = {D_std:.4f}   (ideal = 0.000)")
        print(f"  H_norm      = {H_norm:.4f}   (ideal = 1.000)")
        print(f"  chi2        = {chi2:.1f}     (ideal ≈ 8)")
        print(f"  All bands:")
        for (t1, t2), D in sorted(bands.items()):
            print(f"    D[{t1:2d}°-{t2:2d}°] = {D:.4f}")

    return {
        "I5": I5,
        "D_0_10": D_0_10,
        "D_80_90": D_80_90,
        "D_std": D_std,
        "H_norm": H_norm,
        "chi2": chi2,
        "p_value": p_val,
        "bands": {f"{t1}-{t2}": D for (t1, t2), D in bands.items()},
    }


def run_comparison():
    """Run full comparison: Fibonacci vs paper strategies."""
    W_MAX = 0.5  # ratio = 5
    T_HOURS = 2.0
    N_TRIALS_TASMG = 10

    results = {}

    # ── Paper strategies (baseline) ──────────────────────────────────────
    print("\n" + "█" * 60)
    print("  RUNNING PAPER BASELINE STRATEGIES (ratio=5, T=2h)")
    print("█" * 60)

    # Reciprocal sinusoidal
    t0 = time_mod.time()
    res_recip = run_simulation("reciprocal", W_MAX, T_hours=T_HOURS)
    results["reciprocal"] = evaluate_strategy(
        res_recip["theta"], "Reciprocal Sinusoidal"
    )
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Halton
    t0 = time_mod.time()
    res_halton = run_simulation("halton", W_MAX, T_hours=T_HOURS)
    results["halton"] = evaluate_strategy(res_halton["theta"], "Halton Quasi-Random")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Adaptive blend
    t0 = time_mod.time()
    res_blend = run_simulation("halton_blend", W_MAX, T_hours=T_HOURS)
    results["adaptive_blend"] = evaluate_strategy(
        res_blend["theta"], "Adaptive Blend (α=0.778)"
    )
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # ── Fibonacci strategies ─────────────────────────────────────────────
    print("\n" + "█" * 60)
    print("  RUNNING FIBONACCI LATTICE STRATEGIES (ratio=5, T=2h)")
    print("█" * 60)

    # Parameter sweep: N_points and T_dwell
    fib_configs = [
        {"N_points": 500,  "T_dwell": 5.0,  "order": "nearest",   "label": "Fib-500, dwell=5s, nearest"},
        {"N_points": 500,  "T_dwell": 5.0,  "order": "antipodal", "label": "Fib-500, dwell=5s, antipodal"},
        {"N_points": 1000, "T_dwell": 3.0,  "order": "nearest",   "label": "Fib-1000, dwell=3s, nearest"},
        {"N_points": 1000, "T_dwell": 3.0,  "order": "antipodal", "label": "Fib-1000, dwell=3s, antipodal"},
        {"N_points": 2000, "T_dwell": 1.5,  "order": "nearest",   "label": "Fib-2000, dwell=1.5s, nearest"},
        {"N_points": 2000, "T_dwell": 1.5,  "order": "antipodal", "label": "Fib-2000, dwell=1.5s, antipodal"},
    ]

    for cfg in fib_configs:
        t0 = time_mod.time()
        res = run_fibonacci_simulation(
            w_max=W_MAX,
            N_points=cfg["N_points"],
            T_hours=T_HOURS,
            order_mode=cfg["order"],
            T_dwell=cfg["T_dwell"],
        )
        key = cfg["label"].replace(", ", "_").replace("=", "").replace(" ", "_")
        results[key] = evaluate_strategy(res["theta"], cfg["label"])
        results[key]["cycles_completed"] = res.get("cycles_completed", 0)
        print(f"  Cycles completed: {res.get('cycles_completed', 0)}")
        print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # ── taSMG comparison (T=8h) ──────────────────────────────────────────
    print("\n" + "█" * 60)
    print("  RUNNING taSMG CONVERGENCE COMPARISON (ratio=5, T=8h)")
    print("█" * 60)

    T_TASMG = 8.0

    # Reciprocal sinusoidal taSMG
    t0 = time_mod.time()
    res_recip_ta = run_simulation(
        "reciprocal", W_MAX, T_hours=T_TASMG, n_trials=N_TRIALS_TASMG, compute_tasmg=True
    )
    print(f"  Reciprocal: taSMG = {res_recip_ta['tasmg_time']:.2f} ± {res_recip_ta['tasmg_std']:.2f} h")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Motor 2 co-modulation taSMG
    t0 = time_mod.time()
    res_comod_ta = run_simulation(
        "motor2_comod", W_MAX, T_hours=T_TASMG, n_trials=N_TRIALS_TASMG, compute_tasmg=True
    )
    print(f"  Motor2 co-mod: taSMG = {res_comod_ta['tasmg_time']:.2f} ± {res_comod_ta['tasmg_std']:.2f} h")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Adaptive blend taSMG
    t0 = time_mod.time()
    res_blend_ta = run_simulation(
        "halton_blend", W_MAX, T_hours=T_TASMG, n_trials=N_TRIALS_TASMG, compute_tasmg=True
    )
    print(f"  Adaptive blend: taSMG = {res_blend_ta['tasmg_time']:.2f} ± {res_blend_ta['tasmg_std']:.2f} h")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Fibonacci antipodal taSMG (best candidate for convergence)
    t0 = time_mod.time()
    res_fib_ta = run_fibonacci_simulation(
        w_max=W_MAX,
        N_points=1000,
        T_hours=T_TASMG,
        order_mode="antipodal",
        T_dwell=3.0,
        n_trials=N_TRIALS_TASMG,
        compute_tasmg=True,
    )
    print(f"  Fibonacci antipodal: taSMG = {res_fib_ta['tasmg_time']:.2f} ± {res_fib_ta['tasmg_std']:.2f} h")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # Fibonacci nearest taSMG
    t0 = time_mod.time()
    res_fib_nn_ta = run_fibonacci_simulation(
        w_max=W_MAX,
        N_points=1000,
        T_hours=T_TASMG,
        order_mode="nearest",
        T_dwell=3.0,
        n_trials=N_TRIALS_TASMG,
        compute_tasmg=True,
    )
    print(f"  Fibonacci nearest: taSMG = {res_fib_nn_ta['tasmg_time']:.2f} ± {res_fib_nn_ta['tasmg_std']:.2f} h")
    print(f"  (elapsed: {time_mod.time()-t0:.1f}s)")

    # ── Store taSMG results ──────────────────────────────────────────────
    tasmg_results = {
        "reciprocal": {"time": res_recip_ta["tasmg_time"], "std": res_recip_ta["tasmg_std"]},
        "motor2_comod": {"time": res_comod_ta["tasmg_time"], "std": res_comod_ta["tasmg_std"]},
        "adaptive_blend": {"time": res_blend_ta["tasmg_time"], "std": res_blend_ta["tasmg_std"]},
        "fibonacci_antipodal": {"time": res_fib_ta["tasmg_time"], "std": res_fib_ta["tasmg_std"]},
        "fibonacci_nearest": {"time": res_fib_nn_ta["tasmg_time"], "std": res_fib_nn_ta["tasmg_std"]},
    }

    # ── Summary table ────────────────────────────────────────────────────
    print("\n\n" + "█" * 80)
    print("  SUMMARY COMPARISON TABLE")
    print("█" * 80)
    print(f"{'Strategy':<40} {'I(5°)':>8} {'D[0-10]':>8} {'D[80-90]':>9} {'D_std':>8} {'χ²':>10}")
    print("─" * 80)
    print(f"{'Ideal':40} {'1.000':>8} {'1.000':>8} {'1.000':>9} {'0.000':>8} {'≈8':>10}")
    print("─" * 80)
    for key, val in results.items():
        label = key.replace("_", " ")[:39]
        print(
            f"{label:<40} {val['I5']:>8.4f} {val['D_0_10']:>8.4f} {val['D_80_90']:>9.4f} "
            f"{val['D_std']:>8.4f} {val['chi2']:>10.0f}"
        )

    print("\n\n" + "█" * 80)
    print("  taSMG CONVERGENCE COMPARISON (T=8h, N=10 seeds)")
    print("█" * 80)
    print(f"{'Strategy':<40} {'taSMG [h]':>12} {'± std':>8}")
    print("─" * 60)
    for key, val in tasmg_results.items():
        t_val = val["time"] if val["time"] is not None else float("inf")
        s_val = val["std"]
        conv = f"{t_val:.2f}" if t_val < 100 else "DNF"
        print(f"{key:<40} {conv:>12} {s_val:>8.2f}")

    # ── Generate comparison figures ──────────────────────────────────────
    print("\n\nGenerating comparison figures...")
    generate_figures(results, tasmg_results,
                     res_recip, res_halton, res_blend,
                     res_recip_ta, res_comod_ta, res_blend_ta, res_fib_ta, res_fib_nn_ta)

    # ── Save results ─────────────────────────────────────────────────────
    serializable = {}
    for k, v in results.items():
        sv = {}
        for kk, vv in v.items():
            if isinstance(vv, (np.floating, np.integer)):
                sv[kk] = float(vv)
            elif isinstance(vv, dict):
                sv[kk] = {kkk: float(vvv) if isinstance(vvv, (np.floating, np.integer)) else vvv
                          for kkk, vvv in vv.items()}
            else:
                sv[kk] = vv
        serializable[k] = sv

    with open("fibonacci_comparison_results.json", "w") as f:
        json.dump({"uniformity": serializable, "tasmg": tasmg_results}, f, indent=2, default=str)
    print("Results saved to fibonacci_comparison_results.json")


# ─────────────────────────────────────────────────────────────────────────────
# 4. Publication figures
# ─────────────────────────────────────────────────────────────────────────────
def generate_figures(results, tasmg_results,
                     res_recip, res_halton, res_blend,
                     res_recip_ta, res_comod_ta, res_blend_ta, res_fib_ta, res_fib_nn_ta):
    """Generate comparison plots."""

    # ── Fig A: Latitude-band density comparison ──────────────────────────
    fig, ax = plt.subplots(figsize=(7, 4.5))

    band_centers = [5, 15, 25, 35, 45, 55, 65, 75, 85]
    band_keys = [f"{t1}-{t1+10}" for t1 in range(0, 90, 10)]

    strategies_to_plot = [
        ("reciprocal",       "Reciprocal sinusoidal", "firebrick", "s", "-"),
        ("halton",           "Halton quasi-random",    "mediumpurple", "D", "--"),
        ("adaptive_blend",   "Adaptive blend",         "teal", "o", "-"),
    ]

    # Find best Fibonacci result by D_std
    fib_keys = [k for k in results if k.startswith("Fib")]
    if fib_keys:
        best_fib = min(fib_keys, key=lambda k: results[k]["D_std"])
        strategies_to_plot.append(
            (best_fib, f"Fibonacci ({best_fib.split('_')[0].replace('Fib-', 'N=')})", "darkorange", "^", "-")
        )
        # Also add antipodal if different
        best_fib_anti = min(
            [k for k in fib_keys if "antipodal" in k],
            key=lambda k: results[k]["D_std"],
            default=None
        )
        if best_fib_anti and best_fib_anti != best_fib:
            strategies_to_plot.append(
                (best_fib_anti, f"Fibonacci antipodal", "royalblue", "v", "-")
            )

    for key, label, color, marker, ls in strategies_to_plot:
        if key in results:
            D_vals = [results[key]["bands"].get(bk, 0) for bk in band_keys]
            ax.plot(band_centers, D_vals, color=color, marker=marker, ls=ls,
                    markersize=5, label=label)

    ax.axhline(1.0, color="black", ls="--", lw=0.8, alpha=0.5, label="Ideal (D=1)")
    ax.set_xlabel("Latitude band centre [°]")
    ax.set_ylabel("Density index D")
    ax.set_title("Latitude-band density comparison (ratio=5, T=2h)")
    ax.legend(loc="upper left", fontsize=7)
    ax.set_xlim(0, 90)
    ax.set_ylim(0, max(3.0, ax.get_ylim()[1]))
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig("fig_fibonacci_density_comparison.png")
    print("  Saved: fig_fibonacci_density_comparison.png")
    plt.close(fig)

    # ── Fig B: I(5°) bar chart ───────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(8, 4))

    bar_data = []
    for key, val in results.items():
        label = key.replace("_", "\n")[:25]
        bar_data.append((label, val["I5"]))

    labels, vals = zip(*bar_data)
    colors = ["firebrick" if "reciprocal" in l.lower() else
              "mediumpurple" if "halton" in l.lower() else
              "teal" if "blend" in l.lower() else
              "darkorange"
              for l in labels]

    x = np.arange(len(labels))
    bars = ax.bar(x, vals, color=colors, alpha=0.8, edgecolor="black", linewidth=0.5)
    ax.axhline(1.0, color="black", ls="--", lw=1, alpha=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6, rotation=45, ha="right")
    ax.set_ylabel("I(5°)")
    ax.set_title("Pole concentration index comparison")

    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.05,
                f"{val:.3f}", ha="center", va="bottom", fontsize=6)

    fig.tight_layout()
    fig.savefig("fig_fibonacci_I5_comparison.png")
    print("  Saved: fig_fibonacci_I5_comparison.png")
    plt.close(fig)

    # ── Fig C: D_std bar chart ───────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(8, 4))

    bar_data = []
    for key, val in results.items():
        label = key.replace("_", "\n")[:25]
        bar_data.append((label, val["D_std"]))

    labels, vals = zip(*bar_data)
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, color=colors, alpha=0.8, edgecolor="black", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6, rotation=45, ha="right")
    ax.set_ylabel("D_std")
    ax.set_title("Global uniformity (D_std) comparison — lower is better")

    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.005,
                f"{val:.3f}", ha="center", va="bottom", fontsize=6)

    fig.tight_layout()
    fig.savefig("fig_fibonacci_Dstd_comparison.png")
    print("  Saved: fig_fibonacci_Dstd_comparison.png")
    plt.close(fig)

    # ── Fig D: taSMG convergence curves ──────────────────────────────────
    fig, ax = plt.subplots(figsize=(7, 4.5))

    T_TASMG = 8.0
    N_tasmg = int(T_TASMG * 3600 / DT) + 1
    t_axis = np.arange(N_tasmg) * DT / 3600.0

    tasmg_data = [
        (res_recip_ta, "Reciprocal sinusoidal", "firebrick", "-"),
        (res_comod_ta, "Motor 2 co-modulation", "purple", "--"),
        (res_blend_ta, "Adaptive blend", "teal", "-"),
        (res_fib_ta, "Fibonacci antipodal", "darkorange", "-"),
        (res_fib_nn_ta, "Fibonacci nearest", "royalblue", "--"),
    ]

    for res_data, label, color, ls in tasmg_data:
        ta = res_data["tasmg_arr"]
        if len(ta) > 0:
            # Subsample for plotting
            step = max(1, len(ta) // 5000)
            ax.plot(t_axis[::step][:len(ta[::step])], ta[::step],
                    color=color, ls=ls, lw=1.2, label=label, alpha=0.8)

    ax.axhline(1e-3, color="gray", ls=":", lw=0.8, label="10⁻³ G threshold")
    ax.set_xlabel("Time [h]")
    ax.set_ylabel("|ḡ(t)| [G]")
    ax.set_yscale("log")
    ax.set_title("taSMG convergence comparison (ratio=5)")
    ax.legend(loc="upper right", fontsize=7)
    ax.set_xlim(0, T_TASMG)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig("fig_fibonacci_tasmg_comparison.png")
    print("  Saved: fig_fibonacci_tasmg_comparison.png")
    plt.close(fig)

    # ── Fig E: Unit sphere visualization ─────────────────────────────────
    try:
        fig = plt.figure(figsize=(14, 5))

        sphere_data = [
            (res_recip, "Reciprocal sinusoidal\nI(5°)=4.497"),
            (res_blend, "Adaptive blend\nI(5°)=0.994"),
        ]

        # Add best Fibonacci
        if fib_keys:
            best_fib_key = min(fib_keys, key=lambda k: results[k]["D_std"])
            # Re-run for sphere viz
            res_fib_viz = run_fibonacci_simulation(
                w_max=0.5, N_points=1000, T_hours=2.0,
                order_mode="antipodal", T_dwell=3.0,
            )
            I5_fib = compute_pole_index(res_fib_viz["theta"], 5.0)
            sphere_data.append(
                (res_fib_viz, f"Fibonacci antipodal\nI(5°)={I5_fib:.3f}")
            )

        for idx, (res_data, title) in enumerate(sphere_data):
            ax = fig.add_subplot(1, len(sphere_data), idx + 1, projection="3d")

            theta_arr = res_data["theta"]
            phi_arr = res_data["phi"]

            # Sample 8000 points
            N_sample = min(8000, len(theta_arr))
            sample_idx = np.random.choice(len(theta_arr), N_sample, replace=False)
            th_s = theta_arr[sample_idx]
            ph_s = phi_arr[sample_idx]

            # Gravity vector endpoints
            gx_arr = np.cos(th_s) * np.sin(ph_s)
            gy_arr = -np.sin(th_s)
            gz_arr = -np.cos(th_s) * np.cos(ph_s)

            # Color by local density (KDE approximation via binning)
            from scipy.stats import gaussian_kde
            try:
                coords = np.vstack([gx_arr, gy_arr, gz_arr])
                kde = gaussian_kde(coords, bw_method=0.15)
                density = kde(coords)
                density = (density - density.min()) / (density.max() - density.min() + 1e-10)
            except Exception:
                density = np.ones(N_sample) * 0.5

            ax.scatter(gx_arr, gy_arr, gz_arr, c=density, cmap="viridis",
                       s=0.5, alpha=0.6)
            ax.set_title(title, fontsize=8)
            ax.set_xlim(-1, 1)
            ax.set_ylim(-1, 1)
            ax.set_zlim(-1, 1)
            ax.set_xlabel("X", fontsize=6)
            ax.set_ylabel("Y", fontsize=6)
            ax.set_zlabel("Z", fontsize=6)
            ax.tick_params(labelsize=5)

        fig.suptitle("Gravity-vector distribution on unit sphere (ratio=5, T=2h)", fontsize=10)
        fig.tight_layout()
        fig.savefig("fig_fibonacci_sphere_comparison.png")
        print("  Saved: fig_fibonacci_sphere_comparison.png")
        plt.close(fig)
    except Exception as e:
        print(f"  Warning: sphere plot failed: {e}")


if __name__ == "__main__":
    print("=" * 80)
    print("  FIBONACCI LATTICE TARGET-DWELL STRATEGY SIMULATION")
    print("  Comparison with Adaptive Blend (paper baseline)")
    print("=" * 80)

    t_start = time_mod.time()
    run_comparison()
    print(f"\nTotal elapsed: {time_mod.time() - t_start:.1f}s")
