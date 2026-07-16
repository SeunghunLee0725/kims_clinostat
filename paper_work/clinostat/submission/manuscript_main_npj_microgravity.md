# Gravity-vector uniformity versus taSMG convergence in two-axis clinostat microgravity simulation: a Fibonacci-derived latitude-dwell schedule

Author 1¹, Author 2¹
¹ [Institution], [City, Country]
Corresponding author: [email]

---

## Abstract

Two-axis clinostats approximate selected aspects of microgravity by continuously reorienting biological samples; the time-averaged gravity-vector direction distribution is only one of several factors that determine microgravity fidelity. Here we treat controller-level directional-distribution control as a multi-objective problem — pole-cap uniformity, area-corrected latitude-band uniformity, and time-averaged simulated-microgravity (taSMG) settling — in an ideal-actuator numerical model, and identify a robust command law that improves gravity-vector uniformity across all latitudes. Our main result is a Fibonacci-derived latitude target-dwell schedule with continuous Motor 2 rotation: target latitudes are taken from a spherical Fibonacci construction and visited in antipodal order, while Motor 2 continuously samples azimuth. With N = 500 lattice latitudes and 5 s dwell it attains I(5°) = 1.174, D_std = 0.087, and χ² = 2,697 at speed ratio 5 — a 4.6-fold reduction in latitude-band standard deviation and a 6.5-fold reduction in the χ² discrepancy score relative to the reciprocal sinusoidal control law of Kim et al. (2026) — at a deterministic, reproducible operating point. To situate this result we first show analytically that motor speed saturation explains the pole over-concentration of the reciprocal sinusoidal law (I(5°) = 4.50 at ratio 5). A time-interleaved bias-complementary blend of Halton and reciprocal control can in principle cancel the pole bias, but we find it has no robust operating point — the pole-cap index is a non-monotonic, highly sensitive function of the blending fraction and switching period, so its reproducible ratio-5 value is only I(5°) ≈ 0.87, and even at its best-case pole cap it leaves large latitude-band error (D_std = 0.385) — so we report it as a cautionary illustration rather than a recommended controller. A separate Motor 2 co-modulation strategy reduces taSMG settling time from 6.01 ± 0.10 h (N = 10 ω₂ seeds) to 4.15 h (−31%) without altering the latitude distribution; non-converged strategies are right-censored at 8 h. The two spatial objectives are largely concordant — the Fibonacci-derived schedule is near-ideal on both — so the operative tension is between spatial directional uniformity and rapid taSMG convergence; none of the hand-designed controllers tested here reconciles the two, though we did not attempt joint trajectory optimisation. All results are controller-level predictions under ideal command tracking; finite-radius inertial accelerations, fluid motion, sample geometry, and biological response are not modelled. The scope of this study is the set of mechanically realisable controller commands within the hardware speed band [ω_min, ω_max] and their gravity-vector directional-distribution metrics; the biological consequences of these metrics are left as future work.

**Keywords:** simulated microgravity, two-axis clinostat, gravity-vector latitude-band uniformity, Fibonacci-derived latitude schedule, bias-complementary control, taSMG settling time.

---

## Introduction

Simulated microgravity is widely used in cell biology, developmental biology, tissue engineering, and space-medicine research as a ground-based approximation to orbital microgravity [1–3]. Two-axis clinostats approximate this condition by continuously reorienting a sample so that the time-averaged gravitational acceleration vector approaches zero [4–7]. The quality of the approximation depends on at least three distinct properties: (i) avoidance of localised polar over-concentration, (ii) area-corrected latitude-band uniformity of gravity-vector directions, and (iii) the settling time at which the time-averaged simulated microgravity (taSMG) magnitude remains below the conventional 10⁻³ G threshold [1,8]. These three objectives have so far been treated only loosely as a single problem.

Pole over-concentration is a particularly consequential failure mode of the directional distribution. When the gravity vector spends a disproportionate fraction of time near the rotation-axis poles, the sample experiences a sustained quasi-axial force rather than a truly isotropic stimulus. Directional biases of this kind have been discussed as possible confounds for gravisensitive processes such as cytoskeletal reorganisation [9–10], cell polarity [11], and mechanosensitive gene expression [12]. We invoke these only to motivate why a uniform directional distribution is desirable; the present study is confined to what a two-axis clinostat can mechanically realise at the command level, and the magnitude at which these metrics become biologically consequential is deferred to future experimental work.

Kim et al. (2026) [8] established a useful quantitative framework, including the relative pole concentration index I(θ₀) and the latitude-band density index D[θ₁, θ₂], and compared six open-loop control strategies. Their best strategy — the reciprocal sinusoidal law ω₁(θ) = min(ω_min/|cos θ|, ω_max) — yields I(5°) = 4.50 at speed ratio r = ω_max/ω_min = 5: a substantial improvement over constant-speed rotation (I(5°) > 14) but still 4.5-fold above ideal at the poles. Two questions remained open: why the reciprocal sinusoidal law, designed specifically to weight latitudes by their spherical area element, still fails to achieve I = 1; and whether a controller-level modification, assuming ideal tracking, can drive I(5°) closer to unity without specialised hardware such as a random positioning machine (RPM) [13–18].

Here we address both questions and extend the analysis to a third objective — area-corrected latitude-band uniformity beyond the pole cap — that emerges naturally once the pole-cap problem is nearly solved. Our independent simulation reproduces Kim et al.'s reported reciprocal sinusoidal values to within 2% (Supplementary Table 1) and provides the analytical model used throughout this work.

**Three contributions.** (1) Within the present ideal-actuator framework, we show analytically that motor speed saturation at ω_max accounts for pole over-concentration in the reciprocal sinusoidal strategy, and derive a closed-form expression for I(θ₀) as a function of speed ratio. (2) We introduce an adaptive bias-complementary blend that exploits the structurally opposite-sign bias of the Halton quasi-random strategy (I(5°) = 0.034) through time-interleaving. The blend partially cancels the pole bias but has no robust operating point — the pole-cap index depends non-monotonically and sensitively on both the blending fraction and the switching period — so we treat it as a demonstration of bias complementarity rather than a recommended controller; the reproducible ratio-dependent lookup reaches I(5°) ≈ 0.87 at ratio 5. (3) We introduce a Fibonacci-derived latitude target-dwell schedule with continuous Motor 2 rotation that samples target latitudes from a spherical Fibonacci construction and obtains D_std = 0.087 and χ² = 2,697, an order-of-magnitude improvement in area-corrected latitude-band metrics over both the reciprocal sinusoidal baseline and the adaptive blend.

Our central conceptual finding is that these three objectives — pole-cap uniformity, area-corrected latitude-band uniformity, and rapid taSMG convergence — do not reduce to a single scalar, but they are not mutually independent either. The two spatial metrics are strongly correlated: the Fibonacci-derived schedule attains near-ideal pole-cap (I(5°) = 1.174) and latitude-band (D_std = 0.087) values simultaneously, so the sharp trade-off is not between the two spatial axes but between spatial directional uniformity as a whole and rapid taSMG convergence. Each tested strategy still favours one aspect: bias-complementary blending targets the pole-cap error (though we find no robust operating point for it), Fibonacci-derived latitude-dwell control minimises latitude-band non-uniformity, and Motor 2 co-modulation accelerates taSMG convergence. None of the hand-designed controllers tested here — including sequential hybrid combinations — reconciles spatial uniformity with fast taSMG convergence; we emphasise that we did not attempt joint trajectory optimisation, so this is a limitation of the tested strategy family and not a proof of fundamental incompatibility. We therefore reframe clinostat command design as a multi-objective optimisation problem and provide quantitative selection guidance for experimenters.

---

## Results

### Validation of the simulation engine

Our simulation reproduces Kim et al.'s [8] reported reciprocal sinusoidal values to within 2% across all strategies and latitude bands. Reference points: I(5°) = 4.497 (Kim et al.: 4.50), D[80°–90°] = 2.253 (2.21), D[0°–10°] = 0.979 (0.97), constant-strategy I(5°) = 14.601 (~14.6), and smooth saturation I(5°) = 3.309 (~3.3). The closed-form analytical model independently predicts I(5°) = 4.496 at ratio 5, within 0.02% of simulation. Detailed comparisons appear in Supplementary Table 1.

