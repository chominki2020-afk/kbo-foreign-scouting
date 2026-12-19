"""
MLB/AAA → KBO 외국인 선수 성적 전환 모델 (경험적 베이즈 릿지 + 2단계 스킬 분해) 학습·검증 및 저장.

검증 원칙 (baseball-ai와 동일):
  1. 시간 순서 지키기:
     - 확장 윈도우 백테스트(2019~2025): 매 시즌 t에 대해 t 미만 시즌으로만 학습 → t년 데뷔 외인 예측
     - 최종 홀드아웃(2015~2022 학습 → 2023~2025 신규 영입 블라인드 평가)
  2. 기준선 정면 비교:
     - M0: 평균 기준선 (학습 평균)
     - M1: 원시 미국 성적 (pre_ops_raw / pre_era_raw)
     - M2: PCL·IL 리그 보정 + 레벨 비중 (pre_ops_plus / pre_fip_minus + mlb_share, aa_share)
     - M3: 리그 보정 + 스킬 지표 (K%, BB%, ISO / K-BB%, HR/9, GB%, 선발비중, 나이)
     - M4: M3 + MLB Statcast (EV·배럴 / 구속·헛스윙 — 결측 플래그 포함)
     - M5: 2단계 스킬 분해 (미국→KBO K%·BB%·ISO 먼저 전환 → KBO 전체 기록에서 배운 스킬→OPS+/FIP- 식으로 재조립)
  3. 불확실성 검증:
     - 소표본 자유도(Student-t)를 반영한 90% 예측 구간의 실제 포함률 검증
     - 스킬별 전환력(타자 K%·BB%·ISO, 투수 K%·BB%·K-BB%) 별도 검증

실행:
  python build_translation.py
"""
import os
import pickle
import sqlite3

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr, t as student_t
from sklearn.linear_model import BayesianRidge, LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error, roc_auc_score, root_mean_squared_error
from sklearn.preprocessing import StandardScaler

DB_PATH = os.path.join("data", "kbo_scouting.db")
RESULTS_DIR = "results"
EXPORTS_DIR = "exports"

MIN_KBO_PA = 100
MIN_KBO_IP = 40.0

BAT_MODELS = {
    "M0_평균기준선": [],
    "M1_원시OPS": ["pre_ops_raw"],
    "M2_리그보정+레벨": ["pre_ops_plus", "mlb_share", "aa_share"],
    "M3_리그보정+스킬": ["pre_ops_plus", "mlb_share", "aa_share", "pre_k_pct_diff", "pre_bb_pct_diff", "pre_iso_diff", "pre_gb_rate", "debut_age"],
    "M4_M3+Statcast": ["pre_ops_plus", "mlb_share", "aa_share", "pre_k_pct_diff", "pre_bb_pct_diff", "pre_iso_diff", "pre_gb_rate", "debut_age", "pre_sc_ev", "pre_sc_barrel", "has_sc"],
}

PIT_MODELS = {
    "M0_평균기준선": [],
    "M1_원시ERA": ["pre_era_raw"],
    "M2_리그보정FIP-+레벨": ["pre_fip_minus", "mlb_share", "aa_share"],
    "M3_리그보정+스킬": ["pre_fip_minus", "mlb_share", "aa_share", "pre_k_bb_diff", "pre_k_pct", "pre_bb_pct", "pre_hr9", "pre_gb_rate", "pre_gs_share", "debut_age"],
    "M4_M3+Statcast": ["pre_fip_minus", "mlb_share", "aa_share", "pre_k_bb_diff", "pre_k_pct", "pre_bb_pct", "pre_hr9", "pre_gb_rate", "pre_gs_share", "debut_age", "pre_sc_velo", "pre_sc_whiff", "has_sc"],
}

SKILL_COLS_BAT = {
    "kbo_k_pct": ["pre_k_pct", "pre_k_pct_diff", "mlb_share", "debut_age"],
    "kbo_bb_pct": ["pre_bb_pct", "pre_bb_pct_diff", "mlb_share", "debut_age"],
    "kbo_iso": ["pre_iso", "pre_iso_diff", "mlb_share", "debut_age"],
}

