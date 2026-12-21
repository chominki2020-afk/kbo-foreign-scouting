**Language:** [한국어](CASE_STUDY.md) | **English**

# KBO Foreign Player Translation — Validation Case Studies

[← Back to README](../README_EN.md)

Dec 21, 2026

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

---

## Case 5. Zero-Leakage 2026 KBO Blind Validation & 90% Interval Outlier Forensics (`validate_kbo_2026.py`)

**Design.** Without retraining `translation_model.pkl` or touching the 2026 scouting board (frozen strictly on 2015–2025), we collected official 2026 KBO regular-season stats and scored all US/MiLB-origin 2026 KBO foreign rookies (20 pitchers, 9 hitters; excluding NPB-direct and Japanese/Taiwanese Asian Quota players with no US baseline).

- **2026 rookie pitchers (`IP ≥ 40`, `n = 13`)**: Two-stage `FIP-` achieved **RMSE `18.7`** (beating `20.3` prior mean), **`r = +0.483` (`ρ = +0.468`)**, and 90% PI coverage `77%` (`10/13`). Pitcher `BB%` hit **`r = +0.563`, MAE `1.4%p`, 100% PI coverage (`13/13`)**. Top projected arms Chris Paddack (`80.6→65.2`), Carlos Carrasco (`85.2→71.8`), board `#92` Davis Daniel (`86.9→56.2`), Elvin Rodríguez (`91.2→93.2`), Jack O'Loughlin (`95.9→95.2`), and Thomas Hatch (`89.1→90.8`) tracked projections cleanly.
- **2026 rookie hitters (`PA ≥ 100`, `n = 8`)**: `K%` `r = +0.436` (`ρ = +0.500`), `BB%` `r = +0.494` (**100% PI coverage**), and PCL-adjusted US `OPS+` correlated at **`ρ = +0.690`** with actual 2026 KBO `OPS+`—nearly reproducing the exact board rank order: `#23` Sam Hilliard (`.967 OPS`, 44 HR) > `#36` Harold Castro (`.928`) > `#44` Daz Cameron (`.833`) > `#37` Keston Hiura (`.811`) > `#73` Blaine Crim (`.750`) > `#75` Trenton Brooks (`.545`) / `#233` Bligh Madris (`.659`, 72 PA).
- **90% interval outlier forensics**: Across 2019–2025, miss rates (13.8% pitchers, 10.9% batters) match the nominal 10% rate. In 2026, three pitcher outliers—Pedro Avila (`HR/9 0.10`, −26.6 `FIP-` pts from HR alone), Anthony Veneziano (`1.58`, +19.0 pts), and small-sample Bruce Zimmermann (`1.99`, +31.6 pts)—all landed *inside* both `K%` and `BB%` intervals, proving extreme unmodeled `HR/9` drove most error, alongside recent-year decline hidden by 3-year averages (Veneziano, Clevinger), pitch-shape KBO upside (Davis Daniel: `+17.0 in` 4-seam IVB + splitter), and tiny AA-only Asian Quota samples (Jarryd Dale, `106 PA`).

---

## Case 6. Five Follow-Up Studies — Rejecting `HR/9`/Momentum & False-Alarm Signals vs. Re-Signing Regression & 4-Seam `IVB` (`validate_deep_dives.py`)