### Speed saturation explains reciprocal-sinusoidal pole over-concentration

The reciprocal sinusoidal law is designed so that, in the absence of a speed limit, dwell time follows the spherical area element |cos θ|, yielding I = 1 in the ideal limit. Hardware imposes a maximum motor speed ω_max, which creates a saturation zone of angular width 90° − arccos(ω_min/ω_max) around each pole. Within the saturation zone, the motor moves at the constant ceiling speed rather than the arbitrarily large speed the ideal law would require, accumulating finite time in a region of vanishing spherical area.

Solving the time-domain probability density p(θ) ∝ 1/ω₁(θ) yields a closed-form expression for I(θ₀) (Methods, Eq. 6–7) which, at ratio 5, predicts I(5°) = 4.496 and matches simulation within 3% across the range where the closed form is valid (for θ₀ = 5° this requires r ≲ 11.5; Methods). Outside this range the simulation values in Fig. 1 and Table 1 are used directly and the closed form is not applied. At ratio 5 the motor spends approximately 1.71% of its time within the 5° polar cap, while the spherical area fraction is only 0.38%, giving I(5°) = 0.0171/0.0038 ≈ 4.50. Within this ideal-actuator model, the formula indicates that speed saturation accounts for the pole over-concentration of this strategy.

![Figure 1](figures/Fig1_saturation_integrated.png)

### Complementary biases motivate time-interleaving

Plotting I(θ₀) over a range of cap angles 5° ≤ θ₀ ≤ 15° at ratio 5 (Fig. 2a) reveals a striking pattern. The reciprocal sinusoidal strategy yields I(5°) = 4.497 (polar excess), the smooth saturation strategy I(5°) = 3.309, and the Halton quasi-random strategy [19] I(5°) = 0.034 — a polar deficit by more than an order of magnitude below unity.

The Halton deficit arises by an inverse mechanism: target latitudes are drawn from a low-discrepancy approximation to the spherically uniform distribution, but the minimum motor speed ω_min imposes a floor on the traversal speed. Near the equator (cos θ ≈ 1) the motor approaches targets slowly at ω_min and accumulates more time than the spherical area warrants. Near the poles (cos θ ≈ 0) the motor sweeps quickly at ω_max through polar targets. The result is equatorial over-representation and polar under-representation — the structural sign-opposite of the reciprocal sinusoidal pattern. The same hardware bandwidth limitation [ω_min, ω_max] therefore creates opposite-sign biases at opposite angular extremes.

![Figure 2](figures/Fig2_complementary_integrated.png)

### Bias-complementary blending: partial pole-cap cancellation without a robust optimum

We exploit this complementarity by time-interleaving: in each switching period of length T_switch = 30 s, the controller spends α · T_switch seconds in Halton mode and (1 − α) · T_switch seconds in reciprocal sinusoidal mode. In the large-M limit (M = T/T_switch ≫ 1) the blended pole-cap index is approximately

I_blend(α) = α · I_H + (1 − α) · I_R,

so setting I_blend = 1 yields the stationary-mixture optimum estimate α_opt = (I_R − 1)/(I_R − I_H). At ratio 5 this gives α_opt = (4.497 − 1)/(4.497 − 0.034) = 0.783. The stationary-mixture formula is only a rough guide, because the actual I(5°)(α) curve is non-monotonic and steep (Fig. 2b). A fine grid does contain a point — α = 0.778 with T_switch = 30 s — at which I(5°) = 0.994, but this is a narrow coincidence rather than a usable set point: moving α by 0.005 to 0.783 changes I(5°) to 0.69, and holding α = 0.778 while changing T_switch to 10 or 60 s changes I(5°) to 0.10 or 2.33 (Methods). A coarser, reproducible grid instead selects α = 0.86, giving I(5°) = 0.87 (Table 1), which is the value recorded in the deposited regression data. We therefore report α = 0.86, I(5°) = 0.87 as the robust ratio-5 lookup value and treat the near-unity point only as an illustration of how close bias cancellation can come in principle.

### Adaptive α is required across the speed-ratio range

The optimal α depends on speed ratio because the magnitude of each component bias changes with ω_max. We therefore swept all 11 tested ratios (1–40) and compared four strategies (Fig. 3). A fixed blending fraction (α = 0.784) fails severely at ratios ≥ 10: it produces I(5°) = 2.24 at ratio 10 and I(5°) = 1.43 at ratio 40, because the reciprocal sinusoidal component is already near-ideal and excess Halton admixture re-introduces equatorial over-density. The empirical adaptive lookup keeps I(5°) within ±6% of unity (0.95–1.06) for ratios ≥ 7; at ratio 5 the robust lookup value is 0.87, because the blend has no stable near-unity operating point there (previous section). These lookup values are themselves fine-grid points and should be regarded as indicative rather than precisely reproducible set points.

![Figure 3](figures/Fig3_ratio_sweep_integrated.png)

A Hill regression provides a continuous interpolant for ratios not explicitly tested:

α(r) = 0.867 / (1 + (r/45.0)^1.26),  R² = 0.909  (Eq. 1)

The empirical lookup (Table 1) is preferred when available; the Hill formula is intended for initialisation at untested ratios.

**Table 1.** Empirical and theoretical blending fractions and achieved I(5°) per motor speed ratio. The last column gives the absolute distance from the ideal value 1.

| ω_max/ω_min | α_emp | α_theor | I(5°) blend | I(5°) recip | I(5°) Halton | \|I(5°) − 1\| |
|---:|---:|---:|---:|---:|---:|---:|
| 1  | 0.86  | 0.932 | 0.011 | 14.587 | 0.011 | 0.989 |
| 2  | 0.84  | 0.904 | 0.722 | 10.160 | 0.025 | 0.278 |
| 3  | 0.79  | 0.864 | 0.941 |  7.241 | 0.017 | 0.059 |
| 4  | 0.90  | 0.825 | 0.666 |  5.558 | 0.034 | 0.334 |
| 5  | 0.86  | 0.784 | 0.870 |  4.497 | 0.034 | 0.130 |
| 7  | 0.75  | 0.699 | 1.060 |  3.240 | 0.035 | 0.060 |
| 10 | 0.70  | 0.560 | 0.971 |  2.221 | 0.041 | 0.029 |
| 15 | 0.74  | 0.378 | 0.947 |  1.581 | 0.045 | 0.053 |
| 20 | 0.65  | 0.260 | 0.977 |  1.332 | 0.053 | 0.023 |
| 30 | 0.51  | 0.163 | 1.015 |  1.183 | 0.065 | 0.015 |
| 40 | 0.48  | 0.054 | 0.996 |  1.053 | 0.075 | 0.004 |

### Pole-cap optimisation does not solve latitude-band uniformity

Because I(5°) captures only the polar cap, we evaluated three broader uniformity statistics — the band-density standard deviation D_std, normalised Shannon entropy H_norm, and chi-squared discrepancy score χ² — over nine 10°-wide latitude bands (Methods). At ratio 5, T = 2 h, we evaluate the blend at its fine-grid best-case pole-cap point (α = 0.778, I(5°) = 0.994); even there it leaves D[0°–10°] = 1.532, D_std = 0.385, and χ² = 100,348. The pole bias is largely cancelled (D[80°–90°] = 0.550 versus 2.253 for reciprocal sinusoidal), but a substantial equatorial excess persists, inherited from the Halton component. Minimising a single scalar (I(5°)) therefore does not enforce latitude-band uniformity at intermediate or equatorial latitudes — a structural limitation of any local convex-combination scheme.

This observation motivated a different design principle: rather than cancelling local biases, prescribe target latitudes that are themselves near-uniformly distributed on the sphere by construction.

### Fibonacci-derived latitude dwell reduces latitude-band non-uniformity by an order of magnitude

The Fibonacci-derived latitude schedule [20] places N near-uniformly distributed points on the unit sphere using the golden-angle spiral

z_i = 1 − 2i/(N − 1),  lat_i = arcsin(z_i),  lon_i = (2π/φ²) · i,

where φ = (1 + √5)/2. The construction has low spherical discrepancy [20–23] and, because the inverse cumulative distribution z = sin(lat) encodes the spherical area element, produces target-latitude counts per unit angle proportional to |cos(lat)|.