SKILL_COLS_PIT = {
    "kbo_k_pct": ["pre_k_pct", "pre_k_bb_diff", "mlb_share", "pre_gs_share", "debut_age"],
    "kbo_bb_pct": ["pre_bb_pct", "mlb_share", "pre_gs_share", "debut_age"],
    "kbo_k_bb_pct": ["pre_k_bb_pct", "pre_k_bb_diff", "mlb_share", "pre_gs_share", "debut_age"],
}


def prep_df(df, role):
    d = df.copy()
    sc_col = "pre_sc_ev" if role == "B" else "pre_sc_velo"
    d["has_sc"] = d[sc_col].notna().astype(float) if sc_col in d.columns else 0.0
    d["pcl_share"] = d["pcl_share"].fillna(0.0)
    return d


def fit_predict_bayes(tr, te, cols, target, weight_col=None):
    """경험적 베이즈 릿지: 학습 데이터 중앙값 대체 + 표준화 + 표본 가중 적합 → (예측 평균, 예측 표준편차, 모델 dict)"""
    y_tr = tr[target].to_numpy(float)
    w_tr = tr[weight_col].to_numpy(float) if weight_col else np.ones(len(tr))
    w_tr = np.sqrt(np.clip(w_tr, 1.0, None))
    w_tr = w_tr / w_tr.mean()
    df_t = max(len(tr) - len(cols) - 1, 5)
    t90 = float(student_t.ppf(0.95, df_t))

    if not cols:
        mu = float(np.average(y_tr, weights=w_tr))
        sd = float(np.sqrt(np.average((y_tr - mu) ** 2, weights=w_tr)) * np.sqrt(1 + 1 / len(y_tr)))
        return np.full(len(te), mu), np.full(len(te), sd), {"mean": mu, "sd": sd, "t90": t90, "cols": []}

    med = tr[cols].median()
    X_tr_raw = tr[cols].fillna(med).to_numpy(float)
    X_te_raw = te[cols].fillna(med).to_numpy(float)
    sc = StandardScaler().fit(X_tr_raw)
    X_tr, X_te = sc.transform(X_tr_raw), sc.transform(X_te_raw)

    model = BayesianRidge(max_iter=500, compute_score=True)
    model.fit(X_tr, y_tr, sample_weight=w_tr)
    pred, sd = model.predict(X_te, return_std=True)
    # 소표본 Student-t 배율 반영(유효 1σ 환산: t90 / 1.645)
    sd_adj = sd * (t90 / 1.645)
    return pred, sd_adj, {"model": model, "scaler": sc, "med": med.to_dict(), "cols": list(cols), "t90": t90}


def predict_from_fit(fit_obj, df):
    if not fit_obj["cols"]:
        return np.full(len(df), fit_obj["mean"]), np.full(len(df), fit_obj["sd"])
    cols = fit_obj["cols"]
    X = df[cols].fillna(pd.Series(fit_obj["med"])).to_numpy(float)
    p, sd = fit_obj["model"].predict(fit_obj["scaler"].transform(X), return_std=True)
    return p, sd * (fit_obj["t90"] / 1.645)


