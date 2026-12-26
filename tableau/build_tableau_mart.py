"""Tableau Public 전용 통합 BI 마트(Excel 워크북) 생성기.

exports/*.csv의 비율 컬럼 스케일(0~1 vs 0~100)을 0~1 소수로 통일하고,
Tableau Relationship(mlbam_id) 및 필터/서식에 바로 쓸 수 있는 9개 시트를
`tableau/kbo_scouting_tableau.xlsx`로 내보낸다.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXPORTS_DIR = ROOT / "exports"
OUT_DIR = ROOT / "tableau"
OUT_XLSX = OUT_DIR / "kbo_scouting_tableau.xlsx"


def _scale_100_to_unit(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    df = df.copy()
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce") / 100.0
    return df


REALISTIC_TIERS = {"FA·방출·비MLB", "마이너 계약(4A)"}


def _realistic_group(roster_tier: pd.Series) -> pd.Series:
    def _map(val: object) -> str:
        s = str(val)
        if s in REALISTIC_TIERS:
            return "현실적 후보 (FA·4A)"
        if "유망주" in s:
            return "마이너 유망주 (25세↓)"
        if "베테랑 FA" in s:
            return "MLB 베테랑 FA (고액 예상)"
        return "MLB 40인 로스터"

    return roster_tier.map(_map)


def _signed_bucket(status: pd.Series) -> pd.Series:
    def _map(val: object) -> str:
        s = "" if pd.isna(val) else str(val).strip()
        if "2027" in s:
            return "KBO 2027 입단"
        if "2026" in s:
            return "KBO 2026 입단"
        return "미입단"

    return status.map(_map)


def build_pitchers_2027() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "board_2027_pitchers.csv")
    pct_100_cols = [
        "pred_kbo_k_pct", "k_pct_lo90", "k_pct_hi90",
        "pred_kbo_bb_pct", "bb_pct_lo90", "bb_pct_hi90",
        "pred_kbo_k_bb_pct", "prob_kbo_above_avg", "prob_kbo_ace",
        "fb_whiff_pct", "best_sec_whiff_pct", "ff_usage_pct",
        "pct_85p_starts", "pct_5ip_starts", "pct_6ip_starts",
    ]
    pct_unit_cols = ["mlb_share", "aa_share", "pcl_share", "pre_k_pct", "pre_bb_pct", "pre_k_bb_pct", "pre_gb_rate", "pre_gs_share"]
    df = _scale_100_to_unit(df, pct_100_cols)

    df["candidate_group"] = _realistic_group(df["roster_tier"])
    df["kbo_signed_group"] = _signed_bucket(df["kbo_signed_status"])
    df["kbo_signed_status"] = df["kbo_signed_status"].fillna("")

    realistic_mask = df["candidate_group"] == "현실적 후보 (FA·4A)"
    df["realistic_rank"] = np.nan
    df.loc[realistic_mask, "realistic_rank"] = (
        df.loc[realistic_mask, "pred_kbo_fip_minus"].rank(method="min", ascending=True).astype(int)
    )
    df["fip_top_pct"] = df["pred_kbo_fip_minus"].rank(ascending=True, pct=True)
    df["velo_top_pct"] = df["fb_velo_kmh"].rank(ascending=False, pct=True)

    keep = [
        "rank", "realistic_rank", "mlbam_id", "name_en",
        "candidate_group", "roster_tier", "kbo_feasibility", "kbo_signed_group", "kbo_signed_status",
        "current_org", "last_tx_date", "debut_age", "pitch_hand", "hand_ko",
        "pred_kbo_fip_minus", "fip_minus_lo90", "fip_minus_hi90", "fip_pi90_width",
        "pred_kbo_fip_2025eq", "prob_kbo_above_avg", "prob_kbo_ace", "fip_top_pct",
        "pred_kbo_k_pct", "k_pct_lo90", "k_pct_hi90",
        "pred_kbo_bb_pct", "bb_pct_lo90", "bb_pct_hi90", "pred_kbo_k_bb_pct",
        "pi90_signal", "archetype", "stamina_grade",
        "pre_tot_ip", "pre_mlb_ip", "pre_aaa_ip", "pre_aa_ip",
        "mlb_share", "aa_share", "pcl_share",
        "pre_era_raw", "pre_fip_raw", "pre_era_minus", "pre_fip_minus",
        "pre_k_pct", "pre_bb_pct", "pre_k_bb_pct", "pre_hr9", "pre_gb_rate", "pre_gs_share",
        "primary_fb_type", "fb_velo_mph", "fb_velo_kmh", "velo_top_pct",
        "fb_spin_rpm", "fb_ivb_in", "fb_hb_arm_in", "fb_whiff_pct", "avg_ext_ft",
        "ff_usage_pct", "ff_ivb_in", "effective_pitch_count",
        "best_sec_pitch", "best_sec_spin_rpm", "best_sec_ivb_in", "best_sec_hb_in", "best_sec_whiff_pct",
        "ip_latest", "gs_latest", "gs_3y_tot", "ip_3y_avg",
        "ip_per_start", "pitches_per_start", "pct_5ip_starts", "pct_6ip_starts", "pct_85p_starts",
        "late_velo_delta_kmh", "recent_level", "recent_fip_latest", "recent_fip_delta_1y",
        "arsenal_summary", "kbo_comps", "scouting_pros", "scouting_cons", "improvement_plan",
    ]
    pct_cols = set(pct_100_cols + pct_unit_cols + ["fip_top_pct", "velo_top_pct"])
    return df[keep], pct_cols


def build_arsenal_2027(pitchers_df: pd.DataFrame) -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "pitcher_arsenal_2027.csv")
    pct_100_cols = ["usage_pct", "whiff_pct"]
    df = _scale_100_to_unit(df, pct_100_cols)

    meta = pitchers_df[["mlbam_id", "candidate_group", "hand_ko", "kbo_signed_group", "pred_kbo_fip_minus"]].drop_duplicates("mlbam_id")
    df = df.merge(meta, on="mlbam_id", how="left")

    keep = [
        "mlbam_id", "name_en", "candidate_group", "roster_tier", "hand_ko", "kbo_signed_group",
        "pred_kbo_fip_minus", "pitch_type", "pitch_name_ko", "arsenal_level",
        "pitches", "total_pitches", "usage_pct",
        "avg_speed_mph", "avg_speed_kmh", "avg_spin_rpm",
        "ivb_in", "hb_arm_in", "ivb_cm", "hb_arm_cm", "avg_ext_ft",
        "swings", "whiffs", "whiff_pct",
    ]
    return df[keep], set(pct_100_cols)


def build_batters_2027() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "board_2027_batters.csv")
    pct_100_cols = [
        "pred_kbo_k_pct", "k_pct_lo90", "k_pct_hi90", "prob_k_under22",
        "pred_kbo_bb_pct", "bb_pct_lo90", "bb_pct_hi90", "prob_bb_over9",
        "hard_hit_pct", "barrel_pct", "sweet_spot_pct",
        "pull_pct", "cent_pct", "oppo_pct", "pull_air_pct",
        "gb_pct_trk", "ld_pct_trk", "fb_pct_trk",
    ]
    pct_unit_cols = ["mlb_share", "aa_share", "pcl_share", "pre_k_pct", "pre_bb_pct", "pre_gb_rate", "def_fld_pct"]
    df = _scale_100_to_unit(df, pct_100_cols)

    df["candidate_group"] = _realistic_group(df["roster_tier"])
    df["kbo_signed_group"] = _signed_bucket(df["kbo_signed_status"])
    df["kbo_signed_status"] = df["kbo_signed_status"].fillna("")

    realistic_mask = df["candidate_group"] == "현실적 후보 (FA·4A)"
    df["realistic_rank"] = np.nan
    df.loc[realistic_mask, "realistic_rank"] = (
        df.loc[realistic_mask, "pre_ops_plus"].rank(method="min", ascending=False).astype(int)
    )
    df["ops_top_pct"] = df["pre_ops_plus"].rank(ascending=False, pct=True)
    df["ev_top_pct"] = df["avg_ev_kmh"].rank(ascending=False, pct=True)

    keep = [
        "rank_us_ops_plus", "realistic_rank", "mlbam_id", "name_en",
        "candidate_group", "roster_tier", "kbo_feasibility", "kbo_signed_group", "kbo_signed_status",
        "current_org", "last_tx_date", "debut_age", "bat_side", "hand_ko",
        "primary_pos", "pos_group", "playable_positions", "is_multi_pos", "def_innings_latest", "def_fld_pct", "pos_summary",
        "pre_ops_plus", "pre_ops_raw", "ops_top_pct",
        "pred_kbo_k_pct", "k_pct_lo90", "k_pct_hi90", "prob_k_under22",
        "pred_kbo_bb_pct", "bb_pct_lo90", "bb_pct_hi90", "prob_bb_over9",
        "pred_kbo_iso", "ref_ops_plus", "ref_ops_lo90", "ref_ops_hi90", "discipline_index",
        "pi90_signal", "archetype", "spray_type",
        "pre_tot_pa", "pre_mlb_pa", "pre_aaa_pa", "pre_aa_pa",
        "mlb_share", "aa_share", "pcl_share",
        "pre_k_pct", "pre_bb_pct", "pre_iso", "pre_gb_rate",
        "n_bip_tracked", "avg_ev_mph", "avg_ev_kmh", "ev_top_pct", "ev90_mph", "max_ev_kmh",
        "hard_hit_pct", "barrel_pct", "sweet_spot_pct", "avg_la",
        "pull_pct", "cent_pct", "oppo_pct", "pull_air_pct",
        "gb_pct_trk", "ld_pct_trk", "fb_pct_trk",
        "recent_level", "recent_ops_latest", "recent_ops_delta_1y",
        "kbo_comps", "scouting_pros", "scouting_cons", "improvement_plan",
    ]
    pct_cols = set(pct_100_cols + pct_unit_cols + ["ops_top_pct", "ev_top_pct"])
    return df[keep], pct_cols


def build_league_env() -> tuple[pd.DataFrame, set[str]]:
    bat = pd.read_csv(EXPORTS_DIR / "league_env_batting.csv")
    pit = pd.read_csv(EXPORTS_DIR / "league_env_pitching.csv")
    df = bat.merge(
        pit[["season", "level", "league_group", "lg_era", "lg_k_bb_pct", "lg_hr9"]],
        on=["season", "level", "league_group"],
        how="outer",
    )
    label_map = {
        "PCL": "AAA-PCL (고지대·타자 친화)",
        "IL": "AAA-IL (균형 환경)",
        "MLB": "MLB",
        "AA": "AA",
        "KBO": "KBO",
    }
    df["league_label"] = df["league_group"].map(lambda x: label_map.get(str(x), str(x)))
    df = df.sort_values(["season", "league_group"]).reset_index(drop=True)
    pct_cols = {"lg_k_pct", "lg_bb_pct", "lg_k_bb_pct"}
    return df, pct_cols


def build_val_2026_pitchers() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "val_2026_blind_pitchers.csv")
    pct_100_cols = ["pred_kbo_k_pct", "act_k_pct", "pred_kbo_bb_pct", "act_bb_pct"]
    pct_unit_cols = ["k_pct", "bb_pct", "k_bb_pct", "pre_k_pct", "pre_bb_pct", "mlb_share", "aa_share", "pcl_share"]
    df = _scale_100_to_unit(df, pct_100_cols)
    df["qual_40ip"] = np.where(df["ip"] >= 40, "40IP+ (검증 표본)", "40IP 미만")
    df["fip_err"] = df["fip_minus"] - df["pred_kbo_fip_minus"]
    keep = [
        "kbo_player_id", "mlbam_id", "player_name_ko", "name_en", "team_name", "player_group",
        "qual_40ip", "in_board_2026", "board_rank", "g", "qs", "ip",
        "era", "fip", "era_minus", "fip_minus", "pred_kbo_fip_minus", "fip_lo90", "fip_hi90", "fip_in90", "fip_err",
        "act_k_pct", "pred_kbo_k_pct", "k_in90", "act_bb_pct", "pred_kbo_bb_pct", "bb_in90",
        "pre_tot_ip", "pre_era_raw", "pre_fip_minus", "pcl_share", "mlb_share", "debut_age",
    ]
    return df[keep], set(pct_100_cols + pct_unit_cols)


def build_val_2026_batters() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "val_2026_blind_batters.csv")
    pct_100_cols = [
        "pred_kbo_k_pct", "k_lo90", "k_hi90", "act_k_pct",
        "pred_kbo_bb_pct", "bb_lo90", "bb_hi90", "act_bb_pct",
    ]
    pct_unit_cols = ["k_pct", "bb_pct", "pre_k_pct", "pre_bb_pct", "mlb_share", "aa_share", "pcl_share"]
    df = _scale_100_to_unit(df, pct_100_cols)
    df["qual_100pa"] = np.where(df["pa"] >= 100, "100PA+ (검증 표본)", "100PA 미만")
    keep = [
        "kbo_player_id", "mlbam_id", "player_name_ko", "name_en", "team_name", "player_group",
        "qual_100pa", "in_board_2026", "board_rank", "g", "pa", "hr",
        "avg", "obp", "slg", "ops", "ops_plus", "pre_ops_raw", "pre_ops_plus",
        "act_k_pct", "pred_kbo_k_pct", "k_lo90", "k_hi90", "k_in90",
        "act_bb_pct", "pred_kbo_bb_pct", "bb_lo90", "bb_hi90", "bb_in90",
        "iso", "pre_iso", "pre_tot_pa", "pcl_share", "mlb_share", "debut_age",
    ]
    return df[keep], set(pct_100_cols + pct_unit_cols)


def build_hist_pitchers() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "historical_foreign_pitchers.csv")
    pct_100_cols = [
        "oof_pred_k_pct", "oof_k_pct_lo90", "oof_k_pct_hi90",
        "oof_pred_bb_pct", "oof_bb_pct_lo90", "oof_bb_pct_hi90",
    ]
    pct_unit_cols = ["kbo_k_pct", "kbo_bb_pct", "kbo_k_bb_pct", "pre_k_pct", "pre_bb_pct", "pre_k_bb_pct", "mlb_share", "aa_share", "pcl_share"]
    df = _scale_100_to_unit(df, pct_100_cols)
    df["pcl_group"] = np.where(df["pcl_share"] >= 0.5, "PCL 비중 ≥50%", "IL·MLB·기타")
    keep = [
        "debut_season", "kbo_player_id", "mlbam_id", "player_name_ko", "name_en", "kbo_team",
        "kbo_ip", "kbo_era", "kbo_fip", "kbo_era_minus", "kbo_fip_minus",
        "kbo_k_pct", "kbo_bb_pct", "kbo_k_bb_pct",
        "pre_tot_ip", "pre_era_raw", "pre_era_minus", "pre_fip_minus",
        "pre_k_pct", "pre_bb_pct", "pcl_share", "mlb_share", "pcl_group", "debut_age",
        "oof_pred_fip_minus", "oof_lo90", "oof_hi90",
        "oof_pred_k_pct", "oof_pred_bb_pct",
    ]
    return df[keep], set(pct_100_cols + pct_unit_cols)


def build_hist_batters() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "historical_foreign_batters.csv")
    pct_100_cols = [
        "oof_pred_k_pct", "oof_k_pct_lo90", "oof_k_pct_hi90",
        "oof_pred_bb_pct", "oof_bb_pct_lo90", "oof_bb_pct_hi90",
    ]
    pct_unit_cols = ["kbo_k_pct", "kbo_bb_pct", "pre_k_pct", "pre_bb_pct", "mlb_share", "aa_share", "pcl_share"]
    df = _scale_100_to_unit(df, pct_100_cols)
    df["pcl_group"] = np.where(df["pcl_share"] >= 0.5, "PCL 비중 ≥50%", "IL·MLB·기타")
    keep = [
        "debut_season", "kbo_player_id", "mlbam_id", "player_name_ko", "name_en", "kbo_team",
        "kbo_pa", "kbo_hr", "kbo_ops", "kbo_ops_plus", "kbo_k_pct", "kbo_bb_pct", "kbo_iso",
        "pre_tot_pa", "pre_ops_raw", "pre_ops_plus", "pre_k_pct", "pre_bb_pct", "pre_iso",
        "pcl_share", "mlb_share", "pcl_group", "debut_age",
        "oof_pred_ops_plus", "oof_pred_k_pct", "oof_pred_bb_pct",
    ]
    return df[keep], set(pct_100_cols + pct_unit_cols)


def build_pi90_backtest() -> tuple[pd.DataFrame, set[str]]:
    df = pd.read_csv(EXPORTS_DIR / "val_pi90_backtest.csv")
    return df, set()


def _write_sheet(wb: openpyxl.Workbook, title: str, df: pd.DataFrame, pct_cols: set[str]) -> None:
    ws = wb.create_sheet(title=title)
    header_fill = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
    header_font = Font(name="Malgun Gothic", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Malgun Gothic", size=10)

    cols = list(df.columns)
    ws.append(cols)
    for col_idx, col_name in enumerate(cols, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in df.itertuples(index=False, name=None):
        clean_row = [None if (isinstance(v, float) and np.isnan(v)) else v for v in row]
        ws.append(clean_row)

    for col_idx, col_name in enumerate(cols, start=1):
        is_pct = col_name in pct_cols
        max_len = len(col_name)
        for row_idx in range(2, len(df) + 2):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            if is_pct and cell.value is not None:
                cell.number_format = "0.0%"
            val_len = len(str(cell.value)) if cell.value is not None else 0
            if val_len > max_len:
                max_len = min(val_len, 38)
        ws.column_dimensions[get_column_letter(col_idx)].width = max(10, min(max_len + 3, 40))

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(df) + 1}"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pitchers_df, pit_pct = build_pitchers_2027()
    arsenal_df, ars_pct = build_arsenal_2027(pitchers_df)
    batters_df, bat_pct = build_batters_2027()
    env_df, env_pct = build_league_env()
    val_p26, vp26_pct = build_val_2026_pitchers()
    val_b26, vb26_pct = build_val_2026_batters()
    hist_p, hp_pct = build_hist_pitchers()
    hist_b, hb_pct = build_hist_batters()
    pi90_df, pi90_pct = build_pi90_backtest()

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    sheets = [
        ("Pitchers_2027", pitchers_df, pit_pct),
        ("Arsenal_2027", arsenal_df, ars_pct),
        ("Batters_2027", batters_df, bat_pct),
        ("League_Env", env_df, env_pct),
        ("Val_2026_Pitchers", val_p26, vp26_pct),
        ("Val_2026_Batters", val_b26, vb26_pct),
        ("Hist_Pitchers", hist_p, hp_pct),
        ("Hist_Batters", hist_b, hb_pct),
        ("PI90_Backtest", pi90_df, pi90_pct),
    ]
    for title, frame, pcols in sheets:
        _write_sheet(wb, title, frame, pcols)

    wb.save(OUT_XLSX)
    size_kb = os.path.getsize(OUT_XLSX) / 1024
    print(f"SAVED {OUT_XLSX} ({size_kb:.1f} KB)")
    for title, frame, _ in sheets:
        print(f"  - {title}: {len(frame)} rows x {len(frame.columns)} cols")


if __name__ == "__main__":
    main()