The implemented controller is not point-to-point spherical tracking. It uses only the Fibonacci-derived latitude as the Motor 1 target; longitude is not explicitly targeted and is instead sampled by continuous Motor 2 rotation during dwell. The generated longitudes are used only to define antipodal ordering and for visualisation. We tested three orthogonal design choices (Methods): (i) ordering — antipodal pairing (alternate visits between widely separated latitudes) versus latitude sweep (sequential traversal from pole to pole); (ii) dwell weighting — equal dwell per latitude target versus area-weighted dwell T_dwell ∝ |cos(lat)|; (iii) lattice density — N ∈ {300, 500, 1000} with dwell time chosen so that completed cycles fit within T = 2 h.

The best configuration, **N = 500, equal dwell of 5 s per point, antipodal ordering**, attained:

- I(5°) = 1.174 (within 18% of ideal),
- D[0°–10°] = 0.995, D[80°–90°] = 0.886 (every band within ±13% of D = 1),
- D_std = 0.087, H_norm = 0.941, χ² = 2,697.

Compared with the reciprocal sinusoidal baseline, this is a 4.6-fold reduction in D_std (0.400 → 0.087) and a 6.5-fold reduction in χ² (17,437 → 2,697). Compared with the adaptive blend, the Fibonacci-derived strategy is somewhat less precise at the 5° pole cap (1.174 vs the blend's non-robust fine-grid best case of 0.994; the blend's reproducible value is 0.87) but far more uniform across latitude bands (χ² 2,697 vs 100,348 — a 37-fold improvement) and, unlike the blend, does so at a robust, deterministic operating point. It is the best area-corrected latitude-band uniformity among the strategies tested here.

**Table 2.** Latitude-band uniformity metrics at ratio 5, T = 2 h. The Fibonacci-500 row is the best latitude-band strategy. The adaptive blend is shown at its fine-grid best-case pole-cap point (α = 0.778, I(5°) = 0.994); this point is non-robust (Results, Methods), and the robust ratio-5 lookup value is I(5°) = 0.87 (Table 1).

| Strategy | I(5°) | D[80°–90°] | D[0°–10°] | D_std | H_norm | χ² |
|---|---:|---:|---:|---:|---:|---:|
| Constant | 14.601 | 7.314 | 0.640 | 2.030 | 1.000 | 566,425 |
| Reciprocal sinusoidal | 4.497 | 2.253 | 0.979 | 0.400 | 0.951 | 17,437 |
| Smooth saturation | 3.309 | 1.847 | 0.724 | 0.482 | 0.976 | 96,867 |
| Halton quasi-random | 0.034 | 0.084 | 1.600 | 0.489 | 0.819 | 133,103 |
| Adaptive blend (α = 0.778, fine-grid best-case pole cap; non-robust) | 0.994 | 0.550 | 1.532 | 0.385 | 0.846 | 100,348 |
| Motor 2 co-modulation | 4.497 | 2.253 | 0.979 | 0.400 | 0.951 | 17,437 |
| **Fib-500 latitude-dwell antipodal, equal dwell** | 1.174 | 0.886 | 0.995 | **0.087** | 0.941 | **2,697** |
| Fib-1000 latitude-dwell antipodal, equal dwell | 0.822 | 0.518 | 1.250 | 0.261 | 0.888 | 34,181 |
| Ideal uniform (Monte Carlo) | 1.006 | 1.000 | 1.000 | 0.003 | 0.936 | 4 |

### Configuration sensitivity of the Fibonacci-derived strategy

Within the Fibonacci family, the choice of N, dwell time, ordering, and weighting strongly affects performance (Table 3). Three robust observations emerge.

(1) **Antipodal ordering dominates latitude-sweep ordering.** At N = 500, equal dwell, χ² = 2,697 (antipodal) versus 17,730 (lat-sweep). Antipodal pairing forces Motor 1 to alternate between widely separated latitudes, which more uniformly fills latitude bands within a partial cycle. Lat-sweep traversal, by contrast, accumulates pole bias if a cycle is not completed.

(2) **Equal dwell dominates area-weighted dwell, counter-intuitively.** At N = 500 antipodal, χ² = 2,697 (equal) versus 36,431 (area-weighted). The Fibonacci-derived latitude schedule already places fewer points per unit angle near the poles by construction (point count per unit lat ∝ |cos(lat)|), so the lattice itself encodes the area weighting. Adding explicit dwell-time weighting double-compensates and over-concentrates dwell time at the equator. Equal dwell per point is therefore the structurally correct choice.

(3) **An intermediate N is optimal for fixed T.** At N = 300, the lattice is too coarse and I(5°) = 1.831. At N = 1000, the 2 h simulation completes only a single lattice cycle and partial-cycle bias inflates D_std to 0.261. The N = 500, 5 s configuration completes two full cycles and balances angular resolution against cycle completion. The optimum is therefore specific to T and r and should be re-tuned for other operating regimes (Limitations).

**Table 3.** Fibonacci configuration sweep at ratio 5, T = 2 h. Bold row is the recommended configuration.

| Configuration (N, T_dwell, ordering, weighting) | I(5°) | D_std | χ² | Cycles in 2 h |
|---|---:|---:|---:|---:|
| N = 300, 8 s, antipodal, equal | 1.831 | 0.119 | 9,530 | 2 |
| N = 300, 8 s, antipodal, area-weighted | 0.188 | 0.395 | 72,232 | 2 |
| **N = 500, 5 s, antipodal, equal** | **1.174** | **0.087** | **2,697** | **2** |
| N = 500, 5 s, antipodal, area-weighted | 0.188 | 0.329 | 36,431 | 2 |
| N = 500, 5 s, lat-sweep, equal | 0.391 | 0.247 | 17,730 | 1 |
| N = 500, 5 s, antipodal, equal + Motor 2 co-mod | 1.174 | 0.087 | 2,697 | 2 |
| N = 1000, 3 s, antipodal, equal | 0.822 | 0.261 | 34,181 | 1 |
| N = 1000, 3 s, antipodal, area-weighted | 0.184 | 0.460 | 110,824 | 1 |

### Latitude-band profiles and the Pareto front

Plotting D[θ₁, θ₂] band-by-band (Fig. 4) makes the redistribution pattern explicit. The reciprocal sinusoidal strategy rises sharply at 80°–90° to D = 2.253. The adaptive blend suppresses this pole spike to D = 0.550 but inflates the equator to D = 1.532. The Fibonacci-500 latitude-dwell antipodal strategy keeps every band within 0.886 ≤ D ≤ 1.196, including D[0°–10°] = 0.995 and D[80°–90°] = 0.886.

![Figure 4](figures/Fig4_density_bands_integrated.png)

In a |I(5°) − 1| versus D_std Pareto comparison (Fig. 5), the adaptive blend and Fib-500 latitude-dwell antipodal occupy distinct, complementary positions: the blend at the lower bound of pole-cap error, the Fibonacci-derived strategy at the lower bound of D_std. No tested point dominates both. Increasing N beyond 500 worsens the 2 h result because the simulation completes too few full lattice cycles; decreasing N below 500 worsens both metrics by coarsening the lattice.

![Figure 5](figures/Fig5_pareto_fibonacci_integrated.png)

### taSMG convergence remains a separate, partially orthogonal objective

Motor 2 co-modulation [Eq. 11] reduces taSMG settling time from 6.01 ± 0.10 h (reciprocal sinusoidal baseline, N = 10 ω₂ jitter seeds) to 4.15 ± 0.00 h (deterministic) — a 31% reduction (Fig. 6). However, because co-modulation adjusts only Motor 2 speed as a function of the Motor 1 angle, it does not change the Motor 1 latitude distribution and therefore leaves I(5°) = 4.497, D[80°–90°] = 2.253 unchanged. The strategy is purely temporal; it accelerates pairwise cancellation along an existing trajectory.

