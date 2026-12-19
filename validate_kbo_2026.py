"""
2026 KBO 정규시즌 신규 외국인 선수 완전 블라인드 검증 (Zero-Leakage).

원칙:
  - 학습·전환 모델(translation_model.pkl)과 2026 영입 보드(exports/board_2026_*.csv)는
    2015~2025 데이터만 사용해 2026 개막 전 상태로 동결(frozen)한다.
  - KBO 공식 기록실(koreabaseball.com)의 2026 정규시즌 실제 성적을 별도 파일
    (data/kbo_2026_*.csv)로 수집하고, 2026 신규 입단 외국인 선수의 생년월일·영문명을
    MLB Stats API와 대조해 mlbam_id를 확정한다.
  - 2023~2025 미국 성적(v_us_pit_norm / v_us_bat_norm)을 sql/03_foreign_panel.sql과
    동일한 3년 최근성 가중식으로 집계한 뒤 동결 모델로 예측하고, 실제 2026 KBO 성적과
    정면 채점한다.

실행:
  python validate_kbo_2026.py          # 캐시된 2026 CSV 활용
  python validate_kbo_2026.py --fetch  # KBO 공식 기록실 2026 재수집
"""
import argparse
import os
import pickle
import re
import sqlite3
import time
import unicodedata

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup
from scipy.stats import pearsonr, spearmanr

import build_translation as T
import fetch_kbo as FK

DATA_DIR = "data"
EXPORTS_DIR = "exports"
RESULTS_DIR = "results"
DB_PATH = os.path.join(DATA_DIR, "kbo_scouting.db")
MODEL_PATH = "translation_model.pkl"
BAT_2026_CSV = os.path.join(DATA_DIR, "kbo_2026_batting.csv")
PIT_2026_CSV = os.path.join(DATA_DIR, "kbo_2026_pitching.csv")
CW_2026_CSV = os.path.join(DATA_DIR, "kbo_2026_foreign_crosswalk.csv")

MIN_PIT_IP = 40.0
MIN_BAT_PA = 100

FOREIGN_COUNTRIES = (
    "미국", "도미니카", "베네수엘라", "쿠바", "푸에르토리코", "멕시코",
    "콜롬비아", "파나마", "캐나다", "호주", "일본", "대만", "네덜란드",
    "브라질", "니카라과", "퀴라소",
)

# KBO 공식 프로필 생년월일 + MLB Stats API 검증으로 확정된 영문 성(위키 미등재분 보완)
SURNAME_HINTS = {
    56531: ("Elvin", "Rodriguez"),
    56523: ("Jeremy", "Beasley"),
    56801: ("Pedro", "Avila"),
    56464: ("Jack", "O'Loughlin"),
    56103: ("Carlos", "Carrasco"),
    56002: ("Davis", "Daniel"),
    56855: ("Thomas", "Hatch"),
    56034: ("Sam", "Hilliard"),
    56626: ("Harold", "Castro"),
    56305: ("Keston", "Hiura"),
}


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]", "", s)


def load_or_fetch_2026(force=False):
    if force or not (os.path.exists(BAT_2026_CSV) and os.path.exists(PIT_2026_CSV)):
        print("[1] KBO 공식 기록실 2026 정규시즌 수집 중...")
        bat26 = FK.fetch_kbo_batting(2026, 2026)
        pit26 = FK.fetch_kbo_pitching(2026, 2026)
        bat26.to_csv(BAT_2026_CSV, index=False, encoding="utf-8-sig")
        pit26.to_csv(PIT_2026_CSV, index=False, encoding="utf-8-sig")
    else:
        bat26 = pd.read_csv(BAT_2026_CSV)
        pit26 = pd.read_csv(PIT_2026_CSV)
    return bat26, pit26


