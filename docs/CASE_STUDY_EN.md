**Language:** [한국어](CASE_STUDY.md) | **English**

# KBO Foreign Player Translation — Validation Case Studies

[← Back to README](../README_EN.md)

Dec 19, 2026

## Overview

Evaluated how reliably pre-KBO US stats (MLB, Triple-A, Double-A over `t-3` to `t-1`) translate to KBO debut performance across 84 foreign hitters (70 with ≥100 PA) and 155 foreign pitchers (140 with ≥40 IP) from 2015–2025.

Every model was tested with **expanding-window temporal validation (2019–2025)** and a **blind 2023–2025 holdout**; features failing validation were removed from the scouting board.

---

## Case 1. Triple-A (PCL vs. IL) & KBO Ball Shifts — Why Raw OPS and ERA Mislead

Querying `sql/01_league_env.sql` revealed two major environmental distortions:

- **Triple-A split (2022–2025 mean)**: Pacific Coast League (altitude/dry parks) averaged **`.806` OPS** vs. International League **`.765`** (**+41 pts**) and MLB `.718`. In 2021, MiLB temporarily renamed them `AAA W` / `AAA E`, unified cleanly in SQL.
- **KBO scoring swings**: League OPS dropped from `.803` (2018) to `.722` (2019, −81 pts), and jumped from `.712` (2023) to `.772` (2024, +60 pts) before falling back to `.727` (2025).

**Impact on PCL pitchers (`pcl_share ≥ 40%`, `n = 42`).** A raw-ERA model systematically underestimated PCL pitchers' KBO `FIP-` (bias `+3.3`, RMSE `20.4`). Normalizing for PCL/IL (`pre_fip_minus`) plus `mlb_share` cut bias to **`+1.9`** and RMSE to **`18.9`**—explaining real KBO breakouts such as 2024 Choi Dong-won winner Kyle Hart (pre-KBO raw ERA `4.69`, 38% PCL → US `FIP- 99.3` → KBO `FIP- 66.4`) and 2025 Adam Oller (raw ERA `5.94`, 73% PCL → KBO `FIP- 69.0`).

---

## Case 2. Pitcher `FIP-` — Why Two-Stage Skill Decomposition Beat Direct Regression

**Problem.** With only ~100 training foreign pitchers, regressing directly on `FIP-` or `ERA-` overfits to home-run variance and defense noise.

**Solution (Steamer/ZiPS-style two-stage translation).**
1. **Stage 1 (foreign sample)**: Translate only skills with strong out-of-sample stability—**K% (`r = +0.377`)** and **BB% (`r = +0.320`)**—via Empirical-Bayes Ridge.
2. **Stage 2 (KBO-wide pitching sample, 1,337 pitcher-seasons with `IP ≥ 40`)**: Reassemble expected KBO `FIP-` using the stable KBO-wide equation (`FIP- = -246.6 × K% + 308.4 × BB% + 114.6`), propagating Stage-1 uncertainty plus residual variance into Student-t 90% prediction intervals.

| Pitcher KBO `FIP-` Model | Expanding (2019–2025, n=87) RMSE / r | Holdout (2023–2025, n=39) RMSE / r | Holdout 90% Coverage |
| --- | --- | --- | --- |
| M0 Prior Mean | 18.2 / +0.042 | 18.1 / +0.000 | 92% (width 55.3) |
| M1 Raw US ERA | 18.2 / +0.026 | 18.1 / +0.199 | 92% (width 55.6) |
| M2 League-Adj FIP- + Level | 17.8 / +0.241 | 19.2 / +0.065 | 82% (width 52.3) |
| **M5 2-Stage Skill Decomp** | **17.6 / +0.190 [+0.004, +0.356]** | **17.2 / +0.213** | **92% (width 50.5)** |

**Takeaway.** Borrowing structural strength from 1,337 KBO pitcher-seasons (`IP ≥ 40`) makes small-N foreign pitcher translation markedly more stable than direct regression.

---

## Case 3. Why Direct Batter `OPS+` Failed — Range Restriction vs. Transferable Plate Discipline

**Finding.** Fitting Bayesian Ridge directly to foreign batter `kbo_ops_plus` shrunk every standardized slope close to zero (<1 OPS+ point per SD), yielding virtually the same expanding RMSE (`28.5`) as the prior mean (`28.5`). Two-stage reassembly (`30.8`) also failed to beat baseline.

**Cause.** KBO clubs pre-screen aggressively, signing only upper-tier Triple-A/MLB hitters (**range restriction**). Within that narrow elite subset, debut-year `OPS+` variance is dominated by BABIP, zone adjustment, and small-sample luck.

**Yet underlying skills transfer strongly (expanding 2019–2025, `n = 46`):**
- **Strikeout rate (`K%`)**: **`r = +0.604 [+0.421, +0.747]`**, Spearman `ρ = +0.633`, 90% coverage **89%**
- **Walk rate (`BB%`)**: **`r = +0.312 [+0.015, +0.572]`**, Spearman `ρ = +0.382`, 90% coverage **93%**
- **Isolated power (`ISO`)**: `r = +0.150 [−0.082, +0.356]` (positive direction, noisy)

**Decision.** Rather than fabricating an unvalidated "Projected OPS+ #1" ranking, the batter scouting board focuses on **validated K% and BB% translations [90% PI] + PCL-adjusted US OPS+ + hitter archetype + historical KBO comps**.

---

## Case 4. Two Rejected Hypotheses (Mid-Season Exit Classifier & Partial MLB Statcast)

1. **Mid-season exit / low-volume risk (`PA < 250` or `IP < 80`)**: Expanding-window AUC was **`0.450 [0.289, 0.599]`** (batters) and **`0.376 [0.264, 0.497]`** (pitchers)—no better than chance. Medical risk, off-field adjustment, and front-office patience do not live in pre-KBO box scores → **dropped**.
2. **Partial MLB Statcast (`M4`)**: Borderline 4A targets have sparse or missing MLB Statcast samples; adding EV/barrel%/velocity with missingness flags did not reduce out-of-sample RMSE → **excluded from the core model**.