By contrast, both the adaptive blend and the Fibonacci-500 latitude-dwell strategy fail to converge taSMG within the 8 h simulation window: the blend's |g̅(t)| oscillates near 6.5 × 10⁻² G, and the Fibonacci-derived strategy's |g̅(t)| oscillates between approximately 30–60 mG. Sequential hybridisation — running adaptive blend first then switching to co-modulation — fails to converge in all four tested configurations (Section "Hybrid strategy: a negative result"). Adding Motor 2 co-modulation to the Fibonacci-500 latitude-dwell control law (Table 3, last Fib-500 + M2-comod row) leaves both spatial metrics and taSMG outcome unchanged: the Motor 1 trajectory itself, not the Motor 2 modulation, is the bottleneck for convergence under these strategies.

![Figure 6](figures/Fig6_tasmg_integrated.png)

**Table 4.** taSMG convergence comparison.

| Strategy | taSMG time | std (h) | Δ vs Reciprocal |
|---|:---:|:---:|:---:|
| Constant | 1.13 h | 0.00 | — |
| Reciprocal sinusoidal | 6.01 h | 0.10 | — |
| **Motor 2 co-modulation** | **4.15 h** | **0.00** | **−31%** |
| Halton quasi-random | 5.96 h | — | −0.8% |
| Adaptive blend | > 8 h | — | right-censored at 8 h |
| Fib-500 latitude-dwell antipodal, equal dwell | > 8 h | — | right-censored at 8 h |
| Fib-500 latitude-dwell antipodal + Motor 2 co-mod | > 8 h | — | right-censored at 8 h |
| Fib-300 latitude-dwell antipodal, area-weighted | 7.58 h | 0.33 | worse |

### Hybrid strategy: a negative result

We evaluated four sequential hybrid configurations intended to combine the blend's pole-cap advantage with co-modulation's taSMG advantage by running the adaptive blend for an initial period before switching to Motor 2 co-modulation for the remainder. None achieved taSMG convergence within either an 8 h or a 24 h window; all also degraded the pole-cap index because the co-modulation phase reintroduces reciprocal sinusoidal saturation behaviour.

| Configuration | I(5°) | taSMG |
|---|---:|---:|
| Blend 2 h → co-mod 6 h (total 8 h) | 3.62 | right-censored |
| Blend 4 h → co-mod 4 h (total 8 h) | 2.71 | right-censored |
| Blend 2 h → co-mod 22 h (total 24 h) | 4.20 | right-censored |
| Blend 4 h → co-mod 20 h (total 24 h) | 3.90 | right-censored |
| Pure Motor 2 co-mod (8 h) | 4.50 | 4.15 h |
| Pure adaptive blend (24 h) | 0.94 | barely at limit |

The mechanism is straightforward. During the blend phase, the gravity vector accumulates a residual time-average of approximately 50–80 mG in a direction set by the aperiodic switching sequence. When co-modulation begins it must first cancel this residual before reaching the 10⁻³ G threshold; starting from near-zero residual, co-modulation converges in 4.15 h, but starting from 50–80 mG it requires considerably longer than 8 h.

### Three-dimensional visualisation

Gravity-vector endpoint plots on the unit sphere (Fig. 7) confirm the quantitative metrics visually. The constant strategy shows pronounced dark polar clusters; reciprocal sinusoidal retains visible polar hot spots; Halton presents near-uniform coverage with a slight equatorial excess; the adaptive blend appears markedly more homogeneous at the poles but retains a faint equatorial concentration; the Fibonacci-500 latitude-dwell antipodal point cloud is the most globally homogeneous of the tested strategies, with a faintly visible spiral residual reflecting the lattice geometry rather than a directional bias.

![Figure 7](figures/Fig7_sphere_integrated.png)

---

## Discussion

### Spatial uniformity versus taSMG convergence: the operative trade-off

The principal conceptual finding of this work is that three mechanisms address three metrics, but the metrics are not equally independent. The two spatial metrics — pole-cap error and latitude-band non-uniformity — are strongly correlated: the Fibonacci-derived schedule reaches near-ideal values on both at once (I(5°) = 1.174, D_std = 0.087) and nearly dominates the adaptive blend across the whole spatial space, failing to beat it only on the last ~18% of pole-cap error. The genuinely orthogonal tension is therefore between spatial directional uniformity and rapid taSMG convergence. None of the hand-designed controllers tested here optimises both of these at once:

| Axis | Best tested strategy | Achieved value | Mechanism |
|---|---|---:|---|
| Pole-cap precision (\|I(5°) − 1\|) | Adaptive blend (fine-grid best case; non-robust) | 0.006 best case / 0.13 robust lookup | Bias cancellation by time-interleaving |
| Area-corrected latitude-band uniformity (D_std) | Fib-500 latitude-dwell antipodal, 5 s dwell | 0.087 | Fibonacci-derived latitude scheduling with continuous azimuth sampling |
| taSMG settling time | Motor 2 co-modulation | 4.15 h | Phase-coherent pairwise cancellation |

Reciprocal-sinusoidal speed saturation explains the polar concentration; Halton blending cancels that bias locally; Fibonacci-derived latitude-dwell control enforces latitude-band coverage by construction; Motor 2 co-modulation accelerates temporal cancellation without improving spatial coverage. This reframes clinostat command design, under the present ideal-tracking model, as a multi-objective problem rather than a search for a universally best open-loop law. We stress that the incompatibility we observe is empirical and specific to the strategy family tested: we did not pose spatial uniformity and taSMG convergence as a single joint objective (e.g. via model-predictive control or trajectory-shaped Motor 2 modulation locked to the visit sequence), and such joint optimisation could in principle reconcile the two.

### Why the Fibonacci-derived latitude schedule succeeds where blending fails

The bias-complementary blend optimises a single scalar (I(5°)) over a convex combination of two strategies whose biases happen to cancel at the poles. There is no mechanism in this scheme to enforce uniformity at intermediate or equatorial latitudes; the residual equatorial excess of the Halton component is partially absorbed but not eliminated. The Fibonacci latitude schedule, in contrast, prescribes target latitudes whose distribution on the sphere is itself near-uniform. Combined with antipodal ordering — which forces Motor 1 to alternate between widely separated latitudes — and continuous Motor 2 rotation during dwell, the strategy directly imposes uniformity at every latitude band rather than achieving it as a by-product of pole-cap optimisation. The result is D_std = 0.087 versus D_std = 0.385 for the blend, making it the best area-corrected latitude-band result among the tested strategies while still distinguishable from an ideal Monte Carlo reference. We note, however, that the effective ingredients of this strategy are (i) a target-latitude density proportional to |cos(lat)|, (ii) antipodal visit ordering, and (iii) completion of enough full cycles within the experiment — not the golden-angle azimuth itself, which is discarded because Motor 2 samples azimuth freely. Because the reciprocal sinusoidal law nominally targets the same |cos θ| weighting yet performs far worse, the improvement is attributable to the ordering and discretisation rather than to the spiral per se. We did not run the controlled comparison that would isolate the golden-angle construction from any other latitude set with density ∝ |cos(lat)| and antipodal ordering; that comparison is required to establish how much of the gain is specific to the Fibonacci lattice, and we flag it as a needed follow-up.

### Why neither blend nor Fibonacci converges in taSMG

The same property that gives the Fibonacci-derived strategy its latitude-band uniformity prevents fast taSMG convergence. Rapid taSMG convergence requires the gravity-vector trajectory to revisit antipodally paired directions in tight phase coherence so that contributions cancel pairwise on a short timescale; this is what the deterministic, periodic reciprocal sinusoidal trajectory provides, and what Motor 2 co-modulation accelerates. The Fibonacci spiral visits target latitudes in a sequence whose successive gravity vectors, although globally uniform, are not phase-locked: the cycle time at N = 500, 5 s/dwell is 2,500 s ≈ 42 min, and within each cycle the pairwise antipodal differences accumulate before being cancelled. Adding Motor 2 co-modulation cannot rescue this because the bottleneck is the aperiodic Motor 1 trajectory itself.

The bias-complementary blend fails for an analogous reason: each mode switch resets the deterministic phase structure that would otherwise drive the time-average to zero. The tension between spatial uniformity and taSMG convergence observed here is therefore not an artefact of a coding detail; within the tested strategy family it reflects a genuine conflict between aperiodic spatial coverage and periodic temporal cancellation. We caution, however, that this is an empirical observation over the specific controllers we simulated, not a proof: a controller that jointly enforces quasi-uniform spatial coverage and short-timescale antipodal phase coherence is not excluded by our results, and constructing one is the central open problem we identify.

