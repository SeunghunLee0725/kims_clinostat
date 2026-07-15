"""
fibonacci_lattice_v2.py
========================
Fibonacci Lattice Target-Dwell Strategy v2 for Two-Axis Clinostats.

Key improvement over v1: Motor 2 continues rotating during dwell,
so the gravity vector sweeps a full latitude circle at each target
latitude rather than sitting at a fixed point.

Variants tested:
  A. Equal dwell (Motor 2 rotating)
  B. Area-weighted dwell: T_dwell(λ) ∝ cos(λ), more time at equator
  C. Antipodal + Motor 2 co-modulation for taSMG
  D. Sweep mode: Motor 1 moves slowly through Fibonacci latitudes
     (not stop-and-dwell) while Motor 2 rotates continuously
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

matplotlib.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
    "xtick.labelsize": 8, "ytick.labelsize": 8,
    "legend.fontsize": 7.5, "legend.framealpha": 0.85,
    "axes.linewidth": 0.8, "lines.linewidth": 1.5,
    "figure.dpi": 150, "savefig.dpi": 300,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
})

PHI_GOLDEN = (1 + np.sqrt(5)) / 2


# ─────────────────────────────────────────────────────────────────────────────
# 1. Fibonacci lattice generation + ordering
# ─────────────────────────────────────────────────────────────────────────────
def fibonacci_lattice(N):
    """Generate N near-uniform points on unit sphere via Fibonacci spiral."""
    indices = np.arange(N)
    lat = np.arcsin(1 - 2 * indices / (N - 1))  # [-π/2, π/2]
    lon = (2 * np.pi * indices / PHI_GOLDEN) % (2 * np.pi)
    return lat, lon


def antipodal_order(lat, lon):
    """Order: alternate between point and its nearest antipode."""
    N = len(lat)
    x = np.cos(lat) * np.cos(lon)
    y = np.cos(lat) * np.sin(lon)
    z = np.sin(lat)
    coords = np.column_stack([x, y, z])

    used = np.zeros(N, dtype=bool)
    order = []
    current = 0
    used[current] = True
    order.append(current)

    while len(order) < N:
        curr_pos = coords[order[-1]]
        # Find nearest antipodal point
        anti_dists = np.sum((coords + curr_pos) ** 2, axis=1)
        anti_dists[used] = np.inf
        if np.all(np.isinf(anti_dists)):
            break
        anti_idx = np.argmin(anti_dists)
        used[anti_idx] = True
        order.append(anti_idx)
        if len(order) >= N:
            break
        # From antipode, nearest unused
        curr_pos2 = coords[anti_idx]
        dists = np.sum((coords - curr_pos2) ** 2, axis=1)
        dists[used] = np.inf
        if np.all(np.isinf(dists)):
            break
        nxt = np.argmin(dists)
        used[nxt] = True
        order.append(nxt)

    return np.array(order)


def latitude_sweep_order(lat):
    """
    Order points by latitude sweep: equator → north pole → equator → south pole → ...
    Ensures systematic coverage of all latitudes.
    """
    N = len(lat)
    # Sort by absolute latitude, alternating hemispheres
    pos_idx = np.where(lat >= 0)[0]
    neg_idx = np.where(lat < 0)[0]

    pos_sorted = pos_idx[np.argsort(lat[pos_idx])]      # equator → north
    neg_sorted = neg_idx[np.argsort(-lat[neg_idx])]      # equator → south

    # Interleave: north sweep, then south sweep
    order = []
    for p, n in zip(pos_sorted, neg_sorted):
        order.extend([p, n])
    # Handle remainder
    if len(pos_sorted) > len(neg_sorted):
        order.extend(pos_sorted[len(neg_sorted):])
    elif len(neg_sorted) > len(pos_sorted):
        order.extend(neg_sorted[len(pos_sorted):])

    return np.array(order)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Simulation engine v2
# ─────────────────────────────────────────────────────────────────────────────
def run_fibonacci_v2(
    w_max,
    N_points=500,
    T_hours=2.0,
    order_mode="antipodal",
    T_dwell_base=5.0,       # base dwell time [s]
    area_weighted=False,     # if True, T_dwell ∝ cos(lat)
    motor2_comod=False,      # if True, ω₂ = ω₂_base · |cos θ| during dwell
    sweep_mode=False,        # if True, Motor 1 moves slowly instead of snap
    n_trials=1,
    compute_tasmg=False,
):
    """
    Fibonacci lattice strategy v2.
    Motor 2 rotates continuously during dwell (unlike v1 which held it fixed).
    """
    N_sim = int(T_hours * 3600 / DT) + 1

    lat_fib, lon_fib = fibonacci_lattice(N_points)

    if order_mode == "antipodal":
        idx_order = antipodal_order(lat_fib, lon_fib)
    elif order_mode == "lat_sweep":
        idx_order = latitude_sweep_order(lat_fib)
    else:
        idx_order = np.arange(N_points)

    lat_ordered = lat_fib[idx_order]

    # Compute dwell steps for each target
    if area_weighted:
        # T_dwell(λ) ∝ cos(λ), normalised so total dwell = N_points * T_dwell_base
        cos_weights = np.abs(np.cos(lat_ordered))
        cos_weights = cos_weights / cos_weights.mean()  # normalise to mean=1
        dwell_steps_arr = (cos_weights * T_dwell_base / DT).astype(int)
        dwell_steps_arr = np.maximum(dwell_steps_arr, int(0.5 / DT))  # min 0.5s
    else:
        dwell_steps_arr = np.full(N_points, int(T_dwell_base / DT), dtype=int)

    all_thetas, all_phis = [], []
    tasmg_arr_all, tasmg_times = [], []

    for _trial in range(n_trials):
        w2_eff = W2_BASE * (1.0 + np.random.uniform(-W2_JITTER, W2_JITTER))
        theta, phi = 0.0, 0.0
        gx_s = gy_s = gz_s = 0.0
        theta_list, phi_list, tasmg_list = [], [], []

        target_idx = 0
        dwell_counter = 0
        in_transit = True
        cycle_count = 0

        for i in range(N_sim):
            t_idx = target_idx % N_points
            theta_t = lat_ordered[t_idx]
            current_dwell_steps = dwell_steps_arr[t_idx]

            if in_transit:
                # Move Motor 1 toward target at proportional speed
                theta_diff = theta_t - theta
                if abs(theta_diff) > 0.005:
                    w1 = min(abs(theta_diff) / (2 * DT), w_max)
                    w1 = max(w1, W_MIN)
                    theta += np.sign(theta_diff) * w1 * DT
                else:
                    theta = theta_t
                    in_transit = False
                    dwell_counter = 0

                # Motor 2 keeps rotating during transit
                phi += w2_eff * DT

            else:
                # DWELL: Motor 1 stays at target latitude
                if sweep_mode:
                    # Slow drift toward target (don't snap)
                    theta_diff = theta_t - theta
                    if abs(theta_diff) > 0.001:
                        w1 = max(abs(theta_diff) / (current_dwell_steps * DT), W_MIN)
                        w1 = min(w1, w_max)
                        theta += np.sign(theta_diff) * w1 * DT
                # else: theta stays fixed at target

                # Motor 2: continuous rotation (key v2 change!)
                if motor2_comod:
                    # Co-modulate: ω₂ = ω₂_base · |cos θ|
                    w2_dwell = max(W2_BASE * abs(np.cos(theta)), 0.01)
                else:
                    w2_dwell = w2_eff
                phi += w2_dwell * DT

                dwell_counter += 1
                if dwell_counter >= current_dwell_steps:
                    target_idx += 1
                    if target_idx >= N_points:
                        target_idx = 0
                        cycle_count += 1
                    in_transit = True

            # Gravity vector computation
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
# 3. Evaluation helper
# ─────────────────────────────────────────────────────────────────────────────
def evaluate(theta_arr, label=""):
    I5 = compute_pole_index(theta_arr, 5.0)
    bands = compute_density_bands(theta_arr)
    D_std = compute_D_std(theta_arr)
    H_norm = compute_spherical_entropy(theta_arr)
    chi2, p_val = compute_chi2(theta_arr)
    D_0_10 = bands.get((0, 10), 0)
    D_80_90 = bands.get((80, 90), 0)

    if label:
        print(f"\n{'─'*60}")
        print(f"  {label}")
        print(f"{'─'*60}")
        print(f"  I(5°)={I5:.4f}  D[0-10]={D_0_10:.4f}  D[80-90]={D_80_90:.4f}  "
              f"D_std={D_std:.4f}  χ²={chi2:.0f}")
        for (t1, t2), D in sorted(bands.items()):
            bar = "█" * int(D * 20)
            print(f"    D[{t1:2d}°-{t2:2d}°] = {D:.4f}  {bar}")

    return {
        "I5": float(I5), "D_0_10": float(D_0_10), "D_80_90": float(D_80_90),
        "D_std": float(D_std), "H_norm": float(H_norm),
        "chi2": float(chi2), "p_value": float(p_val),
        "bands": {f"{t1}-{t2}": float(D) for (t1, t2), D in bands.items()},
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. Main comparison
# ─────────────────────────────────────────────────────────────────────────────
def run_all():
    W_MAX = 0.5  # ratio = 5
    T_H = 2.0
    results = {}

    # ── Baselines ────────────────────────────────────────────────────────
    print("\n" + "█" * 70)
    print("  BASELINES (ratio=5, T=2h)")
    print("█" * 70)

    res = run_simulation("reciprocal", W_MAX, T_hours=T_H)
    results["Reciprocal sinusoidal"] = evaluate(res["theta"], "Reciprocal sinusoidal")
    _res_recip = res

    res = run_simulation("halton", W_MAX, T_hours=T_H)
    results["Halton quasi-random"] = evaluate(res["theta"], "Halton quasi-random")

    res = run_simulation("halton_blend", W_MAX, T_hours=T_H)
    results["Adaptive blend (α=0.778)"] = evaluate(res["theta"], "Adaptive blend (α=0.778)")
    _res_blend = res

    # ── Fibonacci v2 variants ────────────────────────────────────────────
    print("\n" + "█" * 70)
    print("  FIBONACCI v2 VARIANTS (Motor 2 rotating during dwell)")
    print("█" * 70)

    configs = [
        # (label, N, T_dwell, order, area_weighted, motor2_comod, sweep)
        ("Fib-500 equal-dwell antipodal",       500, 5.0, "antipodal", False, False, False),
        ("Fib-500 area-weighted antipodal",     500, 5.0, "antipodal", True,  False, False),
        ("Fib-500 equal-dwell lat-sweep",       500, 5.0, "lat_sweep", False, False, False),
        ("Fib-500 area-weighted lat-sweep",     500, 5.0, "lat_sweep", True,  False, False),
        ("Fib-500 equal + M2-comod antipodal",  500, 5.0, "antipodal", False, True,  False),
        ("Fib-1000 equal-dwell antipodal",     1000, 3.0, "antipodal", False, False, False),
        ("Fib-1000 area-weighted antipodal",   1000, 3.0, "antipodal", True,  False, False),
        ("Fib-1000 equal + M2-comod antipodal",1000, 3.0, "antipodal", False, True,  False),
        ("Fib-300 equal-dwell antipodal",       300, 8.0, "antipodal", False, False, False),
        ("Fib-300 area-weighted antipodal",     300, 8.0, "antipodal", True,  False, False),
    ]

    best_key = None
    best_score = float("inf")  # optimise for D_std

    for label, N, Td, order, aw, m2c, sw in configs:
        t0 = time_mod.time()
        res = run_fibonacci_v2(
            w_max=W_MAX, N_points=N, T_hours=T_H,
            order_mode=order, T_dwell_base=Td,
            area_weighted=aw, motor2_comod=m2c, sweep_mode=sw,
        )
        r = evaluate(res["theta"], label)
        r["cycles"] = res.get("cycles_completed", 0)
        results[label] = r
        print(f"  Cycles: {r['cycles']}  elapsed: {time_mod.time()-t0:.1f}s")

        # Track best by composite score: D_std + |I5 - 1|
        score = r["D_std"] + abs(r["I5"] - 1.0)
        if score < best_score:
            best_score = score
            best_key = label

    print(f"\n  ★ Best overall: {best_key} (score={best_score:.4f})")

    # ── taSMG for best configs ───────────────────────────────────────────
    print("\n" + "█" * 70)
    print("  taSMG CONVERGENCE (ratio=5, T=8h, N=10 seeds)")
    print("█" * 70)

    T_TA = 8.0
    N_SEEDS = 10

    tasmg_configs = [
        ("Reciprocal sinusoidal",   "reciprocal",   {}),
        ("Motor 2 co-mod",          "motor2_comod", {}),
        ("Adaptive blend",          "halton_blend",  {}),
    ]

    tasmg_results = {}
    for label, strat, _ in tasmg_configs:
        t0 = time_mod.time()
        res = run_simulation(strat, W_MAX, T_hours=T_TA, n_trials=N_SEEDS, compute_tasmg=True)
        t_conv = res["tasmg_time"] if res["tasmg_time"] is not None else float("inf")
        tasmg_results[label] = {"time": t_conv, "std": res["tasmg_std"], "arr": res["tasmg_arr"]}
        conv_str = f"{t_conv:.2f}" if t_conv < 100 else "DNF"
        print(f"  {label:<40} taSMG={conv_str} ± {res['tasmg_std']:.2f} h  ({time_mod.time()-t0:.1f}s)")

    # Fibonacci taSMG tests
    fib_tasmg_configs = [
        ("Fib-500 equal antipodal",     500, 5.0, "antipodal", False, False),
        ("Fib-500 area-wt antipodal",   500, 5.0, "antipodal", True,  False),
        ("Fib-500 equal+M2c antipodal", 500, 5.0, "antipodal", False, True),
        ("Fib-300 equal antipodal",     300, 8.0, "antipodal", False, False),
        ("Fib-300 area-wt antipodal",   300, 8.0, "antipodal", True,  False),
    ]

    for label, N, Td, order, aw, m2c in fib_tasmg_configs:
        t0 = time_mod.time()
        res = run_fibonacci_v2(
            w_max=W_MAX, N_points=N, T_hours=T_TA,
            order_mode=order, T_dwell_base=Td,
            area_weighted=aw, motor2_comod=m2c,
            n_trials=N_SEEDS, compute_tasmg=True,
        )
        t_conv = res["tasmg_time"] if res["tasmg_time"] is not None else float("inf")
        tasmg_results[label] = {"time": t_conv, "std": res["tasmg_std"], "arr": res["tasmg_arr"]}
        conv_str = f"{t_conv:.2f}" if t_conv < 100 else "DNF"
        print(f"  {label:<40} taSMG={conv_str} ± {res['tasmg_std']:.2f} h  ({time_mod.time()-t0:.1f}s)")

    # ── Summary ──────────────────────────────────────────────────────────
    print("\n\n" + "█" * 90)
    print("  COMPREHENSIVE COMPARISON TABLE")
    print("█" * 90)
    print(f"{'Strategy':<42} {'I(5°)':>7} {'D[0-10]':>8} {'D[80-90]':>9} {'D_std':>7} {'χ²':>8} {'Cyc':>4}")
    print("─" * 90)
    print(f"{'Ideal':42} {'1.000':>7} {'1.000':>8} {'1.000':>9} {'0.000':>7} {'≈8':>8} {'':>4}")
    print("─" * 90)
    for key, val in results.items():
        cyc = val.get("cycles", "")
        print(
            f"{key:<42} {val['I5']:>7.4f} {val['D_0_10']:>8.4f} {val['D_80_90']:>9.4f} "
            f"{val['D_std']:>7.4f} {val['chi2']:>8.0f} {str(cyc):>4}"
        )

    print(f"\n{'taSMG Convergence':<42} {'Time [h]':>10} {'± std':>8}")
    print("─" * 60)
    for key, val in tasmg_results.items():
        t_val = val["time"]
        conv_str = f"{t_val:.2f}" if t_val < 100 else "DNF"
        print(f"{key:<42} {conv_str:>10} {val['std']:>8.2f}")

    # ── Generate figures ─────────────────────────────────────────────────
    generate_figures_v2(results, tasmg_results)

    # ── Save ─────────────────────────────────────────────────────────────
    save_results = {}
    for k, v in results.items():
        sv = {kk: vv for kk, vv in v.items()}
        save_results[k] = sv

    save_tasmg = {}
    for k, v in tasmg_results.items():
        save_tasmg[k] = {"time": v["time"], "std": v["std"]}

    with open("fibonacci_v2_results.json", "w") as f:
        json.dump({"uniformity": save_results, "tasmg": save_tasmg}, f, indent=2, default=str)
    print("\nResults saved to fibonacci_v2_results.json")


# ─────────────────────────────────────────────────────────────────────────────
# 5. Figures
# ─────────────────────────────────────────────────────────────────────────────
def generate_figures_v2(results, tasmg_results):
    print("\nGenerating figures...")

    band_centers = [5, 15, 25, 35, 45, 55, 65, 75, 85]
    band_keys = [f"{t1}-{t1+10}" for t1 in range(0, 90, 10)]

    # ── Fig 1: D-band comparison (baselines vs best Fibonacci) ───────────
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))

    # Left: baselines
    base_strats = [
        ("Reciprocal sinusoidal",     "firebrick",     "s",  "-"),
        ("Halton quasi-random",        "mediumpurple",  "D",  "--"),
        ("Adaptive blend (α=0.778)",   "teal",          "o",  "-"),
    ]
    for key, color, mk, ls in base_strats:
        if key in results:
            D_vals = [results[key]["bands"].get(bk, 0) for bk in band_keys]
            ax1.plot(band_centers, D_vals, color=color, marker=mk, ls=ls,
                     markersize=5, label=f'{key}\nD_std={results[key]["D_std"]:.3f}')

    # Best Fibonacci variants
    fib_keys = [k for k in results if k.startswith("Fib")]
    if fib_keys:
        # Top 3 by D_std
        top3 = sorted(fib_keys, key=lambda k: results[k]["D_std"])[:3]
        fib_colors = ["darkorange", "royalblue", "forestgreen"]
        fib_markers = ["^", "v", "p"]
        for idx, key in enumerate(top3):
            D_vals = [results[key]["bands"].get(bk, 0) for bk in band_keys]
            ax1.plot(band_centers, D_vals, color=fib_colors[idx],
                     marker=fib_markers[idx], ls="-", markersize=5,
                     label=f'{key}\nD_std={results[key]["D_std"]:.3f}')

    ax1.axhline(1.0, color="black", ls="--", lw=0.8, alpha=0.5)
    ax1.set_xlabel("Latitude band centre [°]")
    ax1.set_ylabel("Density index D")
    ax1.set_title("Latitude-band density profile")
    ax1.legend(loc="upper left", fontsize=5.5, ncol=1)
    ax1.set_xlim(0, 90)
    ax1.set_ylim(0, 2.5)
    ax1.grid(True, alpha=0.3)

    # Right: D_std comparison bar chart
    all_keys = list(results.keys())
    d_stds = [results[k]["D_std"] for k in all_keys]
    i5s = [results[k]["I5"] for k in all_keys]

    colors_bar = []
    for k in all_keys:
        if k.startswith("Fib"):
            colors_bar.append("darkorange")
        elif "blend" in k.lower():
            colors_bar.append("teal")
        elif "reciprocal" in k.lower():
            colors_bar.append("firebrick")
        elif "halton" in k.lower():
            colors_bar.append("mediumpurple")
        else:
            colors_bar.append("gray")

    x = np.arange(len(all_keys))
    short_labels = [k.replace("Fib-", "F").replace("antipodal", "anti")
                     .replace("equal-dwell", "eq").replace("area-weighted", "aw")
                     .replace("lat-sweep", "ls").replace("M2-comod", "M2c")
                     for k in all_keys]

    ax2.bar(x, d_stds, color=colors_bar, alpha=0.8, edgecolor="black", linewidth=0.5)
    for xi, (ds, i5) in enumerate(zip(d_stds, i5s)):
        ax2.text(xi, ds + 0.01, f"D={ds:.3f}\nI={i5:.3f}", ha="center", va="bottom", fontsize=5)
    ax2.set_xticks(x)
    ax2.set_xticklabels(short_labels, fontsize=5, rotation=60, ha="right")
    ax2.set_ylabel("D_std (lower = better)")
    ax2.set_title("Global uniformity comparison")
    ax2.grid(True, alpha=0.3, axis="y")

    fig.tight_layout()
    fig.savefig("fig_fibonacci_v2_comparison.png")
    print("  Saved: fig_fibonacci_v2_comparison.png")
    plt.close(fig)

    # ── Fig 2: taSMG convergence ─────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(8, 5))

    tasmg_colors = {
        "Reciprocal sinusoidal": "firebrick",
        "Motor 2 co-mod": "purple",
        "Adaptive blend": "teal",
    }
    # Add Fibonacci colors
    fib_tasmg_keys = [k for k in tasmg_results if k.startswith("Fib")]
    fib_tasmg_colors = ["darkorange", "royalblue", "forestgreen", "crimson", "gold"]
    for idx, k in enumerate(fib_tasmg_keys):
        tasmg_colors[k] = fib_tasmg_colors[idx % len(fib_tasmg_colors)]

    for key, val in tasmg_results.items():
        ta = val.get("arr", [])
        if len(ta) > 0:
            ta = np.array(ta) if not isinstance(ta, np.ndarray) else ta
            N_ta = len(ta)
            t_axis = np.arange(N_ta) * DT / 3600.0
            step = max(1, N_ta // 3000)
            color = tasmg_colors.get(key, "gray")
            ls = "--" if "Fib" in key else "-"
            ax.plot(t_axis[::step][:len(ta[::step])], ta[::step],
                    color=color, ls=ls, lw=1.2, label=key, alpha=0.8)

    ax.axhline(1e-3, color="gray", ls=":", lw=0.8, label="10⁻³ G threshold")
    ax.set_xlabel("Time [h]")
    ax.set_ylabel("|ḡ(t)| [G]")
    ax.set_yscale("log")
    ax.set_title("taSMG convergence comparison (ratio=5, T=8h)")
    ax.legend(loc="upper right", fontsize=6)
    ax.set_xlim(0, 8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig("fig_fibonacci_v2_tasmg.png")
    print("  Saved: fig_fibonacci_v2_tasmg.png")
    plt.close(fig)

    # ── Fig 3: I(5°) vs D_std scatter (Pareto front) ────────────────────
    fig, ax = plt.subplots(figsize=(7, 5))

    for key, val in results.items():
        if key.startswith("Fib"):
            color, mk = "darkorange", "^"
        elif "blend" in key.lower():
            color, mk = "teal", "o"
        elif "reciprocal" in key.lower():
            color, mk = "firebrick", "s"
        elif "halton" in key.lower():
            color, mk = "mediumpurple", "D"
        else:
            color, mk = "gray", "x"

        ax.scatter(abs(val["I5"] - 1.0), val["D_std"], c=color, marker=mk,
                   s=60, edgecolors="black", linewidth=0.5, zorder=3)
        ax.annotate(key[:20], (abs(val["I5"] - 1.0), val["D_std"]),
                    fontsize=4.5, xytext=(3, 3), textcoords="offset points")

    ax.scatter(0, 0, c="gold", marker="*", s=200, edgecolors="black",
               linewidth=0.5, zorder=5, label="Ideal (0, 0)")
    ax.set_xlabel("|I(5°) − 1|  (pole error, lower = better)")
    ax.set_ylabel("D_std  (global non-uniformity, lower = better)")
    ax.set_title("Pareto front: pole accuracy vs. global uniformity")
    ax.legend(fontsize=7)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig("fig_fibonacci_v2_pareto.png")
    print("  Saved: fig_fibonacci_v2_pareto.png")
    plt.close(fig)


if __name__ == "__main__":
    t_start = time_mod.time()
    run_all()
    print(f"\nTotal elapsed: {time_mod.time() - t_start:.1f}s")
