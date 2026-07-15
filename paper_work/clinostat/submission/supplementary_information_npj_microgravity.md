## Supplementary Information

### Supplementary Note 1 — Non-convergence of the adaptive blend

The adaptive blend (α = 0.778, ratio 5) was simulated for 8 h. The time-averaged gravity-vector magnitude oscillated between 0.040 G and 0.080 G throughout, never reaching the 10⁻³ G threshold. The oscillation reflects the aperiodic, non-phase-coherent nature of the mode switching: although the Halton sequence is deterministic, mode switches reset the phase structure that would otherwise drive the time-average to zero.

### Supplementary Note 2 — Statistical reproducibility across ω₂ jitter seeds

For the reciprocal sinusoidal, Halton, blend, and Fibonacci strategies, N = 10 independent ω₂ jitter seeds were simulated at ratio 5, T = 2 h. The resulting I(5°), D, D_std, H_norm, and χ² values were identical across all 10 seeds (std = 0.000), confirming that all spatial metrics are functions solely of the deterministic Motor 1 angle trajectory. Seed variation is reported only for taSMG: reciprocal sinusoidal 6.01 ± 0.10 h, Motor 2 co-modulation 4.15 ± 0.00 h (deterministic). The α_opt confidence interval is degenerate (CI width = 0) because it depends only on deterministic I_R and I_H values.

### Supplementary Table 1 — Validation against Kim et al. (2026)

| Strategy | Metric | This work | Kim et al. | Discrepancy |
|---|---|---:|---:|---:|
| Reciprocal sin. | I(5°) | 4.497 | 4.50 | < 0.1% |
| Reciprocal sin. | D[80°–90°] | 2.253 | 2.21 | 1.9% |
| Reciprocal sin. | D[0°–10°] | 0.979 | 0.97 | 0.9% |
| Constant | I(5°) | 14.601 | ~14.6 | < 0.1% |
| Smooth sat. | I(5°) | 3.309 | ~3.3 | 0.3% |

All discrepancies are below 2%.

### Supplementary Table 2 — Full α regression data (11 ratios)

| Ratio | α_emp | α_theor | α_Hill | I(5°) blend | I(5°) recip | I(5°) Halton |
|---:|---:|---:|---:|---:|---:|---:|
|  1 | 0.86  | 0.932 | 0.847 | 0.011 | 14.587 | 0.011 |
|  2 | 0.84  | 0.904 | 0.836 | 0.722 | 10.160 | 0.025 |
|  3 | 0.79  | 0.864 | 0.821 | 0.941 |  7.241 | 0.017 |
|  4 | 0.90  | 0.825 | 0.803 | 0.666 |  5.558 | 0.034 |
|  5 | 0.86  | 0.784 | 0.783 | 0.870 |  4.497 | 0.034 |
|  7 | 0.75  | 0.699 | 0.739 | 1.060 |  3.240 | 0.035 |
| 10 | 0.70  | 0.560 | 0.674 | 0.971 |  2.221 | 0.041 |
| 15 | 0.74  | 0.378 | 0.575 | 0.947 |  1.581 | 0.045 |
| 20 | 0.65  | 0.260 | 0.487 | 0.977 |  1.332 | 0.053 |
| 30 | 0.51  | 0.163 | 0.349 | 1.015 |  1.183 | 0.065 |
| 40 | 0.48  | 0.054 | 0.260 | 0.996 |  1.053 | 0.075 |

Hill model: α(r) = 0.867 / (1 + (r/45.0)^1.26), R² = 0.909.

### Supplementary Table 3 — Per-band D values for representative strategies (ratio 5, T = 2 h)

| Band (°) | Reciprocal | Halton | Adaptive blend | Fib-500 latitude-dwell antipodal | Ideal |
|---:|---:|---:|---:|---:|---:|
|  0–10 | 0.979 | 1.600 | 1.532 | 0.995 | 1.000 |
| 10–20 | 0.981 | 1.359 | 1.318 | 0.961 | 1.000 |
| 20–30 | 0.981 | 1.126 | 1.113 | 0.945 | 1.000 |
| 30–40 | 0.981 | 0.918 | 0.906 | 1.020 | 1.000 |
| 40–50 | 0.981 | 0.727 | 0.737 | 0.945 | 1.000 |
| 50–60 | 0.981 | 0.551 | 0.580 | 1.021 | 1.000 |
| 60–70 | 0.981 | 0.384 | 0.453 | 1.091 | 1.000 |
| 70–80 | 0.988 | 0.224 | 0.358 | 1.196 | 1.000 |
| 80–90 | 2.253 | 0.084 | 0.550 | 0.886 | 1.000 |

---


## Acknowledgements

[Add funding source(s) and grant number(s), or replace this sentence with: This study received no funding.] The funder, if any, had no role in study design, data collection, analysis and interpretation of data, or writing of the manuscript.

## Use of AI-assisted tools

During manuscript preparation, AI-assisted tools were used for language editing, formatting, and reference-consistency checking. The authors reviewed and verified the scientific content, data, code, and references, and take full responsibility for the manuscript.

## Author Contributions

[Author 1]: Conceptualisation, Methodology, Software, Formal Analysis, Writing – Original Draft, Writing – Review & Editing.
[Author 2]: Methodology, Software, Validation, Visualisation, Writing – Review & Editing.

## Competing Interests

The authors declare no competing interests.

## Ethics Statement

This study is entirely computational and involves no human participants, animal subjects, or biological materials. No ethics approval was required.