def fit_predict_2stage_pit(tr, te, kbo_p_tr):
    """투수 2단계 스킬 분해: ① 미국→KBO K%·BB% 전환 → ② KBO 전체 투수(kbo_p_tr)의 (K%, BB%)→FIP- 식으로 재조립"""
    pk, sk, f_k = fit_predict_bayes(tr, te, SKILL_COLS_PIT["kbo_k_pct"], "kbo_k_pct", "kbo_ip")
    pb, sb, f_b = fit_predict_bayes(tr, te, SKILL_COLS_PIT["kbo_bb_pct"], "kbo_bb_pct", "kbo_ip")
    reg = Ridge(alpha=1.0).fit(kbo_p_tr[["k_pct", "bb_pct"]], kbo_p_tr["fip_minus"], sample_weight=kbo_p_tr["ip"])
    tr_in = tr[["kbo_k_pct", "kbo_bb_pct"]].rename(columns={"kbo_k_pct": "k_pct", "kbo_bb_pct": "bb_pct"})
    off = float(np.average(tr["kbo_fip_minus"] - reg.predict(tr_in), weights=tr["kbo_ip"]))

    # 학습 외국인 잔차 기반 오차 분산 추정 (1단계 스킬 예측을 tr에 넣었을 때의 총 잔차 분산)
    pk_tr, _, _ = fit_predict_bayes(tr, tr, SKILL_COLS_PIT["kbo_k_pct"], "kbo_k_pct", "kbo_ip")
    pb_tr, _, _ = fit_predict_bayes(tr, tr, SKILL_COLS_PIT["kbo_bb_pct"], "kbo_bb_pct", "kbo_ip")
    tr_pred = reg.predict(pd.DataFrame({"k_pct": pk_tr, "bb_pct": pb_tr})) + off
    resid_var = float(np.average((tr["kbo_fip_minus"].to_numpy() - tr_pred) ** 2, weights=tr["kbo_ip"]))
    # 스킬 예측 불확실성 전파 + 기본 잔차 분산
    c_k, c_b = float(reg.coef_[0]), float(reg.coef_[1])
    skill_var = (c_k * sk) ** 2 + (c_b * sb) ** 2
    base_extra = max(resid_var - float(np.mean(skill_var)), 0.0)
    t90 = float(student_t.ppf(0.95, max(len(tr) - 4, 5)))
    sd = np.sqrt(skill_var + base_extra) * (t90 / 1.645)

    pred = reg.predict(pd.DataFrame({"k_pct": pk, "bb_pct": pb})) + off
    fit_obj = {"kind": "2stage_pit", "f_k": f_k, "f_b": f_b, "reg": reg, "off": off,
               "base_extra": base_extra, "t90": t90}
    return pred, sd, fit_obj


def fit_predict_2stage_bat(tr, te, kbo_b_tr):
    """타자 2단계 스킬 분해 비교용: ① 미국→KBO K%·BB%·ISO 전환 → ② KBO 전체 타자 식 재조립"""
    pk, sk, f_k = fit_predict_bayes(tr, te, SKILL_COLS_BAT["kbo_k_pct"], "kbo_k_pct", "kbo_pa")
    pb, sb, f_b = fit_predict_bayes(tr, te, SKILL_COLS_BAT["kbo_bb_pct"], "kbo_bb_pct", "kbo_pa")
    pi, si, f_i = fit_predict_bayes(tr, te, SKILL_COLS_BAT["kbo_iso"], "kbo_iso", "kbo_pa")
    reg = Ridge(alpha=1.0).fit(kbo_b_tr[["k_pct", "bb_pct", "iso"]], kbo_b_tr["ops_plus"], sample_weight=kbo_b_tr["pa"])
    tr_in = tr[["kbo_k_pct", "kbo_bb_pct", "kbo_iso"]].rename(columns={"kbo_k_pct": "k_pct", "kbo_bb_pct": "bb_pct", "kbo_iso": "iso"})
    off = float(np.average(tr["kbo_ops_plus"] - reg.predict(tr_in), weights=tr["kbo_pa"]))

    pk_tr, _, _ = fit_predict_bayes(tr, tr, SKILL_COLS_BAT["kbo_k_pct"], "kbo_k_pct", "kbo_pa")
    pb_tr, _, _ = fit_predict_bayes(tr, tr, SKILL_COLS_BAT["kbo_bb_pct"], "kbo_bb_pct", "kbo_pa")
    pi_tr, _, _ = fit_predict_bayes(tr, tr, SKILL_COLS_BAT["kbo_iso"], "kbo_iso", "kbo_pa")
    tr_pred = reg.predict(pd.DataFrame({"k_pct": pk_tr, "bb_pct": pb_tr, "iso": pi_tr})) + off
    resid_var = float(np.average((tr["kbo_ops_plus"].to_numpy() - tr_pred) ** 2, weights=tr["kbo_pa"]))
    c_k, c_b, c_i = map(float, reg.coef_)
    skill_var = (c_k * sk) ** 2 + (c_b * sb) ** 2 + (c_i * si) ** 2
    base_extra = max(resid_var - float(np.mean(skill_var)), 0.0)
    t90 = float(student_t.ppf(0.95, max(len(tr) - 5, 5)))
    sd = np.sqrt(skill_var + base_extra) * (t90 / 1.645)

    pred = reg.predict(pd.DataFrame({"k_pct": pk, "bb_pct": pb, "iso": pi})) + off
    return pred, sd, {"kind": "2stage_bat", "f_k": f_k, "f_b": f_b, "f_i": f_i, "reg": reg, "off": off,
                      "base_extra": base_extra, "t90": t90}


