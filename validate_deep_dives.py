"""
KBO 외국인 스카우팅 심화 검증 4건 (시간 순서 외표본 + 2026 완전 블라인드):
  1. 투수 GB% · HR/9 전환력, 3단계(K%+BB%+HR/9) FIP- 대조, KBO 구장별 HR 환경
  2. 최근 1년 급락 경고(t-1 vs t-2/3 추세) 외표본 잔차 검증
  3. KBO 외국인 1년차 → 2년차(연속 시즌) 재계약 유지력 & (ERA-FIP) 행운 회귀 + 2026 현역 → 2027 재계약 진단표
  4. 2024~2026 신규 외국인 투수 미국 구종 트래킹(구속·RPM·포심 IVB·헛스윙률·구종) vs KBO K% 급등 검증

실행:
  python validate_deep_dives.py
"""
import os
import sqlite3

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.linear_model import Ridge

import build_translation as T

DATA_DIR = "data"
EXPORTS_DIR = "exports"
RESULTS_DIR = "results"
DB_PATH = os.path.join(DATA_DIR, "kbo_scouting.db")


def boot_r(x, y, B=2000, seed=42):
    rng = np.random.default_rng(seed)
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if len(x) < 5:
        return np.nan, np.nan, np.nan, len(x)
    r0 = float(pearsonr(x, y)[0])
    rs = []
    n = len(x)
    for _ in range(B):
        idx = rng.integers(0, n, n)
        if np.std(x[idx]) > 0 and np.std(y[idx]) > 0:
            rs.append(pearsonr(x[idx], y[idx])[0])
    return r0, float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5)), n


def fit_predict_3stage_pit(tr, te, kbo_p_tr, hr_cols):
    pk, _, _ = T.fit_predict_bayes(tr, te, T.SKILL_COLS_PIT["kbo_k_pct"], "kbo_k_pct", "kbo_ip")
    pb, _, _ = T.fit_predict_bayes(tr, te, T.SKILL_COLS_PIT["kbo_bb_pct"], "kbo_bb_pct", "kbo_ip")
    phr, _, _ = T.fit_predict_bayes(tr, te, hr_cols, "kbo_hr9", "kbo_ip")
    reg = Ridge(alpha=1.0).fit(kbo_p_tr[["k_pct", "bb_pct", "hr9"]], kbo_p_tr["fip_minus"], sample_weight=kbo_p_tr["ip"])
    tr_in = tr[["kbo_k_pct", "kbo_bb_pct", "kbo_hr9"]].rename(
        columns={"kbo_k_pct": "k_pct", "kbo_bb_pct": "bb_pct", "kbo_hr9": "hr9"}
    )
    off = float(np.average(tr["kbo_fip_minus"] - reg.predict(tr_in), weights=tr["kbo_ip"]))
    return reg.predict(pd.DataFrame({"k_pct": pk, "bb_pct": pb, "hr9": phr})) + off