### Comparison with random positioning machines

Random positioning machines [13,15–18] randomise both axes continuously on dedicated hardware with independent encoders, closed-loop firmware, and specialised mechanics [24]. Our results should not be interpreted as demonstrating RPM equivalence. The adaptive blend can touch a pole-cap index numerically comparable to values reported for some random-positioning approaches (I(5°) = 0.994) only at an isolated, non-robust fine-grid point; its reproducible ratio-5 value is I(5°) ≈ 0.87, and the Fibonacci-derived latitude schedule improves area-corrected latitude-band metrics among the strategies tested here. However, the persistent gap is taSMG settling and physical fidelity: neither the adaptive blend nor the Fibonacci-500 latitude-dwell strategy settles below 10⁻³ G within 8 h, and this simulation does not include finite-radius inertial accelerations, fluid motion, or hardware tracking error. The appropriate conclusion is therefore narrower: controller-level strategies can improve selected directional-distribution metrics on a simpler two-axis platform, but they do not establish overall RPM-level microgravity fidelity.

### Single-metric pitfalls

The constant-speed strategy achieves H_norm = 1.000 — an apparently excellent entropy score — yet has D_std = 2.030 and χ² = 566,425, reflecting severe area-mismatched non-uniformity. Entropy measures how evenly the simulation steps are spread across bands without weighting by band area, so it can be misleading when used alone. We therefore report D_std and χ² as the primary global-uniformity metrics throughout, and recommend that future studies report multiple metrics rather than a single scalar score.

A subtle point worth stating explicitly: the adaptive blend has the lowest D_std among the conventional strategies (0.385) yet a higher χ² than the reciprocal sinusoidal baseline (100,348 vs 17,437). The reason is that χ² is dominated by the largest single deviation. The reciprocal sinusoidal strategy has nearly perfect D values (0.98–0.99) for eight bands and a single large outlier at the pole (D = 2.25); the blend redistributes deviation across bands so that no single band is extreme but several are simultaneously off-unit. χ² penalises this redistribution. The Fibonacci-500 latitude-dwell antipodal strategy is the first tested strategy that is simultaneously uniform across all bands.

### Practical strategy selection

The choice depends on the experimenter's primary objective. Where pole-cap uniformity is paramount in long experiments (≥ 8 h), the adaptive blend is the relevant tool, subject to the important caveat that it has no robust near-unity operating point (Results, Methods) and in practice reaches only I(5°) ≈ 0.87 at ratio 5. Where area-corrected latitude-band direction uniformity is required (e.g., experiments sensitive to sustained intermediate-latitude bias), the Fibonacci-500 latitude-dwell antipodal strategy is recommended. Where short-experiment taSMG convergence is the primary requirement, Motor 2 co-modulation remains the fastest of the tested strategies. Among the hand-designed controller-level strategies tested under ideal tracking, none meets all three objectives simultaneously; whether a jointly optimised controller can is an open question.

| Experiment priority | Recommended strategy | I(5°) | D_std | taSMG |
|---|---|:---:|:---:|:---:|
| Pole-cap precision in long experiments | Adaptive blend (non-robust; see caveats) | 0.87 at r = 5; 0.95–1.06 for r ≥ 7 | 0.385 | > 8 h |
| Latitude-band direction uniformity in long experiments | Fib-500 latitude-dwell antipodal | 1.174 | 0.087 | > 8 h |
| Fast taSMG convergence | Motor 2 co-modulation | 4.50 | 0.400 | 4.15 h |
| All three simultaneously | Not achieved by tested strategies; joint optimisation untested (open problem) | — | — | — |

### Limitations

**Ideal-actuator and physical-environment limitations.** All results are derived from a simulation in which motors track commanded angular velocities instantaneously and without inertia. The model treats gravity-vector orientation only; it does not quantify finite-radius centrifugal or Euler accelerations, sample-holder geometry, fluid shear, sloshing, boundary layers, bubbles, or sedimentation. Real stepper or servo motors have finite acceleration limits, torque ripple, and tracking error. The worst-case angular jerk at mode transitions in the bias-complementary blend is approximately 40 rad/s², within typical laboratory-grade specifications [5,24] but warranting experimental validation before biological deployment. The Fibonacci target-dwell strategy additionally imposes a discrete velocity change on Motor 1 of magnitude up to ω_max ≈ 0.5 rad/s at every transit-to-dwell transition, occurring up to N = 500 times per cycle (every ~5 s). Although each individual transition is within hardware tolerance, cumulative mechanical fatigue or audible vibration over multi-hour experiments warrants investigation; trapezoidal-velocity profiles or sweep-mode Fibonacci variants are natural next steps.

**Cycle-completion sensitivity of the Fibonacci-derived latitude schedule.** The latitude-band uniformity of the Fibonacci-derived latitude schedule depends on completing a sufficient number of full target-latitude cycles within the experiment duration. At N = 500, 5 s dwell, ratio 5, T = 2 h, two full cycles complete; at N = 1000 only a partial cycle completes within the same window, and D_std rises to 0.261. Experiments shorter than approximately 1.5 × N × T_dwell may not realise the latitude-band uniformity reported here. We therefore recommend N = 300–500 for experiments of 2–8 h duration and propose deriving an analytical (N, T_dwell) optimum given (T_total, r) as future work.

**Single-metric caveat.** No single scalar metric fully captures gravity-vector uniformity on a sphere. I(5°) is sensitive to local pole concentration but blind to intermediate-latitude bias; D_std and χ² capture global variance but weight all bands equally. We therefore report all three metrics throughout.

**Biological validation is out of scope and left for future work.** This study is deliberately confined to mechanically realisable controller commands and their directional-distribution metrics. Whether reducing I(5°) from 4.50 to 0.99 or D_std from 0.40 to 0.09 produces any measurable biological effect is not addressed here. The natural follow-up is paired clinostat runs across strategies measuring gravisensitive endpoints such as cytoskeletal reorganisation [9–10], cell polarity [11], and mechanosensitive gene expression [12]; we identify this as future work rather than a claim of the present paper.

**Statistical reproducibility and discretisation note.** Metrics that depend solely on the deterministic Motor 1 trajectory — I(5°), D, D_std, H_norm, and χ² for all strategies considered here — are reproducible under the current deterministic latitude-band metric definitions across simulation runs (std = 0.000, N = 10 ω₂ seeds; Supplementary Note 2). This reproducibility does not imply statistical significance. Stochastic variability is reported only for taSMG settling times where ω₂ jitter introduces 1–2% standard deviation. Because consecutive simulation samples are temporally autocorrelated, χ² is used as a discretisation-dependent discrepancy score for comparisons under the same T and Δt, not as a formal hypothesis test.

**Generalisation to three-axis hardware.** The bias-complementary blending and Fibonacci-derived latitude-dwell strategies were developed and validated on the standard two-axis clinostat. The underlying principles — bias cancellation by time-interleaving and direct spherical discretisation by quasi-uniform target distribution — are architecturally portable to three-axis random positioning machines [13,16–18], but quantitative performance on three-axis hardware has not been simulated or tested.

**Why area-weighted dwell fails (counter-intuitively).** Area-weighting dwell time by |cos(lat)| degrades latitude-band uniformity rather than improving it (Table 3, e.g. D_std rises from 0.087 to 0.329 at N = 500 antipodal). The Fibonacci-derived latitude schedule already places fewer points per unit angle near the poles by construction, so the lattice itself encodes the area weighting; adding explicit dwell weighting double-compensates and over-concentrates dwell time at the equator. Equal dwell per Fibonacci point is therefore the structurally correct choice and we report it as the default.

**Hybrid strategy negative result is sequential-only.** Our negative hybrid result establishes only that *sequential* time-interleaving of the bias-complementary blend (or Fibonacci-derived latitude schedule) with Motor 2 co-modulation cannot simultaneously satisfy uniformity and rapid taSMG convergence. We did not test joint trajectory optimisation in which both objectives enter a single cost function (e.g. via convex programming, model-predictive control, or trajectory-shaped Motor 2 modulation locked to the Fibonacci visit sequence). Such joint optimisation is not ruled out by our results and is identified as the highest-priority future direction.