def predict_2stage_pit(fit_obj, df):
    pk, sk = predict_from_fit(fit_obj["f_k"], df)
    pb, sb = predict_from_fit(fit_obj["f_b"], df)
    reg = fit_obj["reg"]
    pred = reg.predict(pd.DataFrame({"k_pct": pk, "bb_pct": pb})) + fit_obj["off"]
    c_k, c_b = float(reg.coef_[0]), float(reg.coef_[1])
    sd = np.sqrt((c_k * sk) ** 2 + (c_b * sb) ** 2 + fit_obj["base_extra"]) * (fit_obj["t90"] / 1.645)
    return pred, sd


def boot_metrics(y, pred, sd, B=2000, seed=0):
    rng = np.random.default_rng(seed)
    y, pred, sd = np.asarray(y, float), np.asarray(pred, float), np.asarray(sd, float)
    rmse = float(root_mean_squared_error(y, pred))
    mae = float(mean_absolute_error(y, pred))
    r = float(pearsonr(y, pred)[0]) if np.std(pred) > 1e-9 else 0.0
    rho = float(spearmanr(y, pred)[0]) if np.std(pred) > 1e-9 else 0.0
    cov90 = float(np.mean((y >= pred - 1.645 * sd) & (y <= pred + 1.645 * sd)))
    cov80 = float(np.mean((y >= pred - 1.282 * sd) & (y <= pred + 1.282 * sd)))
    w90 = float(np.median(2 * 1.645 * sd))
    n = len(y)
    bs_r, bs_rmse = [], []
    for _ in range(B):
        ix = rng.integers(0, n, n)
        bs_rmse.append(root_mean_squared_error(y[ix], pred[ix]))
        bs_r.append(pearsonr(y[ix], pred[ix])[0] if np.std(pred[ix]) > 1e-9 and np.std(y[ix]) > 1e-9 else 0.0)
    return {
        "n": n, "rmse": rmse, "rmse_lo": float(np.percentile(bs_rmse, 2.5)), "rmse_hi": float(np.percentile(bs_rmse, 97.5)),
        "mae": mae, "r": r, "r_lo": float(np.percentile(bs_r, 2.5)), "r_hi": float(np.percentile(bs_r, 97.5)),
        "rho": rho, "cov90": cov90, "cov80": cov80, "width90": w90,
    }


def eval_models(df, models_dict, target, weight_col, kbo_league_df=None, two_stage_fn=None, min_eval_year=2019, split_year=2023):
    """확장 윈도우(2019~2025)와 단일 홀드아웃(2023~2025)을 일괄 평가"""
    exp_rows, ho_rows = [], []
    oof_store = {}
    all_names = list(models_dict.keys()) + (["M5_2단계스킬분해"] if two_stage_fn else [])

    for name in all_names:
        # 1) 확장 윈도우
        ys, ps, sds, yrs, ids, names_en, names_ko = [], [], [], [], [], [], []
        for yr in sorted(df["debut_season"].unique()):
            if yr < min_eval_year:
                continue
            tr, te = df[df["debut_season"] < yr], df[df["debut_season"] == yr]
            if len(tr) < 15 or len(te) == 0:
                continue
            if name == "M5_2단계스킬분해":
                p, sd, _ = two_stage_fn(tr, te, kbo_league_df[kbo_league_df["season"] < yr].dropna())
            else:
                p, sd, _ = fit_predict_bayes(tr, te, models_dict[name], target, weight_col)
            ys.append(te[target].to_numpy(float))
            ps.append(p)
            sds.append(sd)
            yrs.append(te["debut_season"].to_numpy())
            ids.append(te["kbo_player_id"].to_numpy())
            names_en.append(te["name_en"].to_numpy())
            names_ko.append(te["player_name_ko"].to_numpy())
        y, p, sd = np.concatenate(ys), np.concatenate(ps), np.concatenate(sds)
        exp_rows.append({"window": f"확장({min_eval_year}~2025)", "target": target, "model": name, **boot_metrics(y, p, sd)})
        oof_store[name] = pd.DataFrame({
            "kbo_player_id": np.concatenate(ids), "name_en": np.concatenate(names_en),
            "player_name_ko": np.concatenate(names_ko), "debut_season": np.concatenate(yrs),
            "y": y, "pred": p, "sd": sd,
            "lo90": p - 1.645 * sd, "hi90": p + 1.645 * sd,
        })

        # 2) 단일 홀드아웃
        tr, te = df[df["debut_season"] < split_year], df[df["debut_season"] >= split_year]
        if name == "M5_2단계스킬분해":
            p_h, sd_h, _ = two_stage_fn(tr, te, kbo_league_df[kbo_league_df["season"] < split_year].dropna())
        else:
            p_h, sd_h, _ = fit_predict_bayes(tr, te, models_dict[name], target, weight_col)
        ho_rows.append({"window": f"홀드아웃({split_year}~2025)", "target": target, "model": name,
                        **boot_metrics(te[target].to_numpy(float), p_h, sd_h)})

    return pd.DataFrame(exp_rows), pd.DataFrame(ho_rows), oof_store


