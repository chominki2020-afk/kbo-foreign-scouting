"""Tableau Public 전용 통합 Excel 마트(tableau/kbo_scouting_tableau.xlsx) 무결성 검증"""
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "tableau" / "kbo_scouting_tableau.xlsx"

EXPECTED_SHEETS = [
    "Pitchers_2027",
    "Arsenal_2027",
    "Batters_2027",
    "League_Env",
    "Val_2026_Pitchers",
    "Val_2026_Batters",
    "Hist_Pitchers",
    "Hist_Batters",
    "PI90_Backtest",
]


def _assert_unit_pct(df: pd.DataFrame, cols: list[str], sheet: str) -> None:
    for c in cols:
        s = pd.to_numeric(df[c], errors="coerce").dropna()
        assert len(s) > 0, f"{sheet}.{c}: empty numeric series"
        assert s.min() >= -0.001 and s.max() <= 1.001, (
            f"{sheet}.{c}: expected 0~1 proportion, got [{s.min():.4f}, {s.max():.4f}]"
        )


def test_tableau_workbook():
    assert XLSX.exists(), f"Missing workbook: {XLSX}"
    wb = openpyxl.load_workbook(XLSX, read_only=True)
    assert wb.sheetnames == EXPECTED_SHEETS, f"Unexpected sheets: {wb.sheetnames}"
    wb.close()

    pit = pd.read_excel(XLSX, sheet_name="Pitchers_2027")
    ars = pd.read_excel(XLSX, sheet_name="Arsenal_2027")
    bat = pd.read_excel(XLSX, sheet_name="Batters_2027")
    env = pd.read_excel(XLSX, sheet_name="League_Env")
    vp26 = pd.read_excel(XLSX, sheet_name="Val_2026_Pitchers")
    vb26 = pd.read_excel(XLSX, sheet_name="Val_2026_Batters")
    hp = pd.read_excel(XLSX, sheet_name="Hist_Pitchers")
    hb = pd.read_excel(XLSX, sheet_name="Hist_Batters")
    pi90 = pd.read_excel(XLSX, sheet_name="PI90_Backtest")

    # 1) Row counts & primary/foreign key integrity (Tableau Relationship key = mlbam_id)
    assert len(pit) >= 400 and pit["mlbam_id"].is_unique
    assert len(ars) >= 2000 and set(ars["mlbam_id"]) == set(pit["mlbam_id"])
    assert len(bat) >= 600 and bat["mlbam_id"].is_unique
    assert len(env) >= 60 and len(vp26) >= 15 and len(vb26) >= 8
    assert len(hp) >= 140 and len(hb) >= 70 and len(pi90) >= 6

    # 2) All percentage columns normalized to 0~1 (preventing Tableau 100x formatting bug)
    _assert_unit_pct(
        pit,
        ["pred_kbo_k_pct", "pred_kbo_bb_pct", "prob_kbo_above_avg", "prob_kbo_ace", "pre_k_pct", "pcl_share", "fb_whiff_pct"],
        "Pitchers_2027",
    )
    _assert_unit_pct(ars, ["usage_pct", "whiff_pct"], "Arsenal_2027")
    _assert_unit_pct(
        bat,
        ["pred_kbo_k_pct", "pred_kbo_bb_pct", "prob_k_under22", "prob_bb_over9", "hard_hit_pct", "barrel_pct", "pull_pct", "oppo_pct"],
        "Batters_2027",
    )
    _assert_unit_pct(env, ["lg_k_pct", "lg_bb_pct"], "League_Env")
    _assert_unit_pct(vp26, ["act_k_pct", "pred_kbo_k_pct", "act_bb_pct", "pred_kbo_bb_pct"], "Val_2026_Pitchers")
    _assert_unit_pct(vb26, ["act_k_pct", "pred_kbo_k_pct", "act_bb_pct", "pred_kbo_bb_pct"], "Val_2026_Batters")
    _assert_unit_pct(hp, ["kbo_k_pct", "oof_pred_k_pct", "kbo_bb_pct", "oof_pred_bb_pct"], "Hist_Pitchers")
    _assert_unit_pct(hb, ["kbo_k_pct", "oof_pred_k_pct", "kbo_bb_pct", "oof_pred_bb_pct"], "Hist_Batters")

    # 3) Candidate tier grouping & realistic ranks (aligned with app.py DEFAULT_TIERS)
    real_pit = pit[pit["candidate_group"] == "현실적 후보 (FA·4A)"]
    real_bat = bat[bat["candidate_group"] == "현실적 후보 (FA·4A)"]
    assert len(real_pit) >= 150 and real_pit["realistic_rank"].notna().all()
    assert len(real_bat) >= 280 and real_bat["realistic_rank"].notna().all()
    assert real_pit.sort_values("realistic_rank").iloc[0]["name_en"] == "Blake Wehunt"
    assert real_bat.sort_values("realistic_rank").iloc[0]["name_en"] == "Owen Ayers"
    assert (pit["kbo_signed_group"] == "KBO 2027 입단").sum() >= 6
    assert (bat["kbo_signed_group"] == "KBO 2027 입단").sum() >= 2

    # 4) League environment sanity (PCL OPS > IL OPS in 2023~2026)
    rec = env[env["season"] >= 2023]
    pcl_ops = rec[rec["league_group"] == "PCL"]["lg_ops"].mean()
    il_ops = rec[rec["league_group"] == "IL"]["lg_ops"].mean()
    assert pcl_ops > il_ops + 0.025, f"Expected PCL OPS ({pcl_ops:.3f}) > IL ({il_ops:.3f})"

    print(
        f"TABLEAU_MART_OK sheets={len(EXPECTED_SHEETS)} "
        f"pit={len(pit)}(real={len(real_pit)}) ars={len(ars)} bat={len(bat)}(real={len(real_bat)})"
    )


if __name__ == "__main__":
    test_tableau_workbook()