**Configuration sensitivity.** The Fibonacci-derived strategy's optimum at (N = 500, T_dwell = 5 s, antipodal, equal-dwell) is specific to ratio 5 and T = 2 h. We did not perform a full ratio sweep for the Fibonacci-derived strategy and recommend a configuration sweep for any new operating regime. Strategy-specific theoretical scaling laws relating optimal N and T_dwell to T_total and r remain open problems.

---

## Methods

### Simulation framework

The simulation follows the two-axis clinostat geometry of Kim et al. [8]. Motor 1 rotates about the inner axis at angular velocity ω₁(t) with cumulative angle θ(t); Motor 2 rotates about the outer axis at ω₂(t) with cumulative angle φ(t). The instantaneous gravity vector in the laboratory frame is (Kim et al., Eq. 11):

g(t) = G · (cos θ sin φ, −sin θ, −cos θ cos φ)  (Eq. 2)

The time-averaged gravity-vector magnitude is

‖g̅(T)‖ = ‖(1/T) ∫₀ᵀ g(t) dt‖.  (Eq. 3)

Simulations used Δt = 0.01 s, ω_min = 0.1 rad/s, base Motor 2 speed ω₂,base = 0.1 rad/s with ±2% uniform random jitter (to avoid integer-ratio resonance), initial condition θ(0) = φ(0) = 0, and speed ratio r = ω_max/ω_min = 5 unless otherwise stated. Pole-concentration analyses used T = 2 h; taSMG analyses used T = 8 h (or 24 h for the long hybrid case).

### Performance metrics

The relative pole concentration index follows Kim et al. [8]:

I(θ₀) = σ_pole / σ₀,  σ_pole = N_pole / A_pole,  A_pole = 4π(1 − cos θ₀),  σ₀ = N/(4π).  (Eq. 4)

We adopt θ₀ = 5° throughout, capturing the principal local (polar) failure mode of the directional distribution while staying within simulation resolution (angular step ≈ 0.29° at Δt = 0.01 s, ω_max = 0.5 rad/s).

The latitude-band density index is

D[θ₁, θ₂] = (N_{[θ₁,θ₂]} / N_total) / (A_{[θ₁,θ₂]} / 4π),  A_{[θ₁,θ₂]} = 4π · |sin θ₂ − sin θ₁|.  (Eq. 5)

D = 1 indicates ideal uniformity; D > 1 indicates over-concentration in the band.

D_std is the standard deviation of D over nine 10°-wide bands (both hemispheres folded). H_norm is the equal-band normalised Shannon entropy; because equal latitude bands have unequal spherical area, a spherical-uniform distribution need not yield H_norm = 1.  χ² compares observed band counts with area-weighted expected counts under the uniform spherical distribution (Methods, Eq. 15–17 below). The taSMG settling time T_smg is defined as the settling time after which ‖g̅(T)‖ < 10⁻³ G [1,8].

### Analytical pole-concentration model

For the reciprocal sinusoidal strategy ω₁(θ) = min(ω_min/|cos θ|, ω_max), the time-domain probability density is p(θ) ∝ 1/ω₁(θ). Solving for I(θ₀) gives

I(θ₀) = (4 θ₀ / ω_max) / [(1 − cos θ₀) · T_rev]  (Eq. 6)
T_rev = 4 [ sin θ_sat / ω_min + (π/2 − θ_sat) / ω_max ],  θ_sat = arccos(ω_min/ω_max).  (Eq. 7)

These expressions require the entire polar cap to lie inside the saturation zone, i.e. θ₀ < 90° − θ_sat = 90° − arccos(ω_min/ω_max). Because 90° − θ_sat shrinks as the speed ratio grows, this is an **upper** bound on r for a fixed cap, not a lower bound: for θ₀ = 5° it holds for r ≲ 11.5 (at r = 11.47, 90° − θ_sat = 5.0°), and we apply the closed form only in this regime. Within it the formula yields I(5°) = 4.496 at r = 5 (simulation: 4.497) and agrees with simulation to within 3%. The limit lim_{r→∞} I(θ₀) = 1 does not follow from Eq. 6–7 (which no longer hold once the cap leaves the saturation zone) but from the fact that the saturation-zone width 90° − θ_sat → 0 as r → ∞, so almost everywhere ω₁(θ) = ω_min/|cos θ| and the dwell density recovers the ideal area weighting p(θ) ∝ |cos θ|; this large-r behaviour is taken directly from simulation (Fig. 1, Table 1).

### Reference strategies

We implemented the six strategies of Kim et al. [8]:

| Strategy | ω₁(θ) control law |
|---|---|
| Constant | ω₁ = ω_max |
| Sinusoidal | ω₁ = ω_min + (ω_max − ω_min)(1 − \|cos θ\|) |
| Reciprocal sinusoidal | ω₁ = min(ω_min/\|cos θ\|, ω_max) |
| Uniform random | ω₁ ~ Uniform[ω_min, ω_max] |
| Smooth saturation | ω₁ = ω_max / (1 + (\|cos θ\|/x₀)^β),  x₀ = ω_min/ω_max |
| Geodesic | constant surface speed: ω₁² + (ω₂ cos θ)² = C² |

### Halton quasi-random strategy

The Halton sequence [19] with base 2 provides a low-discrepancy sequence h_n ∈ [0, 1). Motor 1 target latitudes are drawn via inverse-CDF mapping to the spherically uniform distribution:

θₙ^target = arccos(1 − 2 hₙ) − π/2.  (Eq. 9)

Motor 1 moves toward each target at proportional speed clipped to [ω_min, ω_max]:

ω₁(t) = min(|θ^target − θ(t)| / (2 Δt), ω_max).  (Eq. 10)

The motor advances to the next Halton target when |θ^target − θ(t)| < 0.01 rad (≈ 0.573°). Motor 2 runs at ω₂,base.

### Motor 2 co-modulation

Motor 2 speed is co-modulated with the Motor 1 angle:

ω₂(t) = max(ω₂,base · |cos θ(t)|, ω₂,min),  (Eq. 11)

with floor ω₂,min = 0.01 rad/s to prevent stalling at θ = ±90°. Motor 1 follows the reciprocal sinusoidal law. Because the law is fully deterministic given θ(t), taSMG settling time has zero variance across ω₂ jitter seeds. The angle-dependent ω₂(t) overrides the baseline ±2% jitter for the co-modulation runs.

### Bias-complementary blending

In each switching period of length T_switch, the controller spends α · T_switch seconds in Halton mode and (1 − α) · T_switch seconds in reciprocal sinusoidal mode. In the large-M limit (M = T/T_switch ≫ 1),

I_blend(α) = α · I_H + (1 − α) · I_R,  (Eq. 13)
α_opt = (I_R − 1) / (I_R − I_H).  (Eq. 14)

We used T_switch = 30 s. The pole-cap index is strongly sensitive to T_switch: sweeping T_switch ∈ {10, 30, 60, 120, 300} s at r = 5, α = 0.778 gives I(5°) = 0.10, 0.99, 2.33, 1.67, 1.88 respectively (a spread of 2.2), so the near-unity value at T_switch = 30 s is a specific coincidence, not a stable plateau. This sensitivity, together with the non-monotonic I(5°)(α) dependence (I(5°) = 2.02, 0.99, 0.69, 0.68, 0.82, 0.87, 0.58 at α = 0.75, 0.778, 0.783, 0.80, 0.85, 0.86, 0.90), is why we do not recommend the blend as a pole-cap controller and instead report the robust lookup value (I(5°) = 0.87 at r = 5, α = 0.86) in Table 1.

### Fibonacci-derived latitude target dwell

N lattice points on the unit sphere are generated by

z_i = 1 − 2i/(N − 1),  lat_i = arcsin(z_i),  lon_i = (2π / φ²) · i  with  φ = (1 + √5)/2.

