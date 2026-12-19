**Language:** [한국어](README.md) | **English**

# ⚾ KBO Foreign Scouting: SQL & Empirical-Bayes MLB/AAA → KBO Player Translation System

> Foreign-player league translation models and a 2026 KBO scouting board integrating official KBO stats (2015–2025), official MLB Stats API (MLB, Triple-A PCL/IL, Double-A), and Baseball Savant leaderboards into a relational SQLite warehouse.
> Built under the same validation-first standards as `baseball-ai`: **strict temporal validation, honest prediction intervals, and explicit rejection of hypotheses that fail out-of-sample.**

**▶ Live Demo: [kbo-foreign-scouting.streamlit.app](https://kbo-foreign-scouting-f3zmsk2lrv78ijgrl2wkzx.streamlit.app/)** (interactive 2026 scouting board, pitch-arsenal charts, and 40-man roster filters directly in your browser)

## At a Glance

| Question | Answer (2019–2025 Expanding Window & 2023–2025 Blind Holdout) |
| --- | --- |
| How large is the Triple-A environment gap (PCL vs. IL)? | Recent 4-year mean OPS: **PCL `.806` vs. IL `.765` (+41 pts)** vs. MLB `.718`. Raw ERA systematically undervalues PCL pitchers (`n = 42`, bias `+3.3`, RMSE `20.4`); SQL league normalization cuts bias to `+1.9` and RMSE to `18.9` |
| Which skills translate most reliably from US baseball to KBO? | **Batter K% `r = +0.604 [+0.421, +0.747]` (`ρ = 0.633`, 90% coverage 89%)**, **Batter BB% `r = +0.312` (cov 93%)**, **Pitcher K% `r = +0.377`**, **Pitcher BB% `r = +0.320` (cov 94%)**, **Pitcher K-BB% `r = +0.267`** |
| Which model best predicts KBO pitcher `FIP-`? | **Two-stage skill decomposition** (translate US→KBO K% & BB%, then reassemble `FIP-` via a KBO-wide equation fitted on 1,337 pitcher-seasons with ≥40 IP) achieves **2023–2025 holdout RMSE `17.2`** (`r = +0.213`, 90% cov 92%), beating prior mean (`18.1`), raw ERA (`18.1`), and direct regression (`19.2`) |
| Can we reliably rank incoming batters by projected KBO `OPS+`? | **No.** Because KBO clubs already pre-select top Triple-A/MLB bats (**range restriction**), neither direct `OPS+` regression nor 2-stage reassembly beats the prior mean (expanding RMSE `28.5`). The batter board therefore centers on **validated K% & BB% projections + PCL-adjusted OPS+** |
| Can pre-KBO stats predict mid-season release / low-volume failure? | **No.** Batter AUC `0.450`, pitcher AUC `0.376` (below chance). Injuries, cultural/zone adaptation, and club patience aren't predictable from box scores → **exit-risk classifier discarded** |
| Does adding partial MLB Statcast (`EV`, barrel%, velo) improve accuracy? | Most 4A candidates have little or no MLB sample; adding Statcast did not reduce out-of-sample error → kept out of the core model |
| **How did the frozen model perform on the real 2026 KBO season (zero-leakage blind)?** | Frozen 2015–2025 model → 2026 KBO foreign rookies: **Pitcher 2-stage `FIP-` RMSE `18.7` (vs. `20.3` baseline) · `r = +0.483` · `BB% r = +0.563` (100% 90% PI)**; **Batter `K% r = +0.436` · `BB% r = +0.494` (100% PI) · PCL-adj `OPS+` rank `ρ = +0.690`** (board `#23` Sam Hilliard `.967 OPS` · `#36` Harold Castro `.928 OPS`, `validate_kbo_2026.py`) |
| **What should KBO clubs trust for Year-1 → Year-2 re-signing decisions?** | Across 2015–2026 consecutive foreign seasons (94 pitcher pairs, 47 batter pairs): pitcher **`ERA-` stability is only `r = +0.065`** vs. `BB% (+0.437)`, `K% (+0.421)`, `FIP- (+0.240)`, and **`(ERA − FIP)` predicts next-year ERA change at `r = −0.389`** (lucky group `+0.44` worse). Hitters retain **`K% (+0.888)`, `BB% (+0.629)`, `ISO (+0.571)`** while `BABIP (+0.239)` regresses → **2027 Re-Signing Diagnostic Board** (`validate_deep_dives.py`) |
| **Among US `HR/9`, recent decline, and pitch tracking, what actually adds signal?** | US `HR/9` (`r = −0.111`), `GB%` (`+0.031`), and 1-year decline (`+0.145`) were **rejected** as model features; across 36 2024–2026 debuts (57.9k pitches), **only 4-seam `IVB` significantly predicted KBO `K%` (`r = +0.324 [+0.05, +0.56]`, `≥16 in` group `+3.8%p` surge)** |

Full diagnostic write-ups—including rejected hypotheses—are documented in [Case Studies (6 Deep Dives)](docs/CASE_STUDY_EN.md).

## Architecture

```mermaid
flowchart TD
    S1["Official KBO Stats 2015–2025<br/>Basic1+Basic2 (4,074 bat · 2,979 pit)"] --> DB["SQLite Warehouse<br/>kbo_scouting.db"]
    S2["MLB Stats API 2012–2025<br/>MLB·AAA(PCL/IL)·AA (~85k rows)"] --> DB
    S3["Baseball Savant 2015–2025<br/>MLB Statcast Leaderboards"] --> DB
    S4["Wikipedia EN+KO Crosswalk<br/>3-Way ID Match (251/258 · 97.3%)"] --> DB
    DB --> SQL["SQL Feature Layer (sql/01–03)<br/>PCL/IL Norm · 3-Yr Weighted · KBO Era Adj"]
    SQL --> M["Empirical Bayes + 2-Stage Skill Model<br/>2019–2025 Expanding / 2023–2025 Holdout"]
    M --> OUT1["Streamlit Scouting Board<br/>app.py (4 Tabs)"]
    M --> OUT2["Tableau / BI Mart CSVs<br/>exports/*.csv (6 tables)"]
```

## SQL Analytical Layer (`sql/`)

All environment normalization, lookback weighting, and panel joins live in clean SQL scripts:

| File | Purpose | Key SQL Patterns |
| --- | --- | --- |
| `sql/01_league_env.sql` | Annual league scoring & run-prevention baselines (merges 2021 `AAA W`→`PCL`, `AAA E`→`IL`; excludes `MEX`) | CTEs, conditional aggregation, composite indexing |
| `sql/02_player_features.sql` | KBO era-adjusted `OPS+`, `FIP-`, `ERA-`, `K-BB%` + US PCL/IL-normalized metrics + Savant join | `JOIN`, `LEFT JOIN`, `ROW_NUMBER() OVER` |
| `sql/03_foreign_panel.sql` | Strictly pre-KBO (`t-3` to `t-1`) recency×volume-weighted foreign panels + 2026 4A candidate pools | Multi-CTE pipelines, weighted aggregation, `HAVING` |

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
python tests/test_app.py
```

## Tableau / BI Mart Exports (`exports/`)

Exported as `UTF-8-SIG` CSVs for zero-encoding-issue loading in Tableau Desktop and Excel:

- `exports/board_2026_pitchers.csv` — 426 candidate pitchers (starters, swingmen, and former-starter bullpen converts; 2-stage `FIP-` + 90% PI, above-avg/ace probabilities & 90% outlier signals, live MLB 40-man / MiLB 4A / FA tier, 2025 AAA/MLB fastball velo/RPM/IVB/HB movement, starter stamina `IP/GS`, pitches/start, and late-outing velo retention, pros/cons/improvement plans, top-3 KBO comps)
- `exports/pitcher_arsenal_2026.csv` — Pitch-type usage, velocity (mph & km/h), spin rate (RPM), IVB/HB movement, extension, and whiff% across all 426 pitcher candidates (100% coverage, 2,316 rows)
- `exports/board_2026_batters.csv` — 626 candidate hitters (including 100+ PA shortened/injury seasons; validated K%/BB% + 90% PI, `K≤22%`/`BB≥9%` probabilities & 90% outlier signals, PCL-adjusted OPS+, live roster tier, 2025 AAA/MLB exit velocity/HardHit%/Barrel%, Pull/Cent/Oppo spray %, actual MLB/AAA/AA defensive position innings, pros/cons/improvement plans, top-3 KBO comps)
- `exports/historical_foreign_pitchers.csv` / `historical_foreign_batters.csv` — 2015–2025 historical foreign debuts with out-of-fold predictions
- `exports/league_env_batting.csv` / `league_env_pitching.csv` — 2012–2025 KBO, MLB, PCL, IL, and AA league baselines

## Limitations

- **Small-N & Range Restriction**: Across 11 seasons, only 70 foreign hitters (≥100 PA) and 140 pitchers (≥40 IP) qualify, all pre-selected by pro scouts—shrinking cross-player spread on composite stats (`OPS+`, `ERA-`).
- **Contract Clause Nuance**: Live 30-team MLB 40-man rosters, MiLB affiliations, and FA/release status are fetched via the official MLB Stats API and filtered out by default; however, private buyout fees, KBO opt-out clauses, and $1M new-foreigner salary cap market demand require direct front-office checks.
- **Raw Data Excluded**: Raw fetched CSVs and `kbo_scouting.db` are gitignored and fully reproducible via `python pipeline.py`.