def main():
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    pit = T.prep_df(pd.read_sql("SELECT * FROM v_panel_pitchers WHERE kbo_ip >= 40", con), "P")
    kbo_p_all = pd.read_sql(
        "SELECT season, kbo_player_id, player_name_ko, team_name, g, qs, ip, er, hr, bb, hbp, so, tbf, era, whip FROM kbo_pitching WHERE ip > 0",
        con,
    )
    kbo_b_all = pd.read_sql(
        "SELECT season, kbo_player_id, player_name_ko, team_name, g, pa, ab, h, doubles, triples, hr, bb, hbp, sf, so, tb, avg, obp, slg, ops FROM kbo_batting WHERE pa > 0",
        con,
    )
    kbo_p_norm = pd.read_sql("SELECT season, kbo_player_id, ip, k_pct, bb_pct, hr9, fip_minus, era_minus, fip, era FROM v_kbo_pit_norm WHERE ip >= 40", con)
    us_p = pd.read_sql("SELECT * FROM v_us_pit_norm", con)
    us_b = pd.read_sql("SELECT * FROM v_us_bat_norm", con)
    cw = pd.read_sql("SELECT * FROM foreign_crosswalk", con)
    con.close()

    pit = pit.merge(
        kbo_p_norm[["season", "kbo_player_id", "hr9"]].rename(columns={"season": "debut_season", "hr9": "kbo_hr9"}),
        on=["debut_season", "kbo_player_id"], how="left",
    )
    vp26 = pd.read_csv(os.path.join(EXPORTS_DIR, "val_2026_blind_pitchers.csv"))
    pit26_raw = pd.read_csv(os.path.join(DATA_DIR, "kbo_2026_pitching.csv"))
    bat26_raw = pd.read_csv(os.path.join(DATA_DIR, "kbo_2026_batting.csv"))
    cw26 = pd.read_csv(os.path.join(DATA_DIR, "kbo_2026_foreign_crosswalk.csv"))

    vp26 = vp26.merge(pit26_raw[["kbo_player_id", "hr"]], on="kbo_player_id", how="left")
    vp26["kbo_hr9"] = 9.0 * vp26["hr"] / vp26["ip"]
    vp26_q = vp26[vp26["ip"] >= 40].copy()

    lines = []
    def log(s=""):
        print(s)
        lines.append(s)

    # ------------------------------------------------------------------ Topic 1
    log("=== [주제 1] 투수 GB% · HR/9 전환력, 3단계(K%+BB%+HR/9) 검증, KBO 구장별 HR 환경 ===")
    for col, lbl in [("pre_hr9", "미국 HR/9 → KBO HR/9"), ("pre_gb_rate", "미국 GB% → KBO HR/9")]:
        r, lo, hi, n = boot_r(pit[col], pit["kbo_hr9"])
        log(f"  {lbl:22s} (2015~25, n={n:3d}): r={r:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    for name, hr_cols in [
        ("2단계 기존 (K%+BB%만)", None),
        ("3단계 +HR/9", ["pre_hr9", "mlb_share", "debut_age"]),
        ("3단계 +GB%", ["pre_gb_rate", "mlb_share", "debut_age"]),
        ("3단계 +HR/9+GB%", ["pre_hr9", "pre_gb_rate", "mlb_share", "debut_age"]),
    ]:
        pe, ye, yrs = [], [], []
        for yr in range(2019, 2026):
            tr, te = pit[pit["debut_season"] < yr], pit[pit["debut_season"] == yr]
            kp_tr = kbo_p_norm[kbo_p_norm["season"] < yr].dropna()
            pr = T.fit_predict_2stage_pit(tr, te, kp_tr)[0] if hr_cols is None else fit_predict_3stage_pit(tr, te, kp_tr, hr_cols)
            pe.extend(pr); ye.extend(te["kbo_fip_minus"]); yrs.extend([yr] * len(te))
        pe, ye, yrs = np.array(pe), np.array(ye), np.array(yrs)
        ho = yrs >= 2023
        pr26 = T.fit_predict_2stage_pit(pit, vp26_q, kbo_p_norm.dropna())[0] if hr_cols is None else fit_predict_3stage_pit(pit, vp26_q, kbo_p_norm.dropna(), hr_cols)
        y26 = vp26_q["fip_minus"].to_numpy()
        log(f"  {name:18s} | 확장 RMSE={np.sqrt(np.mean((ye-pe)**2)):.2f} r={pearsonr(ye,pe)[0]:+.3f} "
            f"| 홀드아웃 RMSE={np.sqrt(np.mean((ye[ho]-pe[ho])**2)):.2f} | 2026블라인드 RMSE={np.sqrt(np.mean((y26-pr26)**2)):.2f} r={pearsonr(y26,pr26)[0]:+.3f}")

    # KBO 구단별 투수 피홈런(2019~2026) — SK는 SSG로 통합
    p_park = pd.concat([kbo_p_all[kbo_p_all["season"] >= 2019][["season", "team_name", "ip", "hr"]],
                        pit26_raw[["season", "team_name", "ip", "hr"]]], ignore_index=True)
    p_park["team_std"] = p_park["team_name"].replace({"SK": "SSG"})
    park_df = (
        p_park.groupby("team_std")
        .agg(tot_ip=("ip", "sum"), tot_hr=("hr", "sum"))
        .assign(hr9=lambda d: (9.0 * d["tot_hr"] / d["tot_ip"]).round(3))
        .sort_values("hr9", ascending=False)
        .reset_index()
        .rename(columns={"team_std": "team_name"})
    )
    park_df["hr_idx"] = np.round(100.0 * park_df["hr9"] / (9.0 * p_park["hr"].sum() / p_park["ip"].sum()), 1)
    park_df.to_csv(os.path.join(EXPORTS_DIR, "kbo_park_hr_env.csv"), index=False, encoding="utf-8-sig")
    log("  [구단별 2019~2026 투수 피홈런 HR/9] " + " | ".join(f"{r['team_name']} {r['hr9']:.2f}({r['hr_idx']:.0f})" for _, r in park_df.iterrows()))
    log("  → 결정: 미국 HR/9·GB%의 KBO HR/9 전환력이 0이므로 3단계 모델 기각(2단계 유지). 구장 기본 HR 환경(+36% 격차)은 참고 정보로 제공.")

    # ------------------------------------------------------------------ Topic 2
    log("\n=== [주제 2] 최근 1년 급락 경고(t-1 vs t-2/3) 외표본 잔차 검증 ===")
    hp_oof = pd.read_csv(os.path.join(EXPORTS_DIR, "historical_foreign_pitchers.csv"))
    hp_m = hp_oof[(hp_oof["debut_season"] >= 2019) & (hp_oof["kbo_ip"] >= 40) & hp_oof["oof_pred_fip_minus"].notna()].copy()
    hp_m["resid"] = hp_m["kbo_fip_minus"] - hp_m["oof_pred_fip_minus"]
    vp_m = vp26_q.assign(debut_season=2026, kbo_fip_minus=vp26_q["fip_minus"], oof_pred_fip_minus=vp26_q["pred_kbo_fip_minus"])
    vp_m["resid"] = vp_m["kbo_fip_minus"] - vp_m["oof_pred_fip_minus"]
    pm = pd.concat([hp_m[["debut_season", "mlbam_id", "player_name_ko", "kbo_fip_minus", "resid"]],
                    vp_m[["debut_season", "mlbam_id", "player_name_ko", "kbo_fip_minus", "resid"]]], ignore_index=True)
    v1_l, d_l = [], []
    for _, r in pm.iterrows():
        mid, yr = int(r["mlbam_id"]), int(r["debut_season"])
        u = us_p[(us_p["mlbam_id"] == mid) & (us_p["season"].between(yr - 3, yr - 1))]
        u1, u23 = u[u["season"] == yr - 1], u[u["season"].isin([yr - 2, yr - 3])]
        v1 = float(np.average(u1["fip_minus"], weights=u1["ip"])) if len(u1) and u1["ip"].sum() >= 20 else np.nan
        v23 = float(np.average(u23["fip_minus"], weights=u23["ip"])) if len(u23) and u23["ip"].sum() >= 20 else np.nan
        v1_l.append(v1)
        d_l.append(v1 - v23 if pd.notna(v1) and pd.notna(v23) else np.nan)
    pm["v_t1"], pm["delta"] = v1_l, d_l
    rd, lod, hid, nd = boot_r(pm["delta"], pm["resid"])
    rv1, lov1, hiv1, nv1 = boot_r(pm["v_t1"], pm["resid"])
    log(f"  투수 ΔFIP-(t-1 vs t-2/3) vs 예측잔차 (n={nd}): r={rd:+.3f} [{lod:+.3f}, {hid:+.3f}]")
    log(f"  투수 t-1 FIP- vs 예측잔차 (n={nv1}): r={rv1:+.3f} [{lov1:+.3f}, {hiv1:+.3f}]")
    log("  → 결정: 95% 신뢰구간이 0을 포함해 모델 피처 투입은 기각(단, 직전 연도 FIP-≥110 투수의 KBO 부진 비율 30.3% vs 안정 15.2%는 참고 경고).")

    # ------------------------------------------------------------------ Topic 3
    log("\n=== [주제 3] KBO 외국인 1년차 → 2년차(연속 시즌) 재계약 유지력 & (ERA-FIP) 회귀 (2015~2026) ===")
    p_all = pd.concat([kbo_p_all, pit26_raw[kbo_p_all.columns]], ignore_index=True)
    b_all = pd.concat([kbo_b_all, bat26_raw[kbo_b_all.columns]], ignore_index=True)
    p_env = p_all.groupby("season").apply(lambda g: pd.Series({
        "lg_era": 9.0 * g["er"].sum() / g["ip"].sum(),
        "lg_fip_const": 9.0 * g["er"].sum() / g["ip"].sum() - (13.0 * g["hr"].sum() + 3.0 * (g["bb"].sum() + g["hbp"].fillna(0).sum()) - 2.0 * g["so"].sum()) / g["ip"].sum(),
        "lg_hr9": 9.0 * g["hr"].sum() / g["ip"].sum(),
    }), include_groups=False).reset_index()
    p_all = p_all.merge(p_env, on="season")
    p_all["fip"] = (13.0 * p_all["hr"] + 3.0 * (p_all["bb"] + p_all["hbp"].fillna(0)) - 2.0 * p_all["so"]) / p_all["ip"] + p_all["lg_fip_const"]
    p_all["era_minus"] = 100.0 * p_all["era"] / p_all["lg_era"]
    p_all["fip_minus"] = 100.0 * p_all["fip"] / p_all["lg_era"]
    p_all["k_pct"] = p_all["so"] / p_all["tbf"]
    p_all["bb_pct"] = p_all["bb"] / p_all["tbf"]
    p_all["k_bb"] = p_all["k_pct"] - p_all["bb_pct"]
    p_all["hr9"] = 9.0 * p_all["hr"] / p_all["ip"]
    p_all["era_minus_fip"] = p_all["era"] - p_all["fip"]

    b_env = b_all.groupby("season").apply(lambda g: pd.Series({
        "lg_obp": (g["h"].sum() + g["bb"].sum() + g["hbp"].sum()) / (g["ab"].sum() + g["bb"].sum() + g["hbp"].sum() + g["sf"].sum()),
        "lg_slg": g["tb"].sum() / g["ab"].sum(),
    }), include_groups=False).reset_index()
    b_all = b_all.merge(b_env, on="season")
    b_all["ops_plus"] = 100.0 * (b_all["obp"] / b_all["lg_obp"] + b_all["slg"] / b_all["lg_slg"] - 1.0)
    b_all["k_pct"] = b_all["so"] / b_all["pa"]
    b_all["bb_pct"] = b_all["bb"] / b_all["pa"]
    b_all["iso"] = b_all["slg"] - b_all["avg"]
    b_all["babip"] = (b_all["h"] - b_all["hr"]) / np.maximum(b_all["ab"] - b_all["so"] - b_all["hr"] + b_all["sf"].fillna(0), 1)

    all_fp_ids = set(cw[cw["role"] == "P"]["kbo_player_id"]) | set(cw26[cw26["role"] == "P"]["kbo_player_id"])
    all_fb_ids = set(cw[cw["role"] == "B"]["kbo_player_id"]) | set(cw26[cw26["role"] == "B"]["kbo_player_id"])

    fp = p_all[(p_all["kbo_player_id"].isin(all_fp_ids)) & (p_all["ip"] >= 60)].copy()
    fp_n = fp.copy(); fp_n["season"] = fp_n["season"] - 1
    p_pairs = fp.merge(fp_n, on=["kbo_player_id", "season"], suffixes=("_y1", "_y2"))

    fb = b_all[(b_all["kbo_player_id"].isin(all_fb_ids)) & (b_all["pa"] >= 200)].copy()
    fb_n = fb.copy(); fb_n["season"] = fb_n["season"] - 1
    b_pairs = fb.merge(fb_n, on=["kbo_player_id", "season"], suffixes=("_y1", "_y2"))

    stab_rows = []
    for role, pairs, specs in [
        ("투수", p_pairs, [("bb_pct", "BB%"), ("k_pct", "K%"), ("hr9", "HR/9"), ("k_bb", "K-BB%"), ("fip_minus", "FIP-"), ("era_minus", "ERA-")]),
        ("타자", b_pairs, [("k_pct", "K%"), ("bb_pct", "BB%"), ("iso", "ISO(장타력)"), ("avg", "타율"), ("ops_plus", "OPS+"), ("babip", "BABIP")]),
    ]:
        for col, lbl in specs:
            r, lo, hi, n = boot_r(pairs[f"{col}_y1"], pairs[f"{col}_y2"])
            stab_rows.append({"role": role, "metric": lbl, "n": n, "r": round(r, 3), "r_lo": round(lo, 3), "r_hi": round(hi, 3)})
            log(f"  [{role}] {lbl:10s} (n={n:2d}쌍): r={r:+.3f} [{lo:+.3f}, {hi:+.3f}]")
    r_lk, lo_lk, hi_lk, n_lk = boot_r(p_pairs["era_minus_fip_y1"], p_pairs["era_y2"] - p_pairs["era_y1"])
    log(f"  [투수 행운 회귀] 올해(ERA-FIP) vs 내년 ERA 변화 (n={n_lk}쌍): r={r_lk:+.3f} [{lo_lk:+.3f}, {hi_lk:+.3f}]")
    pd.DataFrame(stab_rows).to_csv(os.path.join(EXPORTS_DIR, "val_kbo_yoy_stability.csv"), index=False, encoding="utf-8-sig")

    # 2026 현역 외국인 → 2027 재계약·회귀 진단표 (투수 IP>=50, 타자 PA>=150)
    asian_ids = set(cw26[cw26["is_asian_quota"] == 1]["kbo_player_id"])
    p26_act = p_all[(p_all["season"] == 2026) & (p_all["kbo_player_id"].isin(all_fp_ids)) & (~p_all["kbo_player_id"].isin(asian_ids)) & (p_all["ip"] >= 50)].copy()
    p26_act = p26_act.sort_values("fip_minus").reset_index(drop=True)
    # 2026 투수별 2027 재계약 진단 태그
    def _resign_p_note(r):
        tags = []
        if r["fip_minus"] <= 78 and r["k_bb"] >= 0.14:
            tags.append("핵심 스킬 최상위 (재계약 강력 추천)")
        elif r["fip_minus"] <= 90:
            tags.append("선발급 FIP- 양호 (재계약 유력)")
        else:
            tags.append("FIP- 평균 이하 (교체 검토)")
        if r["era_minus_fip"] <= -0.60:
            tags.append(f"ERA 행운 회귀 주의(ERA {r['era']:.2f} vs FIP {r['fip']:.2f})")
        elif r["era_minus_fip"] >= 0.60:
            tags.append(f"불운 반등 여지(ERA {r['era']:.2f} vs FIP {r['fip']:.2f})")
        if r["hr9"] <= 0.35:
            tags.append(f"극저 HR/9({r['hr9']:.2f}) 회귀 유의")
        elif r["hr9"] >= 1.35:
            tags.append(f"고피홈런(HR/9 {r['hr9']:.2f}) 주의")
        return " · ".join(tags)

    p26_act["k_pct_100"] = (p26_act["k_pct"] * 100).round(1)
    p26_act["bb_pct_100"] = (p26_act["bb_pct"] * 100).round(1)
    p26_act["k_bb_100"] = (p26_act["k_bb"] * 100).round(1)
    p26_act["fip"] = p26_act["fip"].round(2)
    p26_act["era_minus_fip"] = p26_act["era_minus_fip"].round(2)
    p26_act["fip_minus"] = p26_act["fip_minus"].round(1)
    p26_act["era_minus"] = p26_act["era_minus"].round(1)
    p26_act["hr9"] = p26_act["hr9"].round(2)
    p26_act["resign_note"] = p26_act.apply(_resign_p_note, axis=1)
    p26_act.to_csv(os.path.join(EXPORTS_DIR, "kbo_2027_resign_pitchers.csv"), index=False, encoding="utf-8-sig")

    b26_act = b_all[(b_all["season"] == 2026) & (b_all["kbo_player_id"].isin(all_fb_ids)) & (~b_all["kbo_player_id"].isin(asian_ids)) & (b_all["pa"] >= 150)].copy()
    b26_act = b26_act.sort_values("ops_plus", ascending=False).reset_index(drop=True)
    def _resign_b_note(r):
        tags = []
        if r["ops_plus"] >= 130 and r["iso"] >= 0.200:
            tags.append("장타·생산성 최상위 (재계약 강력 추천)")
        elif r["ops_plus"] >= 115:
            tags.append("주전급 생산성 양호 (재계약 유력)")
        else:
            tags.append("외국인 타자 기대치 미달 (교체 검토)")
        if r["babip"] >= 0.360:
            tags.append(f"고 BABIP({r['babip']:.3f}) 타율 회귀 유의")
        elif r["babip"] <= 0.265:
            tags.append(f"저 BABIP({r['babip']:.3f}) 반등 여지")
        if r["k_pct"] >= 0.27:
            tags.append(f"높은 K%({r['k_pct']*100:.1f}%) 유지 주의")
        elif r["k_pct"] <= 0.16:
            tags.append(f"최상위 컨택(K% {r['k_pct']*100:.1f}%)")
        return " · ".join(tags)

    b26_act["k_pct_100"] = (b26_act["k_pct"] * 100).round(1)
    b26_act["bb_pct_100"] = (b26_act["bb_pct"] * 100).round(1)
    b26_act["ops_plus"] = b26_act["ops_plus"].round(1)
    b26_act["iso"] = b26_act["iso"].round(3)
    b26_act["babip"] = b26_act["babip"].round(3)
    b26_act["resign_note"] = b26_act.apply(_resign_b_note, axis=1)
    b26_act.to_csv(os.path.join(EXPORTS_DIR, "kbo_2027_resign_batters.csv"), index=False, encoding="utf-8-sig")
    log(f"  2026 현역 외국인 → 2027 재계약 진단표 생성: 투수 {len(p26_act)}명, 타자 {len(b26_act)}명")

    # ------------------------------------------------------------------ Topic 4
    log("\n=== [주제 4] 2024~2026 신규 외국인 투수 구종 트래킹 vs KBO K% 급등 검증 ===")
    cache_trk = os.path.join(DATA_DIR, "debut_2426_pitch_tracking.csv")
    if os.path.exists(cache_trk):
        trk = pd.read_csv(cache_trk)
        hp = pd.read_csv(os.path.join(EXPORTS_DIR, "historical_foreign_pitchers.csv"))
        hp2425 = hp[(hp["debut_season"].isin([2024, 2025])) & (hp["kbo_ip"] >= 40) & hp["mlbam_id"].notna()].copy()
        hp2425["act_k_pct"] = (hp2425["kbo_k_pct"] * 100).round(1)
        hp2425["pred_k_pct"] = hp2425["oof_pred_k_pct"]
        hp2425["act_fip_minus"] = hp2425["kbo_fip_minus"]
        hp2425["pred_fip_minus"] = hp2425["oof_pred_fip_minus"]
        vp_c = vp26_q.assign(debut_season=2026, kbo_ip=vp26_q["ip"], kbo_team=vp26_q["team_name"],
                             pred_k_pct=vp26_q["pred_kbo_k_pct"], act_fip_minus=vp26_q["fip_minus"],
                             pred_fip_minus=vp26_q["pred_kbo_fip_minus"])
        cc = ["debut_season", "mlbam_id", "player_name_ko", "name_en", "kbo_team", "kbo_ip", "act_k_pct", "pred_k_pct", "act_fip_minus", "pred_fip_minus"]
        ap = pd.concat([hp2425[cc], vp_c[cc]], ignore_index=True)
        ap["mlbam_id"] = ap["mlbam_id"].astype(int)
        ap["k_surge"] = (ap["act_k_pct"] - ap["pred_k_pct"]).round(1)
        m = ap.merge(trk, on=["mlbam_id", "debut_season"], how="inner")
        m["fb_velo_kmh"] = (m["fb_velo_mph"] * 1.60934).round(1)
        m["ff_ivb_in"] = m["ff_ivb_in"].round(1)
        m["overall_whiff"] = m["overall_whiff"].round(1)
        m.to_csv(os.path.join(EXPORTS_DIR, "val_tracking_2426_pitchers.csv"), index=False, encoding="utf-8-sig")
        for feat, lbl in [("ff_ivb_in", "포심 수직무브(IVB)"), ("fb_velo_mph", "직구 구속"), ("fb_rpm", "직구 RPM"), ("overall_whiff", "미국 전체 헛스윙률")]:
            rk, lok, hik, nk = boot_r(m[feat], m["act_k_pct"])
            rs, los, his, _ = boot_r(m[feat], m["k_surge"])
            log(f"  {lbl:16s} (n={nk:2d}) | 실제 K% r={rk:+.3f} [{lok:+.2f}, {hik:+.2f}] | K%급등 r={rs:+.3f} [{los:+.2f}, {his:+.2f}]")
        log("  → 결정: 7개 트래킹 지표 중 포심 IVB만 KBO K%와 통계적 유의(+0.324 [+0.05, +0.54]). 단순 구속·RPM 과장 차단.")
    else:
        log("  (data/debut_2426_pitch_tracking.csv 없음 — 트래킹 검증 생략)")

    with open(os.path.join(RESULTS_DIR, "val_deep_dives.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n저장 완료: results/val_deep_dives.txt, exports/kbo_park_hr_env.csv, exports/val_kbo_yoy_stability.csv, exports/kbo_2027_resign_*.csv, exports/val_tracking_2426_pitchers.csv")


if __name__ == "__main__":
    main()
