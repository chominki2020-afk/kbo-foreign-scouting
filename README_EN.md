**Language:** [한국어](README.md) | **English**

# ⚾ KBO Foreign Scouting: SQL & Empirical-Bayes MLB/AAA → KBO Player Translation System

> Foreign-player league translation models and a **2027 KBO scouting board** integrating official KBO stats (2015–2026), official MLB Stats API (2012–2026 MLB, Triple-A PCL/IL, Double-A), and Baseball Savant Statcast tracking into a relational SQLite warehouse.
> Built under the same validation-first standards as `baseball-ai`: **strict temporal validation, honest prediction intervals, and explicit rejection of hypotheses that fail out-of-sample.**

**▶ Live Demo: [kbo-foreign-scouting.streamlit.app](https://kbo-foreign-scouting-f3zmsk2lrv78ijgrl2wkzx.streamlit.app/)** (interactive 2027 scouting board, candidate-pool percentiles, search highlighting, pitch-arsenal charts, and 40-man roster filters directly in your browser)
**▶ Tableau Public Dashboard (3 Tabs): [KBO 2027 Foreign Scouting Board](https://public.tableau.com/shared/R9XPBZ4K7)** (Pitcher 90% PI dumbbell + interactive movement map / Batter K%–BB% quadrant & exit velocity / PCL vs. IL environment & 2026 blind validation)

## At a Glance

| Question | Answer (2019–2025 Expanding Window, 2023–2025 Holdout & 2026 Blind Validation) |
| --- | --- |
| How large is the Triple-A environment gap (PCL vs. IL)? | Recent 4-year mean OPS (2023–2026): **PCL `.803` vs. IL `.767` (+36 pts)** vs. MLB `.721`. Raw ERA systematically undervalues PCL pitchers (`n = 42`, bias `+3.3`, RMSE `20.4`); SQL league normalization cuts bias to `+1.9` and RMSE to `18.9` |
| Which skills translate most reliably from US baseball to KBO? | **Batter K% `r = +0.604 [+0.421, +0.747]` (`ρ = 0.633`, 90% coverage 89%)**, **Batter BB% `r = +0.312` (cov 93%)**, **Pitcher K% `r = +0.377`**, **Pitcher BB% `r = +0.320` (cov 94%)**, **Pitcher K-BB% `r = +0.267`** |
| Which model best predicts KBO pitcher `FIP-`? | **Two-stage skill decomposition** (translate US→KBO K% & BB%, then reassemble `FIP-` via a KBO-wide equation fitted on 1,337 pitcher-seasons with ≥40 IP) achieves **2023–2025 holdout RMSE `17.2`** (`r = +0.213`, 90% cov 92%), beating prior mean (`18.1`), raw ERA (`18.1`), and direct regression (`19.2`) |
| Can we reliably rank incoming batters by projected KBO `OPS+`? | **No.** Because KBO clubs already pre-select top Triple-A/MLB bats (**range restriction**), neither direct `OPS+` regression nor 2-stage reassembly beats the prior mean (expanding RMSE `28.5`). The batter board therefore centers on **validated K% & BB% projections + PCL-adjusted OPS+** |
| Can pre-KBO stats predict mid-season release / low-volume failure? | **No.** Batter AUC `0.450`, pitcher AUC `0.376` (below chance). Injuries, cultural/zone adaptation, and club patience aren't predictable from box scores → **exit-risk classifier discarded** |
| Does adding partial MLB Statcast (`EV`, barrel%, velo) improve accuracy? | Most 4A candidates have little or no MLB sample; adding Statcast did not reduce out-of-sample error → kept out of the core model |
| **How did the frozen model perform on the real 2026 KBO season (zero-leakage blind)?** | Frozen 2015–2025 model → 2026 KBO foreign rookies: **Pitcher 2-stage `FIP-` RMSE `18.7` (vs. `20.3` baseline) · `r = +0.483` · `BB% r = +0.563` (100% 90% PI)**; **Batter `K% r = +0.436` · `BB% r = +0.494` (100% PI) · PCL-adj `OPS+` rank `ρ = +0.690`** (board `#23` Sam Hilliard `.967 OPS` · `#36` Harold Castro `.928 OPS`, `validate_kbo_2026.py`) |
| **What should KBO clubs trust for Year-1 → Year-2 re-signing decisions?** | Across 2015–2026 consecutive foreign seasons (94 pitcher pairs, 47 batter pairs): pitcher **`ERA-` stability is only `r = +0.065`** vs. `BB% (+0.437)`, `K% (+0.421)`, `FIP- (+0.240)`, and **`(ERA − FIP)` predicts next-year ERA change at `r = −0.389`** (lucky group `+0.44` worse). Hitters retain **`K% (+0.888)`, `BB% (+0.629)`, `ISO (+0.571)`** while `BABIP (+0.239)` regresses → **2027 Re-Signing Diagnostic Board** (`validate_deep_dives.py`) |
| **Among US `HR/9`, recent decline, pitch tracking, and 90% PI outlier signals, what survived backtesting?** | US `HR/9` (`r = −0.111`), `GB%` (`+0.031`), and 1-year decline (`+0.145`) were **rejected** as model features; across 36 2024–2026 debuts (57.9k pitches), **only 4-seam `IVB` significantly predicted KBO `K%` (`r = +0.324 [+0.05, +0.56]`, `≥16 in` group `+3.8%p` surge)**. Out-of-sample 2019–2026 backtesting (`val_pi90_backtest.csv`) pruned 3 false-alarm signals (pitcher `HR/9≥1.35` p=0.749, batter MLB high-K p=0.935, batter prior-year dip mean-reversion), keeping validated high-IVB (p=0.033) and borderline AA/small-sample caution (p=0.066) |

Full diagnostic write-ups—including rejected hypotheses—are documented in [Case Studies (6 Deep Dives)](docs/CASE_STUDY_EN.md).

## Architecture

```mermaid
flowchart TD
    S1["Official KBO Stats 2015–2026<br/>Basic1+Basic2 (2015–25 train · 2026 blind)"] --> DB["SQLite Warehouse<br/>kbo_scouting.db"]
    S2["MLB Stats API 2012–2026<br/>MLB·AAA(PCL/IL)·AA (90.7k rows)"] --> DB
    S3["Baseball Savant 2015–2026<br/>MLB Statcast + 2026 AAA/MLB Tracking"] --> DB
    S4["Wikipedia EN+KO Crosswalk<br/>3-Way ID Match (251/258 · 97.3%)"] --> DB
    DB --> SQL["SQL Feature Layer (sql/01–03)<br/>PCL/IL Norm · 3-Yr Weighted · 2027 Pool"]
    SQL --> M["Empirical Bayes + 2-Stage Skill Model<br/>2019–2025 Expanding / 2026 Full Blind"]
    M --> OUT1["Streamlit Scouting Board<br/>app.py (4 Tabs · 2027 Board)"]
    M --> OUT2["Tableau Public (3 Dashboards) + BI Mart<br/>tableau/kbo_scouting_tableau.xlsx · exports/*.csv"]
```

## SQL Analytical Layer (`sql/`)

All environment normalization, lookback weighting, and panel joins live in clean SQL scripts:

| File | Purpose | Key SQL Patterns |
| --- | --- | --- |
| `sql/01_league_env.sql` | Annual league scoring & run-prevention baselines (merges 2021 `AAA W`→`PCL`, `AAA E`→`IL`; excludes `MEX`) | CTEs, conditional aggregation, composite indexing |
| `sql/02_player_features.sql` | KBO era-adjusted `OPS+`, `FIP-`, `ERA-`, `K-BB%` + US PCL/IL-normalized metrics + Savant join | `JOIN`, `LEFT JOIN`, `ROW_NUMBER() OVER` |
| `sql/03_foreign_panel.sql` | Strictly pre-KBO (`t-3` to `t-1`) recency×volume-weighted foreign panels + 2026/2027 4A candidate pools | Multi-CTE pipelines, weighted aggregation, `HAVING` |

## Quick Start

```bash
pip install -r requirements.txt

# Option A: Launch the scouting dashboard immediately using exported marts
streamlit run app.py

# Option B: Reproduce end-to-end from public APIs and KBO records
python pipeline.py --list
python pipeline.py

# Run automated verification tests
python tests/test_sql_and_exports.py
python tests/test_tableau_mart.py
python tests/test_app.py
```

## Tableau Public Dashboard & BI Mart (`tableau/`, `exports/`)

- **Live Dashboard (Tableau Public, 3 Tabs)**: [KBO 2027 Foreign Scouting Board (MLB/AAA → KBO)](https://public.tableau.com/shared/R9XPBZ4K7) — Tab 1 Pitcher Board (context filter, dual-axis 90% PI dumbbell, `mlbam_id` Relationship filter action to pitch movement map), Tab 2 Batter Board (reversed K% vs. BB% quadrant + Exit Velocity/HardHit%), Tab 3 PCL/IL Environment & 2026 Blind Validation.
- **`tableau/kbo_scouting_tableau.xlsx`** (reproducible via `tableau/build_tableau_mart.py`, verified by `tests/test_tableau_mart.py`) — 9-sheet unified Excel BI mart normalizing all percentage fields to `0–1` proportions with clean `mlbam_id` relationship keys (build guide in `tableau/TABLEAU_BUILD_GUIDE.md`).
- Individual `exports/*.csv` tables are also exported as `UTF-8-SIG` CSVs for zero-encoding-issue loading in Tableau Desktop and Excel:

- `exports/board_2027_pitchers.csv` — **435 candidate pitchers for 2027** (213 non-40-man; 2024–2026 US stats covering starters, swingmen, and 2026 bullpen converts; 2-stage `FIP-` + 90% PI, above-avg/ace probabilities & backtested 90% outlier signals, live MLB 40-man / MLB Veteran FA / MiLB 4A / FA & KBO-signed tags, 2026 AAA/MLB fastball velo/RPM/IVB/HB movement, 4-seam IVB, starter stamina `IP/GS` 91.7%, late-outing velo retention 62.3%, pros/cons/improvement plans, top-3 KBO comps)
- `exports/pitcher_arsenal_2027.csv` — 2026 pitch-type usage, velocity (mph & km/h), spin rate (RPM), IVB/HB movement, extension, and whiff% across all 435 pitcher candidates (100% coverage, 2,356 rows)
- `exports/board_2027_batters.csv` — **642 candidate hitters for 2027** (394 non-40-man; 2024–2026 US stats including 100+ PA shortened/injury seasons; validated K%/BB% + 90% PI, `K≤22%`/`BB≥9%` probabilities & backtested 90% outlier signals, PCL-adjusted OPS+, live roster tier + MLB Veteran FA separation + KBO-signed tags, 2026 AAA/MLB exit velocity/HardHit%/Barrel%, Pull/Cent/Oppo spray %, actual MLB/AAA/AA defensive position innings 100%, pros/cons/improvement plans, top-3 KBO comps)
- `exports/val_pi90_backtest.csv` — Out-of-sample 2019–2026 backtest table justifying adopted vs. pruned 90% PI outlier signals
- `exports/board_2026_pitchers.csv` / `board_2026_batters.csv` / `pitcher_arsenal_2026.csv` — Frozen 2026 board archive retained for 2026 zero-leakage blind validation reproducibility
- `exports/historical_foreign_pitchers.csv` / `historical_foreign_batters.csv` — 2015–2025 historical foreign debuts with out-of-fold predictions
- `exports/league_env_batting.csv` / `league_env_pitching.csv` — 2012–2026 US (MLB/PCL/IL/AA) and 2015–2025 KBO league baselines

## Limitations

- **Small-N & Range Restriction**: Across 11 seasons, only 70 foreign hitters (≥100 PA) and 140 pitchers (≥40 IP) qualify, all pre-selected by pro scouts—shrinking cross-player spread on composite stats (`OPS+`, `ERA-`).
- **Contract Clause Nuance**: Live 30-team MLB 40-man rosters, MiLB affiliations, and FA/release status are fetched via the official MLB Stats API and filtered out by default; however, private buyout fees, KBO opt-out clauses, and $1M new-foreigner salary cap market demand require direct front-office checks.
- **Raw Data Excluded**: Raw fetched CSVs and `kbo_scouting.db` are gitignored and fully reproducible via `python pipeline.py`.