The Fibonacci construction has near-uniform spherical spacing [20,22–23] and low-discrepancy properties [21,25–26], but the implemented controller uses only the latitude coordinate as the Motor 1 target. Longitude is not explicitly targeted; azimuth is sampled by continuous Motor 2 rotation during each dwell. (The implementation advances longitude by the equivalent reflected golden increment 2π·i/φ = 2π − (2π/φ²)·i per index; because longitude is discarded, the choice of golden-angle convention does not affect any reported metric.) Antipodal ordering pairs each unused lattice point with the point closest to its antipode, then uses the resulting latitude sequence. During transit, Motor 1 moves toward the next target latitude at proportional speed clipped to [ω_min, ω_max] using Eq. 10. During dwell, Motor 1 holds at the target latitude while Motor 2 continues rotating at ω₂,base. The default configuration is N = 500, T_dwell = 5 s, antipodal ordering, equal dwell per latitude target. We additionally evaluated N ∈ {300, 1000}, T_dwell ∈ {1.5, 3, 5, 8} s with two cycles per 2 h target where feasible, lat-sweep ordering, and area-weighted dwell T_dwell(lat_i) ∝ |cos(lat_i)| (Table 3). For the Fibonacci + Motor 2 co-modulation variant, ω₂(t) follows Eq. 11 throughout the experiment.

### Hybrid strategy

To test whether sequential combination could reconcile uniformity and taSMG, we ran the adaptive blend for an initial period T_blend then switched to Motor 2 co-modulation for the remainder. Four configurations at r = 5: blend 2 h then co-mod 6 h (total 8 h); blend 4 h then co-mod 4 h (total 8 h); blend 2 h then co-mod 22 h (total 24 h); blend 4 h then co-mod 20 h (total 24 h). I(5°) was evaluated over the full simulation duration; taSMG used the 10⁻³ G threshold.

### Latitude-band uniformity statistics

D_std is the standard deviation of {D[θ_i, θ_{i+1}]} over the nine bands:

D_std = std({D[θ_i, θ_{i+1}]}_{i=1..9}).  (Eq. 15)

Normalised Shannon entropy:

H_norm = −(1/log B) Σ_{i=1}^B p_i log p_i  with  B = 9,  p_i = N_i / N_total.  (Eq. 16)

Chi-squared discrepancy score:

χ² = Σ_{i=1}^B (N_i − E_i)² / E_i,  E_i = N_total · A_i / (4π).  (Eq. 17)

The Monte Carlo ideal yields χ² ≈ B − 1 = 8 and D_std ≈ 0.003 under the same sampling scheme. Two properties of this score must be kept in mind. First, because trajectory samples are autocorrelated, χ² is not interpreted as a formal p-value-based hypothesis test. Second, χ² scales linearly with the total sample count N_total = T/Δt: holding the distribution fixed and refining the sampling scales N_i and E_i together, so each term (N_i − E_i)²/E_i scales with N_total. The absolute magnitudes reported here (χ² of order 10³–10⁶ at T = 2 h, Δt = 0.01 s) are therefore not interpretable in isolation and are meaningful only as ratios between strategies evaluated at identical T and Δt. For this reason we treat the normalised, sample-size-independent metrics D_std and H_norm as the primary global-uniformity measures and report χ² only as a relative discrepancy score.

### Statistical reproducibility

Because Motor 2 carries ±2% jitter, metrics that depend on the Motor 2 trajectory (taSMG convergence) are stochastic. Metrics that depend solely on the deterministic Motor 1 latitude trajectory — I(5°), D, D_std, H_norm, and χ² for the reciprocal, Halton, blend, and Fibonacci-derived strategies under the current latitude-band definitions — are deterministic; we verified this with N = 10 independent ω₂ jitter seeds, obtaining std = 0.000 for all spatial metrics across all strategies. The α_opt = (I_R − 1)/(I_R − I_H) confidence interval is degenerate (CI width = 0) for the same reason. taSMG settling times are reported as mean ± standard deviation over the same N = 10 seeds. The reciprocal sinusoidal taSMG value quoted throughout (6.01 ± 0.10 h) is from `multi_seed_analysis.py`; auxiliary result files generated with different ω₂-seed sets and initial phases give values in the range 5.99–6.09 h, consistent with the reported seed variability.

### Software and reproducibility

Simulations are implemented in Python 3 using NumPy. Key files in the public repository: `clinostat_simulation_v2.py` (core simulation engine), `adaptive_alpha_sweep.py` (ratio sweep and α optimisation), `global_uniformity.py` (D_std, H_norm, χ²), `multi_seed_analysis.py` (N = 10 reproducibility), `hybrid_strategy.py` (sequential hybrid), `alpha_regression.py` (Hill model fitting), `fibonacci_lattice_strategy.py` and `fibonacci_lattice_v2.py` (Fibonacci-derived latitude control and configuration sweep), and `verify_all.py` (Kim et al. validation). Aggregate result files are deposited as `global_uniformity_results.json`, `multi_seed_results.json`, `hybrid_tasmg_results.json`, `alpha_regression_results.json`, `fibonacci_comparison_results.json`, and `fibonacci_v2_results.json`.

## Data Availability

All simulation output data supporting the findings of this study will be deposited at a public repository upon acceptance. Key result files: `global_uniformity_results.json`, `multi_seed_results.json`, `hybrid_tasmg_results.json`, `alpha_regression_results.json`, `fibonacci_comparison_results.json`, `fibonacci_v2_results.json`.

## Code Availability

All simulation code is implemented in Python 3 and will be deposited in a public repository upon acceptance.

---

## Conclusion

Within the ideal-actuator simulation framework used here, motor speed saturation accounts for pole over-concentration in the reciprocal sinusoidal clinostat strategy. The Halton quasi-random strategy has a structurally opposite bias, enabling partial cancellation by time-interleaving; but the blend has no robust operating point — the pole-cap index depends non-monotonically and sensitively on the blending fraction and switching period — reaching I(5°) ≈ 0.87 at ratio 5 in the reproducible lookup and I(5°) = 0.994 only at an isolated fine-grid point. Because even at its best-case pole cap the blend leaves a residual equatorial excess (D_std = 0.385, χ² = 100,348), we additionally introduce a Fibonacci-derived latitude target-dwell schedule that improves area-corrected latitude-band coverage; with N = 500 and 5 s dwell, it attains D_std = 0.087 and χ² = 2,697, a 6.5-fold improvement in latitude-band uniformity over reciprocal sinusoidal control and 37-fold over the adaptive blend. A separate Motor 2 co-modulation strategy reduces taSMG settling time by 31%, from 6.01 ± 0.10 h to 4.15 h. Because the two spatial metrics are concordant — the Fibonacci-derived schedule is near-ideal on both — the operative trade-off is between spatial directional uniformity and taSMG convergence: none of the hand-designed controllers tested here reconciles the two, and sequential hybridisation also fails. This incompatibility is empirical and specific to the strategy family tested; we did not attempt joint trajectory optimisation, which could in principle reconcile the objectives and which we identify as the highest-priority next step. We provide a quantitative selection guide for the strategies studied. All proposed strategies are controller-level command changes in an ideal-tracking model; experimental deployment requires validation of motor tracking, finite-radius inertial effects, fluid motion, and biological response.


---

## References

