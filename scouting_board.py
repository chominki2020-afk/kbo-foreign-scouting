"""
2026 KBO 외국인 선수 영입 후보 스카우팅 보드 및 Tableau/BI 연계 마트 CSV 생성기.

- 투수: 검증을 통과한 2단계 스킬 분해 KBO FIP- [90% 구간] + 예상 K%·BB%·K-BB% + 과거 유사 KBO 외국인 투수 Top 3
- 타자: 검증된 KBO K%(r=0.604)·BB%(r=0.312) [90% 구간] + PCL 보정 OPS+ + 타자 유형 + 과거 유사 KBO 외국인 타자 Top 3
        (종합 OPS+는 선발 편향으로 예측 한계가 크므로 참고 구간으로만 표시)

실행:
  python scouting_board.py
"""
import os
import pickle
import sqlite3

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

import build_translation as T

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "data", "kbo_scouting.db")
EXPORTS_DIR = os.path.join(ROOT, "exports")
RESULTS_DIR = os.path.join(ROOT, "results")
MODEL_PATH = os.path.join(ROOT, "translation_model.pkl")


def _find_comps(cand_df, hist_df, feat_cols, fmt_fn, k=3):
    """입단 전 미국 스킬 프로파일의 표준화 유클리드 거리로 과거 KBO 외국인 선수 Top-k 유사 사례 탐색"""
    med = hist_df[feat_cols].median()
    Xh = hist_df[feat_cols].fillna(med).to_numpy(float)
    Xc = cand_df[feat_cols].fillna(med).to_numpy(float)
    sc = StandardScaler().fit(Xh)
    Zh, Zc = sc.transform(Xh), sc.transform(Xc)

    comps_list = []
    for i in range(len(cand_df)):
        dists = np.sqrt(((Zh - Zc[i]) ** 2).sum(axis=1))
        top_ix = np.argsort(dists)[:k]
        comps_list.append(" / ".join(fmt_fn(hist_df.iloc[j]) for j in top_ix))
    return comps_list


def _bat_archetype(k_pct, bb_pct, iso):
    if k_pct <= 0.175 and bb_pct >= 0.095:
        return "컨택·출루형"
    if k_pct <= 0.18:
        return "컨택형"
    if iso >= 0.21 and k_pct >= 0.24:
        return "파워형(삼진 주의)"
    if iso >= 0.20:
        return "중장거리 파워형"
    if bb_pct >= 0.105:
        return "출루형"
    return "밸런스형"


def _pit_archetype(k_pct, bb_pct, gb_rate):
    if k_pct >= 0.24 and bb_pct <= 0.085:
        return "탈삼진·제구 에이스형"
    if k_pct >= 0.23:
        return "탈삼진 파워형"
    if bb_pct <= 0.075:
        return "제구·이닝이터형"
    if pd.notna(gb_rate) and gb_rate >= 0.50:
        return "땅볼 유도형"
    return "균형형"