def compute_2026_kbo_env(bat26, pit26):
    """sql/01_league_env.sql 및 02_player_features.sql과 완전히 동일한 2026 KBO 환경 계산"""
    b = bat26[bat26["pa"] > 0].copy()
    lg_obp = (b["h"].sum() + b["bb"].sum() + b["hbp"].sum()) / (b["ab"].sum() + b["bb"].sum() + b["hbp"].sum() + b["sf"].sum())
    lg_slg = b["tb"].sum() / b["ab"].sum()
    lg_ops = lg_obp + lg_slg
    lg_iso = (b["tb"].sum() - b["h"].sum()) / b["ab"].sum()
    lg_b_bb = b["bb"].sum() / b["pa"].sum()
    lg_b_k = b["so"].sum() / b["pa"].sum()

    b["ops_plus"] = np.round(100.0 * (b["obp"] / lg_obp + b["slg"] / lg_slg - 1.0), 1)
    b["k_pct"] = np.round(b["so"] / b["pa"], 4)
    b["bb_pct"] = np.round(b["bb"] / b["pa"], 4)
    b["iso"] = np.round(b["slg"] - b["avg"], 4)

    p = pit26[pit26["ip"] > 0].copy()
    lg_era = 9.0 * p["er"].sum() / p["ip"].sum()
    raw_fip = (13.0 * p["hr"].sum() + 3.0 * (p["bb"].sum() + p["hbp"].fillna(0).sum()) - 2.0 * p["so"].sum()) / p["ip"].sum()
    lg_fip_const = lg_era - raw_fip
    lg_p_k = p["so"].sum() / p["tbf"].sum()
    lg_p_bb = p["bb"].sum() / p["tbf"].sum()

    p["fip"] = (13.0 * p["hr"] + 3.0 * (p["bb"] + p["hbp"].fillna(0)) - 2.0 * p["so"]) / p["ip"] + lg_fip_const
    p["era_minus"] = np.round(100.0 * p["era"] / lg_era, 1)
    p["fip_minus"] = np.round(100.0 * p["fip"] / lg_era, 1)
    p["k_pct"] = np.round(p["so"] / p["tbf"], 4)
    p["bb_pct"] = np.round(p["bb"] / p["tbf"], 4)
    p["k_bb_pct"] = np.round(p["k_pct"] - p["bb_pct"], 4)

    env = {
        "lg_obp": round(float(lg_obp), 4), "lg_slg": round(float(lg_slg), 4),
        "lg_ops": round(float(lg_ops), 4), "lg_iso": round(float(lg_iso), 4),
        "lg_b_k": round(float(lg_b_k), 4), "lg_b_bb": round(float(lg_b_bb), 4),
        "lg_era": round(float(lg_era), 3), "lg_fip_const": round(float(lg_fip_const), 3),
        "lg_p_k": round(float(lg_p_k), 4), "lg_p_bb": round(float(lg_p_bb), 4),
    }
    return b, p, env