1. **3-Stage `HR/9`/`GB%` Model (Rejected) & Park HR Context (Kept)**: US `HR/9 → KBO HR/9` correlated at **`r = −0.111 [−0.241, +0.017]`** and US `GB% → KBO HR/9` at **`+0.031`** (`n = 140`); 3-stage `FIP-` failed to beat 2-stage on expanding (`17.59→17.57`) or holdout (`17.27→17.27`) RMSE → **2-stage kept**. Meanwhile, 2019–2026 KBO park pitching `HR/9` spans a **+36% gap** (Samsung `0.96` · SSG `0.95` vs. LG `0.70`), displayed as park context in Tab 3.
2. **Recent-Year Decline Feature (Rejected)**: `ΔFIP-` (`t-1` vs `t-2/3`) correlated with out-of-sample residuals at **`r = +0.145 [−0.164, +0.436]`** (`n = 74`, non-significant) → kept out of the regression model.
3. **KBO Year-1 → Year-2 Re-Signing & Regression Analysis (Adopted)**: Across 2015–2026 consecutive foreign seasons (**94 pitcher pairs, 47 batter pairs**), pitcher `ERA-` stability is essentially zero (**`r = +0.065 [−0.13, +0.24]`**), whereas **`BB% (+0.437)`**, **`K% (+0.421)`**, and **`FIP- (+0.240)`** persist. Year-1 **`(ERA − FIP)` strongly predicts Year-2 ERA change (`r = −0.389 [−0.553, −0.184]`)**: lucky pitchers (`ERA < FIP − 0.45`, `n = 44`) regressed by **`+0.44` ERA** the next season while unlucky pitchers (`n = 5`) rebounded by **`−0.91`**. Among hitters, **`K% (+0.888)`**, **`BB% (+0.629)`**, and **`ISO (+0.571)`** persist strongly while **`BABIP (+0.239)`** regresses → deployed as a **2026 Active Foreign Players → 2027 Re-Signing Diagnostic Board** in Tab 4.
4. **2024–2026 Debut Pitch Tracking vs. KBO `K%` Surge (`36/39` pitchers, `57,943` pitches)**: Among 7 pre-KBO tracking metrics, **only 4-seam vertical break (`IVB`, `n = 33`) correlated significantly with actual KBO `K%` (`r = +0.324 [+0.05, +0.56]`; `K%` surge `+0.273`; `≥16 in` group averaged `+3.8%p` surge)**, whereas raw velocity (`−0.177`), spin rate (`+0.040`), and extension (`+0.055`) showed no signal—consistent with KBO's high-zone ABS reward for riding fastballs (exploratory `n = 33` caveat noted).
5. **Out-of-Sample Backtest of 90% PI Outlier Signals (`pi90_signal`, `exports/val_pi90_backtest.csv`)**: Every heuristic outlier flag displayed on scouting cards was backtested against 2019–2026 out-of-sample debuts (100 pitchers, 33 tracked pitchers, 54 batters) via Mann-Whitney U tests, **pruning 3 false-alarm rules** that lacked signal or reversed via mean reversion.

| Role | Candidate Outlier Rule | Sample | Flagged vs. Rest Actual KBO Outcome | p-value | Verdict |
| --- | --- | --- | --- | --- | --- |
| Pitcher | 4-seam `IVB ≥ 16.0 in` (usage ≥ 15%) | 2024–2026 (`n=33`) | `K% 24.6% (+3.7%p) · FIP- 79.3 (−9.2)` vs. `21.5% (+1.2%p) · 86.5 (−3.4)` | `0.033` | **Adopted (Upside)** |
| Pitcher | Same-level prior-year `FIP-` dip (`≥110` or `≥100·Δ+15`) | 2019–2026 (`n=100`) | `FIP- 91.9` (`11.5%` downside miss) vs. `86.2` (`5.4%`) | `0.434` | Reference note (directional, n.s.) |
| Pitcher | US `HR/9 ≥ 1.35` | 2019–2026 (`n=100`) | `FIP- 86.9` (resid `−1.4`) vs. `88.2` (`−2.8`) | `0.749` | **Rejected (Pruned)** |
| Batter | AA share `≥ 50%` or total `PA < 300` | 2019–2026 (`n=54`) | `OPS+ 94.7` vs. `118.6` | `0.066` | **Kept (Borderline Caution)** |
| Batter | Same-level prior-year `OPS+ ≥ 125` & `Δ ≥ +10` | 2019–2026 (`n=54`) | `OPS+ 127.5` vs. `114.4` | `0.242` | Reference note (directional, n.s.) |
| Batter | MLB call-up `30+ PA` & `K% ≥ 32%` | 2019–2026 (`n=54`) | `OPS+ 118.4` (`K%` resid `+0.0%p`) vs. `116.4` (`−0.9%p`) | `0.935` | **Rejected (Pruned)** |
| Batter | Same-level prior-year `OPS+` dip (`≤95` or `≤105·Δ−15`) | 2019–2026 (`n=54`) | `OPS+ 124.4` (`K%` resid `−3.6%p`) vs. `114.2` (`+0.4%p`) | `0.319` | **Rejected (Mean Reversion · Pruned)** |

**2027 Scouting Board Deployment.** Combining these backtested signals with 2026 US stats, Statcast tracking, and defensive innings upgraded the board to **2027 targets (435 pitchers, 642 batters; 100% pitch/batted-ball/fielding coverage)**, separating high-salaried **MLB Veteran FAs** above KBO's $1M newcomer cap, computing **sinker/2-seam IVB percentiles within fastball type** (lower = better sink), and auto-tagging **2026/2027 KBO signings**.