def main():
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    with open(MODEL_PATH, "rb") as f:
        bundle = pickle.load(f)
    con = sqlite3.connect(DB_PATH)

    cand_b = T.prep_df(pd.read_sql("SELECT * FROM v_candidates_2026_bat", con), "B")
    cand_p = T.prep_df(pd.read_sql("SELECT * FROM v_candidates_2026_pit", con), "P")
    hist_b = T.prep_df(pd.read_sql("SELECT * FROM v_panel_batters", con), "B")
    hist_p = T.prep_df(pd.read_sql("SELECT * FROM v_panel_pitchers", con), "P")
    kbo_b_env = pd.read_sql("SELECT season, 'KBO' AS level, 'KBO' AS league_group, lg_ops, lg_iso, lg_k_pct, lg_bb_pct FROM v_kbo_bat_env", con)
    us_b_env = pd.read_sql("SELECT season, level, league_group, lg_ops, lg_iso, lg_k_pct, lg_bb_pct FROM v_us_bat_env WHERE league_group != 'MEX'", con)
    kbo_p_env = pd.read_sql("SELECT season, 'KBO' AS level, 'KBO' AS league_group, lg_era, lg_k_pct, lg_bb_pct, lg_k_bb_pct, lg_hr9 FROM v_kbo_pit_env", con)
    us_p_env = pd.read_sql("SELECT season, level, league_group, lg_era, lg_k_pct, lg_bb_pct, lg_k_bb_pct, lg_hr9 FROM v_us_pit_env WHERE league_group != 'MEX'", con)
    con.close()

    # 1) 2026 투수 영입 보드 (2단계 스킬 분해 FIP- + 90% 구간 + 예상 K%/BB%/K-BB%)
    fip_p, fip_sd = T.predict_2stage_pit(bundle["pit"]["fip_minus_2s"], cand_p)
    fip_m2, _ = T.predict_from_fit(bundle["pit"]["fip_minus_m2"], cand_p)
    pk, pk_sd = T.predict_from_fit(bundle["pit"]["k_pct"], cand_p)
    pb, pb_sd = T.predict_from_fit(bundle["pit"]["bb_pct"], cand_p)
    pkbb, pkbb_sd = T.predict_from_fit(bundle["pit"]["k_bb_pct"], cand_p)

    # 2025 KBO 리그 평균 ERA 기준으로 참고용 예상 FIP 환산
    kbo_era_2025 = float(kbo_p_env.loc[kbo_p_env["season"] == 2025, "lg_era"].iloc[0])
    cand_p["pred_kbo_fip_minus"] = np.round(fip_p, 1)
    cand_p["fip_minus_lo90"] = np.round(fip_p - 1.645 * fip_sd, 1)
    cand_p["fip_minus_hi90"] = np.round(fip_p + 1.645 * fip_sd, 1)
    cand_p["pred_kbo_fip_2025eq"] = np.round(kbo_era_2025 * fip_p / 100.0, 2)
    cand_p["pred_fip_minus_m2"] = np.round(fip_m2, 1)
    cand_p["pred_kbo_k_pct"] = np.round(pk * 100, 1)
    cand_p["k_pct_lo90"] = np.round((pk - 1.645 * pk_sd) * 100, 1)
    cand_p["k_pct_hi90"] = np.round((pk + 1.645 * pk_sd) * 100, 1)
    cand_p["pred_kbo_bb_pct"] = np.round(pb * 100, 1)
    cand_p["bb_pct_lo90"] = np.round((pb - 1.645 * pb_sd) * 100, 1)
    cand_p["bb_pct_hi90"] = np.round((pb + 1.645 * pb_sd) * 100, 1)
    cand_p["pred_kbo_k_bb_pct"] = np.round(pkbb * 100, 1)
    cand_p["archetype"] = [
        _pit_archetype(k, b, gb) for k, b, gb in zip(pk, pb, cand_p["pre_gb_rate"])
    ]
    pit_comp_cols = ["pre_fip_minus", "pre_k_pct", "pre_bb_pct", "pre_gb_rate", "mlb_share", "debut_age"]
    hist_p_ref = hist_p[hist_p["kbo_ip"] >= 40].reset_index(drop=True)
    cand_p["kbo_comps"] = _find_comps(
        cand_p, hist_p_ref, pit_comp_cols,
        lambda r: f"{r['player_name_ko']}({int(r['debut_season'])}, FIP-{r['kbo_fip_minus']:.0f}, ERA {r['kbo_era']:.2f})",
    )
    cand_p = cand_p.sort_values("pred_kbo_fip_minus", ascending=True).reset_index(drop=True)
    cand_p.insert(0, "rank", np.arange(1, len(cand_p) + 1))

    # 2) 2026 타자 영입 보드 (검증된 K%·BB% 전환 + PCL 보정 OPS+ 중심)
    bk, bk_sd = T.predict_from_fit(bundle["bat"]["k_pct"], cand_b)
    bbb, bbb_sd = T.predict_from_fit(bundle["bat"]["bb_pct"], cand_b)
    biso, biso_sd = T.predict_from_fit(bundle["bat"]["iso"], cand_b)
    bops, bops_sd = T.predict_from_fit(bundle["bat"]["ops_plus"], cand_b)

    cand_b["pred_kbo_k_pct"] = np.round(bk * 100, 1)
    cand_b["k_pct_lo90"] = np.round((bk - 1.645 * bk_sd) * 100, 1)
    cand_b["k_pct_hi90"] = np.round((bk + 1.645 * bk_sd) * 100, 1)
    cand_b["pred_kbo_bb_pct"] = np.round(bbb * 100, 1)
    cand_b["bb_pct_lo90"] = np.round((bbb - 1.645 * bbb_sd) * 100, 1)
    cand_b["bb_pct_hi90"] = np.round((bbb + 1.645 * bbb_sd) * 100, 1)
    cand_b["pred_kbo_iso"] = np.round(biso, 3)
    cand_b["ref_ops_plus"] = np.round(bops, 1)
    cand_b["ref_ops_lo90"] = np.round(bops - 1.645 * bops_sd, 1)
    cand_b["ref_ops_hi90"] = np.round(bops + 1.645 * bops_sd, 1)
    # 검증된 선구안(BB% - 0.5*K%) + PCL 보정 OPS+ 결합 탐색 지수 (단일 OPS+ 예측 대신 후보 필터링용)
    cand_b["discipline_index"] = np.round((bbb - 0.5 * bk) * 100, 2)
    cand_b["archetype"] = [
        _bat_archetype(k, b, iso) for k, b, iso in zip(bk, bbb, biso)
    ]
    bat_comp_cols = ["pre_ops_plus", "pre_k_pct_diff", "pre_bb_pct_diff", "pre_iso_diff", "mlb_share", "debut_age"]
    hist_b_ref = hist_b[hist_b["kbo_pa"] >= 100].reset_index(drop=True)
    cand_b["kbo_comps"] = _find_comps(
        cand_b, hist_b_ref, bat_comp_cols,
        lambda r: f"{r['player_name_ko']}({int(r['debut_season'])}, OPS+{r['kbo_ops_plus']:.0f}, K {r['kbo_k_pct']*100:.0f}%)",
    )
    cand_b = cand_b.sort_values(["pre_ops_plus", "discipline_index"], ascending=[False, False]).reset_index(drop=True)
    cand_b.insert(0, "rank_us_ops_plus", np.arange(1, len(cand_b) + 1))

    # 3) 과거 외국인 패널 + OOF 예측 병합 (Tableau 검증 대시보드용)
    oof_b = pd.read_csv(os.path.join(RESULTS_DIR, "oof_batters.csv"))[["kbo_player_id", "pred", "lo90", "hi90"]].rename(
        columns={"pred": "oof_pred_ops_plus", "lo90": "oof_lo90", "hi90": "oof_hi90"})
    oof_p = pd.read_csv(os.path.join(RESULTS_DIR, "oof_pitchers.csv"))[["kbo_player_id", "pred", "lo90", "hi90"]].rename(
        columns={"pred": "oof_pred_fip_minus", "lo90": "oof_lo90", "hi90": "oof_hi90"})
    hist_b_exp = hist_b.merge(oof_b, on="kbo_player_id", how="left")
    hist_p_exp = hist_p.merge(oof_p, on="kbo_player_id", how="left")

    # 4) 저장 (UTF-8-SIG: Excel·Tableau 한글 호환)
    cand_p.to_csv(os.path.join(EXPORTS_DIR, "board_2026_pitchers.csv"), index=False, encoding="utf-8-sig")
    cand_b.to_csv(os.path.join(EXPORTS_DIR, "board_2026_batters.csv"), index=False, encoding="utf-8-sig")
    hist_p_exp.to_csv(os.path.join(EXPORTS_DIR, "historical_foreign_pitchers.csv"), index=False, encoding="utf-8-sig")
    hist_b_exp.to_csv(os.path.join(EXPORTS_DIR, "historical_foreign_batters.csv"), index=False, encoding="utf-8-sig")
    pd.concat([kbo_b_env, us_b_env], ignore_index=True).to_csv(
        os.path.join(EXPORTS_DIR, "league_env_batting.csv"), index=False, encoding="utf-8-sig")
    pd.concat([kbo_p_env, us_p_env], ignore_index=True).to_csv(
        os.path.join(EXPORTS_DIR, "league_env_pitching.csv"), index=False, encoding="utf-8-sig")

    print(f"스카우팅 보드 및 Tableau 마트 저장 완료 ({EXPORTS_DIR}/):")
    print(f"  - 2026 투수 후보 {len(cand_p)}명 / 타자 후보 {len(cand_b)}명")
    print("\n=== 2026 KBO 투수 영입 후보 Top 10 (2단계 스킬 분해 KBO FIP- 순) ===")
    print(cand_p[["rank", "name_en", "debut_age", "pred_kbo_fip_minus", "fip_minus_lo90", "fip_minus_hi90",
                  "pred_kbo_k_pct", "pred_kbo_bb_pct", "pcl_share", "mlb_share", "archetype"]].head(10).to_string(index=False))
    print("\n=== 2026 KBO 타자 영입 후보 Top 10 (PCL 보정 OPS+ + 검증된 K%·BB% 전환) ===")
    print(cand_b[["rank_us_ops_plus", "name_en", "debut_age", "pre_ops_plus", "pred_kbo_k_pct", "pred_kbo_bb_pct",
                  "pcl_share", "mlb_share", "archetype"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