def build_or_load_2026_crosswalk(bat26, pit26, con, force=False):
    if not force and os.path.exists(CW_2026_CSV):
        return pd.read_csv(CW_2026_CSV)

    prev_b = set(pd.read_sql("SELECT DISTINCT kbo_player_id FROM kbo_batting", con)["kbo_player_id"])
    prev_p = set(pd.read_sql("SELECT DISTINCT kbo_player_id FROM kbo_pitching", con)["kbo_player_id"])
    us_p = pd.read_sql("SELECT DISTINCT mlbam_id, player_name FROM mlb_milb_pitching WHERE season BETWEEN 2023 AND 2025", con)
    us_b = pd.read_sql("SELECT DISTINCT mlbam_id, player_name FROM mlb_milb_batting WHERE season BETWEEN 2023 AND 2025", con)
    usp_by_name = {_norm(n): (int(mid), n) for mid, n in zip(us_p["mlbam_id"], us_p["player_name"])}
    usb_by_name = {_norm(n): (int(mid), n) for mid, n in zip(us_b["mlbam_id"], us_b["player_name"])}

    wiki = FK.fetch_wiki_foreign_kbo()
    w26 = wiki[wiki["debut_year"] == 2026].copy()
    w26["kbo_id"] = pd.to_numeric(w26["kbo_player_id_wiki"], errors="coerce")
    w26_map = {int(r["kbo_id"]): str(r["name_en"]) for _, r in w26.dropna(subset=["kbo_id"]).iterrows()}

    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    rows = []

    for role, df, prev_ids, min_v, vol_col, name_map in [
        ("P", pit26, prev_p, 10.0, "ip", usp_by_name),
        ("B", bat26, prev_b, 30, "pa", usb_by_name),
    ]:
        kind = "PitcherDetail" if role == "P" else "HitterDetail"
        sub = df[(~df["kbo_player_id"].isin(prev_ids)) & (df[vol_col] >= min_v)].copy()
        for _, r in sub.iterrows():
            pid = int(r["kbo_player_id"])
            url = f"https://www.koreabaseball.com/Record/Player/{kind}/Basic.aspx?playerId={pid}"
            resp = sess.get(url, timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            info = {}
            for li in soup.select(".player_basic li"):
                st, sp = li.find("strong"), li.find("span")
                if st and sp:
                    info[st.get_text(strip=True).rstrip(":")] = sp.get_text(strip=True)
            career = info.get("경력", "")
            bday = info.get("생년월일", "")
            m = re.search(r"(\d{4})년\s*(\d{2})월\s*(\d{2})일", bday)
            iso_bday = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
            is_for = any(c in career for c in FOREIGN_COUNTRIES) or (
                len(str(r["player_name_ko"])) >= 4 and "초-" not in career and "중-" not in career and "고-" not in career
            )
            if not is_for:
                time.sleep(0.05)
                continue

            name_en = w26_map.get(pid, "")
            mlbam_id = np.nan
            match_method = "unmatched"
            if name_en and _norm(name_en) in name_map:
                mlbam_id, name_en = name_map[_norm(name_en)]
                match_method = "wiki_exact"
            elif pid in SURNAME_HINTS and iso_bday:
                first_h, last_h = SURNAME_HINTS[pid]
                for q_name in (f"{first_h} {last_h}", last_h, first_h):
                    api = sess.get(f"https://statsapi.mlb.com/api/v1/people/search?names={q_name}", timeout=15).json()
                    hits = [p for p in api.get("people", []) if p.get("birthDate") == iso_bday]
                    if hits:
                        mlbam_id = int(hits[0]["id"])
                        name_en = hits[0]["fullName"]
                        match_method = "kbo_bday_mlbapi"
                        break
            elif name_en and iso_bday:
                api = sess.get(f"https://statsapi.mlb.com/api/v1/people/search?names={name_en}", timeout=15).json()
                hits = [p for p in api.get("people", []) if p.get("birthDate") == iso_bday]
                if hits:
                    mlbam_id = int(hits[0]["id"])
                    name_en = hits[0]["fullName"]
                    match_method = "wiki_bday_mlbapi"

            is_asian = any(c in career for c in ("일본", "대만"))
            rows.append({
                "role": role,
                "kbo_player_id": pid,
                "player_name_ko": r["player_name_ko"],
                "team_name": r["team_name"],
                "bday": iso_bday,
                "career": career,
                "is_asian_quota": int(is_asian),
                "name_en": name_en,
                "mlbam_id": mlbam_id,
                "match_method": match_method,
            })
            time.sleep(0.06)

    cw = pd.DataFrame(rows)
    cw.to_csv(CW_2026_CSV, index=False, encoding="utf-8-sig")
    return cw


def build_pre_us_2026(con, mlbam_ids, role):
    """sql/03_foreign_panel.sql과 동일한 2023~2025(t-3~t-1) 최근성 가중 미국 피처 집계"""
    if not mlbam_ids:
        return pd.DataFrame()
    id_list = ",".join(str(int(x)) for x in sorted(set(mlbam_ids)))
    if role == "P":
        q = f"""
        WITH pre_us AS (
            SELECT u.*, (4 - (2026 - u.season)) * u.ip AS w
            FROM v_us_pit_norm u
            WHERE u.mlbam_id IN ({id_list}) AND u.season BETWEEN 2023 AND 2025
        )
        SELECT
            mlbam_id,
            ROUND(SUM(ip), 1) AS pre_tot_ip,
            ROUND(SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END), 1) AS pre_mlb_ip,
            ROUND(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 1) AS pre_aaa_ip,
            ROUND(SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END), 1) AS pre_aa_ip,
            ROUND(SUM(CASE WHEN league_group = 'PCL' THEN ip ELSE 0 END), 1) AS pre_pcl_ip,
            MAX(age + (2026 - season)) AS debut_age,
            ROUND(SUM(era * w) / NULLIF(SUM(w), 0), 3) AS pre_era_raw,
            ROUND(SUM(fip * w) / NULLIF(SUM(w), 0), 3) AS pre_fip_raw,
            ROUND(SUM(era_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_era_minus,
            ROUND(SUM(fip_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_fip_minus,
            ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
            ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
            ROUND(SUM(k_bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_pct,
            ROUND(SUM(k_bb_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_diff,
            ROUND(SUM(hr9 * w) / NULLIF(SUM(w), 0), 3) AS pre_hr9,
            ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
                  NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
            ROUND(SUM(gs_share * w) / NULLIF(SUM(w), 0), 4) AS pre_gs_share,
            ROUND(SUM(CASE WHEN sc_velo IS NOT NULL THEN sc_velo * ip ELSE 0 END) /
                  NULLIF(SUM(CASE WHEN sc_velo IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_velo,
            ROUND(SUM(CASE WHEN sc_whiff IS NOT NULL THEN sc_whiff * ip ELSE 0 END) /
                  NULLIF(SUM(CASE WHEN sc_whiff IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_whiff
        FROM pre_us
        GROUP BY mlbam_id
        HAVING SUM(ip) >= 20
        """
        df = pd.read_sql(q, con)
        df["mlb_share"] = (df["pre_mlb_ip"] / df["pre_tot_ip"]).round(4)
        df["aa_share"] = (df["pre_aa_ip"] / df["pre_tot_ip"]).round(4)
        df["pcl_share"] = (df["pre_pcl_ip"] / df["pre_aaa_ip"].replace(0, np.nan)).fillna(0.0).round(4)
        return T.prep_df(df, "P")

    q = f"""
    WITH pre_us AS (
        SELECT u.*, (4 - (2026 - u.season)) * u.pa AS w
        FROM v_us_bat_norm u
        WHERE u.mlbam_id IN ({id_list}) AND u.season BETWEEN 2023 AND 2025
    )
    SELECT
        mlbam_id,
        SUM(pa) AS pre_tot_pa,
        SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) AS pre_mlb_pa,
        SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END) AS pre_aaa_pa,
        SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) AS pre_aa_pa,
        SUM(CASE WHEN league_group = 'PCL' THEN pa ELSE 0 END) AS pre_pcl_pa,
        MAX(age + (2026 - season)) AS debut_age,
        ROUND(SUM(ops * w) / NULLIF(SUM(w), 0), 4) AS pre_ops_raw,
        ROUND(SUM(ops_plus * w) / NULLIF(SUM(w), 0), 1) AS pre_ops_plus,
        ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
        ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
        ROUND(SUM(iso * w) / NULLIF(SUM(w), 0), 4) AS pre_iso,
        ROUND(SUM(k_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct_diff,
        ROUND(SUM(bb_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct_diff,
        ROUND(SUM(iso_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_iso_diff,
        ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
              NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
        ROUND(SUM(CASE WHEN sc_ev IS NOT NULL THEN sc_ev * pa ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_ev IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_ev
    FROM pre_us
    GROUP BY mlbam_id
    HAVING SUM(pa) >= 100
    """
    df = pd.read_sql(q, con)
    df["mlb_share"] = (df["pre_mlb_pa"] / df["pre_tot_pa"]).round(4)
    df["aa_share"] = (df["pre_aa_pa"] / df["pre_tot_pa"]).round(4)
    df["pcl_share"] = (df["pre_pcl_pa"] / df["pre_aaa_pa"].replace(0, np.nan)).fillna(0.0).round(4)
    return T.prep_df(df, "B")


def _metrics(y, p, lo=None, hi=None):
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    rmse = float(np.sqrt(np.mean((y - p) ** 2)))
    mae = float(np.mean(np.abs(y - p)))
    r = float(pearsonr(y, p)[0]) if len(y) >= 3 and np.std(p) > 0 and np.std(y) > 0 else np.nan
    rho = float(spearmanr(y, p)[0]) if len(y) >= 3 and np.std(p) > 0 and np.std(y) > 0 else np.nan
    cov = float(np.mean((y >= lo) & (y <= hi))) if lo is not None else np.nan
    return rmse, mae, r, rho, cov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="2026 KBO 공식 기록 및 크로스워크 강제 재수집")
    args = ap.parse_args()

    bat26_raw, pit26_raw = load_or_fetch_2026(force=args.fetch)
    bat26, pit26, env26 = compute_2026_kbo_env(bat26_raw, pit26_raw)

    con = sqlite3.connect(DB_PATH)
    cw = build_or_load_2026_crosswalk(bat26, pit26, con, force=args.fetch)
    # 2015~2025 학습 평균 기준선(M0) 비교용
    hist_p = pd.read_sql("SELECT kbo_fip_minus, kbo_ip FROM v_panel_pitchers WHERE kbo_ip >= 40", con)
    m0_pit_fip = float(np.average(hist_p["kbo_fip_minus"], weights=np.sqrt(hist_p["kbo_ip"])))
    bundle = pickle.load(open(MODEL_PATH, "rb"))

    bp = pd.read_csv(os.path.join(EXPORTS_DIR, "board_2026_pitchers.csv"))
    bb = pd.read_csv(os.path.join(EXPORTS_DIR, "board_2026_batters.csv"))
    bp_rank = dict(zip(bp["mlbam_id"], bp["rank"]))
    bb_rank = dict(zip(bb["mlbam_id"], bb["rank_us_ops_plus"]))

    # 투수 블라인드 채점
    cw_p = cw[(cw["role"] == "P") & cw["mlbam_id"].notna()].copy()
    cw_p["mlbam_id"] = cw_p["mlbam_id"].astype(int)
    pre_p = build_pre_us_2026(con, cw_p["mlbam_id"].tolist(), "P")
    vp = cw_p.merge(
        pit26[["kbo_player_id", "g", "qs", "ip", "era", "fip", "era_minus", "fip_minus", "k_pct", "bb_pct", "k_bb_pct", "whip"]],
        on="kbo_player_id", how="inner",
    ).merge(pre_p, on="mlbam_id", how="inner")

    fip_pred, fip_sd = T.predict_2stage_pit(bundle["pit"]["fip_minus_2s"], vp)
    k_pred, k_sd = T.predict_from_fit(bundle["pit"]["k_pct"], vp)
    bb_pred, bb_sd = T.predict_from_fit(bundle["pit"]["bb_pct"], vp)
    vp["pred_kbo_fip_minus"] = np.round(fip_pred, 1)
    vp["fip_lo90"] = np.round(fip_pred - 1.645 * fip_sd, 1)
    vp["fip_hi90"] = np.round(fip_pred + 1.645 * fip_sd, 1)
    vp["fip_in90"] = (vp["fip_minus"] >= vp["fip_lo90"]) & (vp["fip_minus"] <= vp["fip_hi90"])
    vp["pred_kbo_k_pct"] = np.round(k_pred * 100, 1)
    vp["act_k_pct"] = np.round(vp["k_pct"] * 100, 1)
    vp["k_in90"] = (vp["k_pct"] >= k_pred - 1.645 * k_sd) & (vp["k_pct"] <= k_pred + 1.645 * k_sd)
    vp["pred_kbo_bb_pct"] = np.round(bb_pred * 100, 1)
    vp["act_bb_pct"] = np.round(vp["bb_pct"] * 100, 1)
    vp["bb_in90"] = (vp["bb_pct"] >= bb_pred - 1.645 * bb_sd) & (vp["bb_pct"] <= bb_pred + 1.645 * bb_sd)
    vp["in_board_2026"] = vp["mlbam_id"].isin(bp_rank)
    vp["board_rank"] = vp["mlbam_id"].map(bp_rank)
    vp["player_group"] = [
        "아시아쿼터(호주·미국경력)" if "호주" in str(c)
        else (f"외국인 (보드 #{int(rk)})" if pd.notna(rk) else "외국인 (비보드·스윙/구원)")
        for c, rk in zip(vp["career"], vp["board_rank"])
    ]
    vp = vp.sort_values("ip", ascending=False).reset_index(drop=True)

    # 타자 블라인드 채점
    cw_b = cw[(cw["role"] == "B") & cw["mlbam_id"].notna()].copy()
    cw_b["mlbam_id"] = cw_b["mlbam_id"].astype(int)
    pre_b = build_pre_us_2026(con, cw_b["mlbam_id"].tolist(), "B")
    con.close()

    vb = cw_b.merge(
        bat26[["kbo_player_id", "g", "pa", "hr", "avg", "obp", "slg", "ops", "ops_plus", "k_pct", "bb_pct", "iso"]],
        on="kbo_player_id", how="inner",
    ).merge(pre_b, on="mlbam_id", how="inner")

    bk_pred, bk_sd = T.predict_from_fit(bundle["bat"]["k_pct"], vb)
    bbb_pred, bbb_sd = T.predict_from_fit(bundle["bat"]["bb_pct"], vb)
    vb["pred_kbo_k_pct"] = np.round(bk_pred * 100, 1)
    vb["k_lo90"] = np.round((bk_pred - 1.645 * bk_sd) * 100, 1)
    vb["k_hi90"] = np.round((bk_pred + 1.645 * bk_sd) * 100, 1)
    vb["act_k_pct"] = np.round(vb["k_pct"] * 100, 1)
    vb["k_in90"] = (vb["k_pct"] >= bk_pred - 1.645 * bk_sd) & (vb["k_pct"] <= bk_pred + 1.645 * bk_sd)
    vb["pred_kbo_bb_pct"] = np.round(bbb_pred * 100, 1)
    vb["bb_lo90"] = np.round((bbb_pred - 1.645 * bbb_sd) * 100, 1)
    vb["bb_hi90"] = np.round((bbb_pred + 1.645 * bbb_sd) * 100, 1)
    vb["act_bb_pct"] = np.round(vb["bb_pct"] * 100, 1)
    vb["bb_in90"] = (vb["bb_pct"] >= bbb_pred - 1.645 * bbb_sd) & (vb["bb_pct"] <= bbb_pred + 1.645 * bbb_sd)
    vb["in_board_2026"] = vb["mlbam_id"].isin(bb_rank)
    vb["board_rank"] = vb["mlbam_id"].map(bb_rank)
    vb["player_group"] = [
        "아시아쿼터(호주·미국경력)" if "호주" in str(c)
        else (f"외국인 (보드 #{int(rk)})" if pd.notna(rk) else "외국인 (비보드)")
        for c, rk in zip(vb["career"], vb["board_rank"])
    ]
    vb = vb.sort_values("pa", ascending=False).reset_index(drop=True)

    # 리포트 출력
    lines = []
    def log(s=""):
        print(s)
        lines.append(s)

    log("=== 2026 KBO 정규시즌 신규 외국인 완전 블라인드 검증 (2015~2025 동결 모델 → 2026 실제 성적) ===")
    log(f"2026 KBO 리그 환경: 평균 ERA={env26['lg_era']:.3f}, FIP상수={env26['lg_fip_const']:.3f}, OPS={env26['lg_ops']:.4f}, 타자 K%={env26['lg_b_k']*100:.1f}%, BB%={env26['lg_b_bb']*100:.1f}%")
    n_asian_p = int(cw[(cw["role"] == "P") & (cw["is_asian_quota"] == 1)].shape[0])
    log(f"2026 신규 외국인 식별: 투수 {len(cw[cw['role']=='P'])}명 중 미국·MiLB 매칭 {len(vp)}명 (아시아쿼터 {n_asian_p}명·NPB 직행 제외) | 타자 {len(cw[cw['role']=='B'])}명 중 매칭 {len(vb)}명")

    vp_q = vp[vp["ip"] >= MIN_PIT_IP].copy()
    rmse_f, mae_f, r_f, rho_f, cov_f = _metrics(vp_q["fip_minus"], vp_q["pred_kbo_fip_minus"], vp_q["fip_lo90"], vp_q["fip_hi90"])
    rmse_m0, _, _, _, _ = _metrics(vp_q["fip_minus"], np.full(len(vp_q), m0_pit_fip))
    _, mae_pk, r_pk, _, _ = _metrics(vp_q["act_k_pct"], vp_q["pred_kbo_k_pct"])
    _, mae_pbb, r_pbb, _, _ = _metrics(vp_q["act_bb_pct"], vp_q["pred_kbo_bb_pct"])
    log(f"\n[1] 2026 신규 투수 블라인드 채점 (IP >= {MIN_PIT_IP:.0f}, n={len(vp_q)}명 | 전체 매칭 {len(vp)}명)")
    log(f"  2단계 FIP-: RMSE={rmse_f:.1f} (M0 평균기준선 {rmse_m0:.1f}) | MAE={mae_f:.1f} | r={r_f:+.3f} (ρ={rho_f:+.3f}) | 90% 구간={cov_f:.0%} ({int(vp_q['fip_in90'].sum())}/{len(vp_q)})")
    log(f"  투수 K%   : r={r_pk:+.3f}, MAE={mae_pk:.1f}%p, 90% 구간={vp_q['k_in90'].mean():.0%} | BB%: r={r_pbb:+.3f}, MAE={mae_pbb:.1f}%p, 90% 구간={vp_q['bb_in90'].mean():.0%}")
    for _, r in vp.iterrows():
        qtag = "규정" if r["ip"] >= MIN_PIT_IP else "소표본"
        btag = f"보드#{int(r['board_rank'])}" if pd.notna(r["board_rank"]) else "비보드(스윙/구원등)"
        log(f"  [{qtag:3s}] {r['player_name_ko']:6s} ({r['name_en']:18s}, {r['team_name']:3s}) | IP {r['ip']:5.1f} ERA {r['era']:5.2f} | "
            f"FIP- 예상 {r['pred_kbo_fip_minus']:5.1f}[{r['fip_lo90']:4.0f}~{r['fip_hi90']:3.0f}]→실제 {r['fip_minus']:5.1f} ({'O' if r['fip_in90'] else 'X'}) | "
            f"K% {r['pred_kbo_k_pct']:4.1f}→{r['act_k_pct']:4.1f} | BB% {r['pred_kbo_bb_pct']:4.1f}→{r['act_bb_pct']:4.1f} | {btag}")

    vb_q = vb[vb["pa"] >= MIN_BAT_PA].copy()
    _, mae_bk, r_bk, rho_bk, _ = _metrics(vb_q["act_k_pct"], vb_q["pred_kbo_k_pct"])
    _, mae_bbb, r_bbb, rho_bbb, _ = _metrics(vb_q["act_bb_pct"], vb_q["pred_kbo_bb_pct"])
    r_ops, rho_ops = float(pearsonr(vb_q["ops_plus"], vb_q["pre_ops_plus"])[0]), float(spearmanr(vb_q["ops_plus"], vb_q["pre_ops_plus"])[0])
    log(f"\n[2] 2026 신규 타자 블라인드 채점 (PA >= {MIN_BAT_PA}, n={len(vb_q)}명 | 전체 매칭 {len(vb)}명)")
    log(f"  타자 K%   : r={r_bk:+.3f} (ρ={rho_bk:+.3f}), MAE={mae_bk:.1f}%p, 90% 구간={vb_q['k_in90'].mean():.0%} ({int(vb_q['k_in90'].sum())}/{len(vb_q)})")
    log(f"  타자 BB%  : r={r_bbb:+.3f} (ρ={rho_bbb:+.3f}), MAE={mae_bbb:.1f}%p, 90% 구간={vb_q['bb_in90'].mean():.0%} ({int(vb_q['bb_in90'].sum())}/{len(vb_q)})")
    log(f"  미국 보정 OPS+ vs 실제 2026 KBO OPS+: r={r_ops:+.3f} (ρ={rho_ops:+.3f})")
    for _, r in vb.iterrows():
        qtag = "규정" if r["pa"] >= MIN_BAT_PA else "소표본"
        btag = f"보드#{int(r['board_rank'])}" if pd.notna(r["board_rank"]) else "비보드"
        log(f"  [{qtag:3s}] {r['player_name_ko']:5s} ({r['name_en']:16s}, {r['team_name']:3s}) | PA {int(r['pa']):3d} OPS {r['ops']:.3f} (OPS+ {r['ops_plus']:5.1f} vs 미국보정 {r['pre_ops_plus']:5.1f}) | "
            f"K% {r['pred_kbo_k_pct']:4.1f}→{r['act_k_pct']:4.1f}({'O' if r['k_in90'] else 'X'}) | "
            f"BB% {r['pred_kbo_bb_pct']:4.1f}→{r['act_bb_pct']:4.1f}({'O' if r['bb_in90'] else 'X'}) | {btag}")

    vp.to_csv(os.path.join(EXPORTS_DIR, "val_2026_blind_pitchers.csv"), index=False, encoding="utf-8-sig")
    vb.to_csv(os.path.join(EXPORTS_DIR, "val_2026_blind_batters.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(RESULTS_DIR, "val_2026_blind_kbo.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n저장 완료: exports/val_2026_blind_pitchers.csv, exports/val_2026_blind_batters.csv, results/val_2026_blind_kbo.txt")


if __name__ == "__main__":
    main()