1. Wuest, S. L., Richard, S., Kopp, S., Grimm, D. & Egli, M. Simulated microgravity: critical review on the use of random positioning machines for mammalian cell culture. *BioMed Res. Int.* **2015**, 971474 (2015). https://doi.org/10.1155/2015/971474
2. Herranz, R. *et al.* Ground-based facilities for simulation of microgravity: organism-specific recommendations for their use, and recommended terminology. *Astrobiology* **13**, 1–17 (2013). https://doi.org/10.1089/ast.2012.0876
3. Claassen, D. E. & Spooner, B. S. Impact of altered gravity on aspects of cell biology. *Int. Rev. Cytol.* **156**, 301–373 (1994). https://doi.org/10.1016/S0074-7696(08)62257-3
4. Briegleb, W. Some qualitative and quantitative aspects of the fast-rotating clinostat as a research tool. *ASGSB Bull.* **5**, 23–30 (1992).
5. Eiermann, P. *et al.* Adaptation of a 2-D clinostat for simulated microgravity experiments with adherent cells. *Microgravity Sci. Technol.* **25**, 153–159 (2013). https://doi.org/10.1007/s12217-013-9341-1
6. Klaus, D. M. Clinostats and bioreactors. *Gravitational Space Biol. Bull.* **14**, 55–64 (2001).
7. Briegleb, W., Schatz, A. & Bromeis, B. How to recognize the graviresponse of biological systems. *Adv. Space Res.* **12**, 77–82 (1992).
8. Kim, Y. J., Park, S. & Kim, S. Comparison of clinostat control strategies to achieve simulated microgravity with uniform gravity vector distribution. *npj Microgravity* (2026). https://doi.org/10.1038/s41526-026-00570-8
9. Hughes-Fulford, M. Function of the cytoskeleton in gravisensing during spaceflight. *Adv. Space Res.* **32**, 1585–1593 (2003). https://doi.org/10.1016/S0273-1177(03)90399-1
10. Vorselen, D. *et al.* The role of the cytoskeleton in sensing changes in gravity by nonspecialized cells. *FASEB J.* **28**, 536–547 (2014). https://doi.org/10.1096/fj.13-236356
11. Infanger, M. *et al.* Simulated weightlessness changes the cytoskeleton and extracellular matrix proteins in papillary thyroid carcinoma cells. *Cell Tissue Res.* **324**, 267–277 (2006). https://doi.org/10.1007/s00441-005-0142-8
12. Grimm, D. *et al.* Growing tissues in real and simulated microgravity: new methods for tissue engineering. *Tissue Eng. Part B Rev.* **20**, 555–566 (2014). https://doi.org/10.1089/ten.teb.2013.0704
13. Borst, A. G. & van Loon, J. J. W. A. Technology and developments for the random positioning machine, RPM. *Microgravity Sci. Technol.* **21**, 287–292 (2009). https://doi.org/10.1007/s12217-008-9043-2
14. Leguy, C. A. D. *et al.* Fluid motion for microgravity simulations in a random positioning machine. *Gravitational Space Biol.* **25**, 36–39 (2011).
15. Van Loon, J. J. W. A. Some history and use of the random positioning machine, RPM, in gravity related research. *Adv. Space Res.* **39**, 1161–1165 (2007). https://doi.org/10.1016/j.asr.2007.02.016
16. Wuest, S. L., Stern, P., Casartelli, E. & Egli, M. Fluid dynamics appearing during simulated microgravity using random positioning machines. *PLOS ONE* **12**, e0170826 (2017). https://doi.org/10.1371/journal.pone.0170826
17. Benavides Damm, T., Egli, M. & Wuest, S. L. Simulated microgravity in cell biology: the random positioning machine. *Gravitational Space Res.* **2**, 1–11 (2014).
18. Hauslage, J., Cevik, V. & Hemmersbach, R. Pyrocystis noctiluca represents an excellent bioassay for shear forces induced in ground-based microgravity simulators (clinostat and random positioning machine). *npj Microgravity* **3**, 12 (2017). https://doi.org/10.1038/s41526-017-0016-x
19. Halton, J. H. On the efficiency of certain quasi-random sequences of points in evaluating multi-dimensional integrals. *Numer. Math.* **2**, 84–90 (1960). https://doi.org/10.1007/BF01386213
20. González, Á. Measurement of areas on a sphere using Fibonacci and latitude–longitude lattices. *Math. Geosci.* **42**, 49–64 (2010). https://doi.org/10.1007/s11004-009-9257-x
21. Niederreiter, H. *Random Number Generation and Quasi-Monte Carlo Methods*. SIAM, Philadelphia (1992). ISBN 0-89871-295-5.
22. Marques, R. *et al.* Spherical Fibonacci point sets for illumination integrals. *Comput. Graph. Forum* **32**, 134–143 (2013). https://doi.org/10.1111/cgf.12190
23. Swinbank, R. & Purser, R. J. Fibonacci grids: a novel approach to global modelling. *Q. J. R. Meteorol. Soc.* **132**, 1769–1793 (2006). https://doi.org/10.1256/qj.05.227
24. Huijser, R. H. Desktop RPM: new small size random positioning machine for 'gravity' related cell biology experiments. *Fokker Space Report* FSS-RHU-99-002 (2000).
25. Joe, S. & Kuo, F. Y. Constructing Sobol sequences with better two-dimensional projections. *SIAM J. Sci. Comput.* **30**, 2635–2654 (2008). https://doi.org/10.1137/070709359
26. Caflisch, R. E. Monte Carlo and quasi-Monte Carlo methods. *Acta Numer.* **7**, 1–49 (1998). https://doi.org/10.1017/S0962492900002804

---

## Figure legends

**Figure 1 | Saturation mechanism and analytical validation.** (a) I(5°) versus motor speed ratio r = ω_max/ω_min for the reciprocal sinusoidal strategy: simulation (circles) and closed-form analytical formula (solid line). The dashed line marks the ideal I = 1. At r = 5, I(5°) = 4.50; as r → ∞, I(5°) → 1. (b) Schematic of the saturation zone (width 90° − arccos(1/r) from each pole) producing finite dwell time in a region of vanishing spherical area.

**Figure 2 | Complementary biases and adaptive blending at ratio 5, T = 2 h.** (a) I(θ₀) versus polar-cap angle θ₀ for the reciprocal sinusoidal (red, I(5°) = 4.497), smooth saturation (orange, I(5°) = 3.309), and Halton quasi-random (purple, I(5°) = 0.034) strategies, against the ideal I = 1 (dashed black). (b) I(5°) versus blending fraction α at ratio 5. The stationary-mixture estimate α = 0.783 and the narrow fine-grid minimum at α = 0.778 (yielding I = 0.994, a non-robust point) are marked; the I(5°)(α) curve is non-monotonic, so this near-unity point is a coincidence rather than a stable optimum.

**Figure 3 | Ratio-dependent α and performance sweep.** (a) I(5°) versus motor speed ratio for four strategies: reciprocal sinusoidal, Halton, fixed blend (α = 0.784), and adaptive blend (α from Table 1). Adaptive α maintains I(5°) within ±6% of unity for r ≥ 5; fixed α fails for r ≥ 10. (b) Optimal α versus ratio: empirical (diamonds), theoretical (circles), and Hill regression (dashed line).

**Figure 4 | Latitude-band density profile at ratio 5, T = 2 h.** D[θ_i, θ_{i+1}] across nine 10° bands for reciprocal sinusoidal (red), Halton (purple), adaptive blend (teal), Fib-500 latitude-dwell antipodal equal-dwell (orange), and the ideal D = 1 (dashed black). The Fibonacci profile is the flattest, with all bands within 0.886 ≤ D ≤ 1.196.

**Figure 5 | Pareto front: pole-cap precision versus latitude-band uniformity.** (a) |I(5°) − 1| versus D_std for representative strategies (lower-left is better). The adaptive blend and Fib-500 latitude-dwell antipodal occupy distinct, complementary positions; the Pareto front is the lower-left arc joining them. (b) N versus D_std (left axis) and I(5°) (right axis) for Fibonacci antipodal equal-dwell at fixed T = 2 h. The optimum lies near N = 500.

**Figure 6 | taSMG convergence curves, T = 8 h.** Time-averaged gravity-vector magnitude versus time at ratio 5. Motor 2 co-modulation (purple) settles at 4.15 h; reciprocal sinusoidal (red) at 6.01 ± 0.10 h (N = 10 ω₂ jitter seeds). Adaptive blend (teal, near 65 mG) and Fib-500 latitude-dwell antipodal (orange, oscillating 30–60 mG) are right-censored at 8 h. The 10⁻³ G threshold is shown in dotted gray.

**Figure 7 | Gravity-vector distribution on the unit sphere (ratio 5, T = 2 h).** Each panel shows instantaneous gravity-vector endpoints with surface-density colouring; N and S mark the rotation poles. (a) Constant: severe polar clustering (I(5°) = 14.601). (b) Reciprocal sinusoidal: moderate polar over-concentration (I(5°) = 4.497). (c) Halton: equatorial excess, polar deficit (I(5°) = 0.034). (d) Adaptive blend: pole bias eliminated, residual equatorial excess (I(5°) = 0.994, D_std = 0.385). (e) Fib-500 latitude-dwell antipodal: near-uniform latitude-band coverage (I(5°) = 1.174, D_std = 0.087).

---