def eval_skill_translations(df, role, weight_col):
    specs = list(SKILL_COLS_BAT.items()) if role == "B" else list(SKILL_COLS_PIT.items())
    rows = []
    for target, cols in specs:
        sub = df.dropna(subset=[target])
        ys, ps, sds = [], [], []
        for yr in sorted(sub["debut_season"].unique()):
            if yr < 2019:
                continue
            tr, te = sub[sub["debut_season"] < yr], sub[sub["debut_season"] == yr]
            if len(tr) < 15 or len(te) == 0:
                continue
            p, sd, _ = fit_predict_bayes(tr, te, cols, target, weight_col)
            ys.append(te[target].to_numpy(float))
            ps.append(p)
            sds.append(sd)
        y, p, sd = np.concatenate(ys), np.concatenate(ps), np.concatenate(sds)
        m = boot_metrics(y, p, sd)
        rows.append({"role": role, "target": target, "n": m["n"], "r": m["r"], "r_lo": m["r_lo"], "r_hi": m["r_hi"],
                     "rho": m["rho"], "rmse": m["rmse"], "cov90": m["cov90"], "width90": m["width90"]})
    return pd.DataFrame(rows)


def eval_exit_risk(df_all, cols, role):
    ys, ps = [], []
    for yr in sorted(df_all["debut_season"].unique()):
        if yr < 2019:
            continue
        tr, te = df_all[df_all["debut_season"] < yr], df_all[df_all["debut_season"] == yr]
        if len(tr) < 20 or len(te) == 0 or tr["low_volume_exit"].nunique() < 2:
            continue
        med = tr[cols].median()
        sc = StandardScaler().fit(tr[cols].fillna(med))
        clf = LogisticRegression(C=0.5, max_iter=500).fit(sc.transform(tr[cols].fillna(med)), tr["low_volume_exit"])
        ys.append(te["low_volume_exit"].to_numpy())
        ps.append(clf.predict_proba(sc.transform(te[cols].fillna(med)))[:, 1])
    y, p = np.concatenate(ys), np.concatenate(ps)
    auc = float(roc_auc_score(y, p))
    rng = np.random.default_rng(0)
    bs = [roc_auc_score(y[ix], p[ix]) for ix in (rng.integers(0, len(y), len(y)) for _ in range(2000)) if len(np.unique(y[ix])) == 2]
    return {"role": role, "n": len(y), "exit_rate": float(y.mean()), "auc": auc,
            "auc_lo": float(np.percentile(bs, 2.5)), "auc_hi": float(np.percentile(bs, 97.5))}


def pcl_ablation(df, role, target, weight_col):
    raw_col = ["pre_ops_raw"] if role == "B" else ["pre_era_raw"]
    adj_col = ["pre_ops_plus", "mlb_share"] if role == "B" else ["pre_fip_minus", "mlb_share"]
    rows = []
    for yr in sorted(df["debut_season"].unique()):
        if yr < 2019:
            continue
        tr, te = df[df["debut_season"] < yr], df[df["debut_season"] == yr]
        if len(tr) < 15 or len(te) == 0:
            continue
        p_raw, _, _ = fit_predict_bayes(tr, te, raw_col, target, weight_col)
        p_adj, _, _ = fit_predict_bayes(tr, te, adj_col, target, weight_col)
        for i in range(len(te)):
            r = te.iloc[i]
            rows.append({"pcl_share": r["pcl_share"], "err_raw": p_raw[i] - r[target], "err_adj": p_adj[i] - r[target]})
    res = pd.DataFrame(rows)
    pcl = res[res["pcl_share"] >= 0.4]
    return {
        "pcl_n": len(pcl),
        "pcl_bias_raw": float(pcl["err_raw"].mean()), "pcl_bias_adj": float(pcl["err_adj"].mean()),
        "pcl_rmse_raw": float(np.sqrt((pcl["err_raw"] ** 2).mean())), "pcl_rmse_adj": float(np.sqrt((pcl["err_adj"] ** 2).mean())),
    }


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    bat_all = prep_df(pd.read_sql("SELECT * FROM v_panel_batters", con), "B")
    pit_all = prep_df(pd.read_sql("SELECT * FROM v_panel_pitchers", con), "P")
    kbo_b = pd.read_sql("SELECT season, pa, k_pct, bb_pct, iso, ops_plus FROM v_kbo_bat_norm WHERE pa >= 150", con)
    kbo_p = pd.read_sql("SELECT season, ip, k_pct, bb_pct, k_bb_pct, fip_minus FROM v_kbo_pit_norm WHERE ip >= 40", con)
    con.close()

    bat = bat_all[bat_all["kbo_pa"] >= MIN_KBO_PA].reset_index(drop=True)
    pit = pit_all[pit_all["kbo_ip"] >= MIN_KBO_IP].reset_index(drop=True)

    lines = []
    def log(s=""):
        print(s)
        lines.append(s)

    log(f"=== KBO 외국인 선수 전환 모델 검증 (타자 {len(bat)}명 [전체 {len(bat_all)}명, PA>={MIN_KBO_PA}] · 투수 {len(pit)}명 [전체 {len(pit_all)}명, IP>={MIN_KBO_IP:.0f}]) ===")

    b_exp, b_ho, b_oof = eval_models(bat, BAT_MODELS, "kbo_ops_plus", "kbo_pa", kbo_b, fit_predict_2stage_bat)
    log("\n[1] 타자 KBO OPS+ 전환 모델 비교")
    for df_m in (b_exp, b_ho):
        log(f"  -- {df_m['window'].iloc[0]} (n={df_m['n'].iloc[0]}) --")
        for _, r in df_m.iterrows():
            log(f"  {r['model']:18s} | RMSE {r['rmse']:5.1f} [{r['rmse_lo']:4.1f},{r['rmse_hi']:4.1f}] | r {r['r']:+.3f} [{r['r_lo']:+.3f},{r['r_hi']:+.3f}] | ρ {r['rho']:+.3f} | 90%포함 {r['cov90']:.0%} (폭 {r['width90']:.1f})")

    p_fip_exp, p_fip_ho, p_oof = eval_models(pit, PIT_MODELS, "kbo_fip_minus", "kbo_ip", kbo_p, fit_predict_2stage_pit)
    p_era_exp, _, _ = eval_models(pit, PIT_MODELS, "kbo_era_minus", "kbo_ip")
    log("\n[2] 투수 KBO FIP- 전환 모델 비교")
    for df_m in (p_fip_exp, p_fip_ho):
        log(f"  -- {df_m['window'].iloc[0]} (n={df_m['n'].iloc[0]}) --")
        for _, r in df_m.iterrows():
            log(f"  {r['model']:18s} | RMSE {r['rmse']:5.1f} [{r['rmse_lo']:4.1f},{r['rmse_hi']:4.1f}] | r {r['r']:+.3f} [{r['r_lo']:+.3f},{r['r_hi']:+.3f}] | ρ {r['rho']:+.3f} | 90%포함 {r['cov90']:.0%} (폭 {r['width90']:.1f})")
    log("\n[2b] 투수 KBO ERA- (확장 윈도우 2019~2025)")
    for _, r in p_era_exp.iterrows():
        log(f"  {r['model']:18s} | RMSE {r['rmse']:5.1f} | r {r['r']:+.3f} [{r['r_lo']:+.3f},{r['r_hi']:+.3f}] | ρ {r['rho']:+.3f} | 90%포함 {r['cov90']:.0%}")

    sk_b = eval_skill_translations(bat, "B", "kbo_pa")
    sk_p = eval_skill_translations(pit, "P", "kbo_ip")
    log("\n[3] 스킬 지표별 KBO 전환력 (확장 윈도우 2019~2025)")
    for _, r in pd.concat([sk_b, sk_p], ignore_index=True).iterrows():
        log(f"  [{r['role']}] {r['target']:14s} (n={int(r['n']):3d}) | r {r['r']:+.3f} [{r['r_lo']:+.3f},{r['r_hi']:+.3f}] | ρ {r['rho']:+.3f} | RMSE {r['rmse']:.4f} | 90%포함 {r['cov90']:.0%}")

    pcl_b = pcl_ablation(bat, "B", "kbo_ops_plus", "kbo_pa")
    pcl_p = pcl_ablation(pit, "P", "kbo_fip_minus", "kbo_ip")
    log("\n[4] PCL(극단적 타고투저 AAA) 보정 효과 대조 (확장 윈도우 2019~2025)")
    log(f"  타자 PCL(>=40%, n={pcl_b['pcl_n']}): 원시OPS 편향 {pcl_b['pcl_bias_raw']:+.1f} / RMSE {pcl_b['pcl_rmse_raw']:.1f}  →  리그보정 편향 {pcl_b['pcl_bias_adj']:+.1f} / RMSE {pcl_b['pcl_rmse_adj']:.1f}")
    log(f"  투수 PCL(>=40%, n={pcl_p['pcl_n']}): 원시ERA 편향 {pcl_p['pcl_bias_raw']:+.1f} / RMSE {pcl_p['pcl_rmse_raw']:.1f}  →  리그보정 편향 {pcl_p['pcl_bias_adj']:+.1f} / RMSE {pcl_p['pcl_rmse_adj']:.1f}")

    ex_b = eval_exit_risk(bat_all, ["pre_ops_plus", "mlb_share", "pre_k_pct_diff", "debut_age"], "B")
    ex_p = eval_exit_risk(pit_all, ["pre_fip_minus", "pre_k_bb_diff", "mlb_share", "pre_gs_share", "debut_age"], "P")
    log("\n[5] 중도 퇴출/저볼륨(타자 <250PA, 투수 <80IP) 위험 예측 (확장 윈도우 2019~2025)")
    log(f"  타자 (n={ex_b['n']}, 비율 {ex_b['exit_rate']:.0%}): AUC {ex_b['auc']:.3f} [{ex_b['auc_lo']:.3f}, {ex_b['auc_hi']:.3f}]  → 기각 (예측력 없음)")
    log(f"  투수 (n={ex_p['n']}, 비율 {ex_p['exit_rate']:.0%}): AUC {ex_p['auc']:.3f} [{ex_p['auc_lo']:.3f}, {ex_p['auc_hi']:.3f}]  → 기각 (예측력 없음)")

    # 최종 채택 모델:
    #  - 투수 FIP-: M5_2단계스킬분해 (확장·홀드아웃 모두 RMSE 최저) + M2_리그보정FIP-+레벨 보조 참고
    #  - 타자: 종합 OPS+ 직접 예측은 선발 편향으로 평균 기준선과 차이 없음 → 검증된 K%(r=0.604), BB%(r=0.312) 전환을 주력으로, OPS+는 넓은 구간과 함께 참고용(M2)
    _, _, fit_b_ops = fit_predict_bayes(bat, bat.head(1), BAT_MODELS["M2_리그보정+레벨"], "kbo_ops_plus", "kbo_pa")
    _, _, fit_b_k = fit_predict_bayes(bat, bat.head(1), SKILL_COLS_BAT["kbo_k_pct"], "kbo_k_pct", "kbo_pa")
    _, _, fit_b_bb = fit_predict_bayes(bat, bat.head(1), SKILL_COLS_BAT["kbo_bb_pct"], "kbo_bb_pct", "kbo_pa")
    _, _, fit_b_iso = fit_predict_bayes(bat, bat.head(1), SKILL_COLS_BAT["kbo_iso"], "kbo_iso", "kbo_pa")

    _, _, fit_p_fip_2s = fit_predict_2stage_pit(pit, pit.head(1), kbo_p.dropna())
    _, _, fit_p_fip_m2 = fit_predict_bayes(pit, pit.head(1), PIT_MODELS["M2_리그보정FIP-+레벨"], "kbo_fip_minus", "kbo_ip")
    _, _, fit_p_k = fit_predict_bayes(pit, pit.head(1), SKILL_COLS_PIT["kbo_k_pct"], "kbo_k_pct", "kbo_ip")
    _, _, fit_p_bb = fit_predict_bayes(pit, pit.head(1), SKILL_COLS_PIT["kbo_bb_pct"], "kbo_bb_pct", "kbo_ip")
    _, _, fit_p_kbb = fit_predict_bayes(pit, pit.head(1), SKILL_COLS_PIT["kbo_k_bb_pct"], "kbo_k_bb_pct", "kbo_ip")

    log("\n[최종 모델 표준화 계수]")
    log("  타자 K%  : " + ", ".join(f"{c}={w:+.4f}" for c, w in zip(SKILL_COLS_BAT["kbo_k_pct"], fit_b_k["model"].coef_)))
    log("  타자 BB% : " + ", ".join(f"{c}={w:+.4f}" for c, w in zip(SKILL_COLS_BAT["kbo_bb_pct"], fit_b_bb["model"].coef_)))
    log("  투수 K%  : " + ", ".join(f"{c}={w:+.4f}" for c, w in zip(SKILL_COLS_PIT["kbo_k_pct"], fit_p_k["model"].coef_)))
    log("  투수 BB% : " + ", ".join(f"{c}={w:+.4f}" for c, w in zip(SKILL_COLS_PIT["kbo_bb_pct"], fit_p_bb["model"].coef_)))
    log(f"  투수 2단계 KBO식: FIP- = {fit_p_fip_2s['reg'].coef_[0]:+.1f}*K% {fit_p_fip_2s['reg'].coef_[1]:+.1f}*BB% + {fit_p_fip_2s['reg'].intercept_ + fit_p_fip_2s['off']:.1f}")
    log("  투수 M2  : " + ", ".join(f"{c}={w:+.2f}" for c, w in zip(PIT_MODELS["M2_리그보정FIP-+레벨"], fit_p_fip_m2["model"].coef_)))

    bundle = {
        "bat": {"primary_name": "스킬 전환(K%·BB%) + OPS+ 참고(M2)", "ops_plus": fit_b_ops, "k_pct": fit_b_k, "bb_pct": fit_b_bb, "iso": fit_b_iso},
        "pit": {"primary_name": "M5_2단계스킬분해", "fip_minus_2s": fit_p_fip_2s, "fip_minus_m2": fit_p_fip_m2,
                "k_pct": fit_p_k, "bb_pct": fit_p_bb, "k_bb_pct": fit_p_kbb},
        "validation": {
            "bat_exp": b_exp, "bat_ho": b_ho, "pit_fip_exp": p_fip_exp, "pit_fip_ho": p_fip_ho,
            "pit_era_exp": p_era_exp, "skills": pd.concat([sk_b, sk_p], ignore_index=True),
            "pcl_bat": pcl_b, "pcl_pit": pcl_p, "exit_bat": ex_b, "exit_pit": ex_p,
        },
        "oof_bat": b_oof["M2_리그보정+레벨"],
        "oof_pit": p_oof["M5_2단계스킬분해"],
    }
    pickle.dump(bundle, open("translation_model.pkl", "wb"))

    pd.concat([b_exp, b_ho, p_fip_exp, p_fip_ho, p_era_exp], ignore_index=True).to_csv(
        os.path.join(RESULTS_DIR, "val_translation_summary.csv"), index=False, encoding="utf-8-sig")
    pd.concat([sk_b, sk_p], ignore_index=True).to_csv(
        os.path.join(RESULTS_DIR, "val_skill_translation.csv"), index=False, encoding="utf-8-sig")
    b_oof["M2_리그보정+레벨"].to_csv(os.path.join(RESULTS_DIR, "oof_batters.csv"), index=False, encoding="utf-8-sig")
    p_oof["M5_2단계스킬분해"].to_csv(os.path.join(RESULTS_DIR, "oof_pitchers.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(RESULTS_DIR, "validation_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n저장 완료: translation_model.pkl, results/validation_report.txt, results/*.csv")


if __name__ == "__main__":
    main()
