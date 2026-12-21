"""
2026 KBO 외국인 영입 후보(투수 144명 · 타자 355명)의 세밀화 트래킹 & 수비 포지션 수집기.

수집 항목:
  1) 투수 (Baseball Savant 2025 마이너 Statcast + 로컬 2025 MLB Statcast + SQLite 다년 이닝):
     - 구종별 RPM(release_spin_rate), 수직 무브(IVB, in/cm), 수평 무브(HB arm-side 기준, in/cm),
       익스텐션(ft), 구종별 헛스윙률(Whiff%)
     - 선발 체력/내구성: 선발당 평균 이닝(IP/GS), 선발당 투구 수(Pitches/GS), 최대 투구 수,
       5이닝+/6이닝+/85구+ 등판 비율, 후반 구속 유지력(70구+ vs 1~25구 Δ구속), 최근 3년(2023~2025) 누적 GS·평균 IP
  2) 타자 (Baseball Savant 2025 마이너 타구 Statcast + 로컬 2025 MLB Statcast + MLB Stats API 수비 기록):
     - 타구 속도(평균/90th/최고 EV mph·km/h), HardHit%(95mph+), Barrel%, SweetSpot%(8~32°), 평균 발사각
     - 타구 방향(좌/우타 보정 Pull% · Cent% · Oppo%, Pull-Air%, GB%/LD%/FB%)
     - 수비 포지션별 실제 출장 경기수·이닝·수비율·실책 (MLB/AAA/AA 2024~2025)

산출물:
  - data/candidate_pitch_tracking.csv   (투수 × 구종별 RPM · IVB · HB · Whiff%)
  - data/candidate_pitcher_stamina.csv  (투수별 구위 요약 + 선발 체력 지표)
  - data/candidate_batter_tracking.csv  (타자별 타구속도 · 타구방향 · 배럴/하드힛)
  - data/candidate_batter_fielding.csv  (타자별 주 포지션 · 포지션별 이닝 요약)
  - data/kbo_scouting.db 내 위 4개 테이블 저장

실행:
  python fetch_tracking_fielding.py
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import glob
import io
import os
import sqlite3
import time

import numpy as np
import pandas as pd
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "kbo_scouting.db")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

PITCH_KO = {
    "FF": "포심", "FA": "포심", "SI": "싱커", "FT": "투심", "FC": "커터",
    "SL": "슬라이더", "ST": "스위퍼", "SV": "슬러브", "CU": "커브",
    "KC": "너클커브", "CS": "슬로우커브", "CH": "체인지업", "FS": "스플리터",
    "FO": "포크볼", "SC": "스크류볼", "KN": "너클볼", "EP": "이퍼스",
}
FASTBALL_CODES = {"FF", "FA", "SI", "FT", "FC"}
SWING_DESCS = {
    "foul", "hit_into_play", "swinging_strike", "swinging_strike_blocked",
    "foul_tip", "missed_bunt", "foul_bunt", "bunt_foul_tip",
}
WHIFF_DESCS = {"swinging_strike", "swinging_strike_blocked", "foul_tip", "missed_bunt"}

OUT_EVENTS_1 = {
    "field_out", "strikeout", "force_out", "fielders_choice_out",
    "sac_fly", "sac_bunt", "other_out", "caught_stealing_2b",
    "caught_stealing_3b", "caught_stealing_home", "pickoff_1b", "pickoff_2b", "pickoff_3b",
}
OUT_EVENTS_2 = {
    "grounded_into_double_play", "double_play", "strikeout_double_play",
    "sac_fly_double_play", "sac_bunt_double_play",
}
OUT_EVENTS_3 = {"triple_play"}


def _parse_ip(val):
    if val is None or val == "":
        return 0.0
    s = str(val).strip()
    if "." in s:
        w, f = s.split(".", 1)
        try:
            return float(w) + int(f) / 3.0
        except Exception:
            return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0


def _is_barrel(ev, la):
    """MLB Statcast 공식 Barrel 근사 판정 (98mph 이상 + 속도별 최적 발사각 구간)"""
    ev = np.asarray(ev, dtype=float)
    la = np.asarray(la, dtype=float)
    ok = np.isfinite(ev) & np.isfinite(la) & (ev >= 98.0)
    # 98mph: [26, 30], 99mph: [25, 31], ..., 116mph+: [8, 50]
    delta = np.clip(ev - 98.0, 0.0, 18.0)
    lo = np.maximum(8.0, 26.0 - delta)
    hi = np.minimum(50.0, 30.0 + delta * 1.111)
    return ok & (la >= lo) & (la <= hi)


def _savant_fetch_chunk(url, timeout=75, retries=3):
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            r.raise_for_status()
            txt = r.text.strip()
            if not txt or "pitch_type" not in txt[:3000]:
                return pd.DataFrame()
            return pd.read_csv(io.StringIO(txt), low_memory=False)
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2.5 * (attempt + 1))
    return pd.DataFrame()


def fetch_savant_minors_pitchers(pids, stat_year=2026):
    """stat_year 마이너(주로 AAA) 투수 Statcast 투구 단위 데이터 일괄 수집 (10명 청크, 3워커)"""
    chunks = [pids[i:i + 10] for i in range(0, len(pids), 10)]
    dfs = []
    usecols = [
        "pitcher", "p_throws", "game_pk", "inning", "at_bat_number", "pitch_number",
        "pitch_type", "description", "events",
        "release_speed", "release_spin_rate", "pfx_x", "pfx_z",
        "release_extension", "release_pos_z",
    ]

    def _job(idx, ch):
        q = "&".join(f"pitchers_lookup%5B%5D={int(p)}" for p in ch)
        url = (
            "https://baseballsavant.mlb.com/statcast-search-minors/csv"
            f"?all=true&player_type=pitcher&{q}&hfSea={stat_year}%7C&hfGT=R%7C&minors=true&type=details"
        )
        df = _savant_fetch_chunk(url, timeout=85)
        if len(df) > 0:
            keep = [c for c in usecols if c in df.columns]
            df = df[keep].copy()
            df["src_level"] = "AAA"
        return idx, len(ch), df

    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_job, i, ch) for i, ch in enumerate(chunks)]
        for fut in as_completed(futs):
            idx, n_ch, df = fut.result()
            if len(df) > 0:
                dfs.append(df)
            print(f"  [Savant {stat_year} AAA 투수] 청크 {idx + 1}/{len(chunks)} ({n_ch}명) → {len(df):,}구", flush=True)
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


def fetch_savant_minors_batters(bids, stat_year=2026):
    """stat_year 마이너(주로 AAA) 타자 인플레이 타구 Statcast 일괄 수집 (30명 청크, 3워커)"""
    chunks = [bids[i:i + 30] for i in range(0, len(bids), 30)]
    dfs = []
    usecols = [
        "batter", "stand", "pitch_type", "events", "bb_type",
        "launch_speed", "launch_angle", "hc_x", "hc_y", "hit_distance_sc",
    ]

    def _job(idx, ch):
        q = "&".join(f"batters_lookup%5B%5D={int(b)}" for b in ch)
        url = (
            "https://baseballsavant.mlb.com/statcast-search-minors/csv"
            f"?all=true&player_type=batter&{q}&hfSea={stat_year}%7C&hfGT=R%7C&minors=true&type=details"
            "&metric_1=api_h_launch_speed&metric_1_gt=1"
        )
        df = _savant_fetch_chunk(url, timeout=75)
        if len(df) > 0:
            keep = [c for c in usecols if c in df.columns]
            df = df[keep].copy()
            df["src_level"] = "AAA"
        return idx, len(ch), df

    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(_job, i, ch) for i, ch in enumerate(chunks)]
        for fut in as_completed(futs):
            idx, n_ch, df = fut.result()
            if len(df) > 0:
                dfs.append(df)
            print(f"  [Savant {stat_year} AAA 타자] 청크 {idx + 1}/{len(chunks)} ({n_ch}명) → {len(df):,}타구", flush=True)
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()


def load_local_mlb_statcast(pids_set, bids_set, stat_year=2026):
    """로컬 stat_year MLB Statcast CSV가 있으면 MLB 등판/타석 데이터 보완 (4A 후보 누락 방지)"""
    matches = sorted(glob.glob(os.path.join(os.path.dirname(ROOT), f"statcast_{stat_year}-*.csv")))
    if not matches:
        return pd.DataFrame(), pd.DataFrame()
    csv_path = matches[-1]
    cols = [
        "game_type", "pitcher", "batter", "p_throws", "stand",
        "game_pk", "inning", "at_bat_number", "pitch_number",
        "pitch_type", "description", "events", "type", "bb_type",
        "release_speed", "release_spin_rate", "pfx_x", "pfx_z",
        "release_extension", "release_pos_z",
        "launch_speed", "launch_angle", "hc_x", "hc_y", "hit_distance_sc",
    ]
    df = pd.read_csv(csv_path, usecols=cols, low_memory=False)
    df = df[df["game_type"] == "R"].copy()
    p_mlb = df[df["pitcher"].isin(pids_set)].copy()
    p_mlb["src_level"] = "MLB"
    b_mlb = df[(df["batter"].isin(bids_set)) & (df["type"] == "X") & df["launch_speed"].notna()].copy()
    b_mlb["src_level"] = "MLB"
    print(f"  [로컬 {stat_year} MLB Statcast 보완: {os.path.basename(csv_path)}] 투수 {p_mlb['pitcher'].nunique()}명 ({len(p_mlb):,}구) · 타자 {b_mlb['batter'].nunique()}명 ({len(b_mlb):,}타구)", flush=True)
    return p_mlb, b_mlb


def summarize_pitchers(p_all, con, pids, stat_year=2026):
    """구종별 RPM·무브·Whiff% 및 투수별 선발 체력·구위 요약 산출"""
    # 1) SQLite 다년(stat_year-2 ~ stat_year) 이닝·선발 등판 내구성
    mp = pd.read_sql(
        f"SELECT mlbam_id, season, level, g, gs, ip, tbf FROM mlb_milb_pitching WHERE season BETWEEN {stat_year - 2} AND {stat_year}",
        con,
    )
    mp = mp[mp["mlbam_id"].isin(pids)].copy()
    mp_yr = mp.groupby(["mlbam_id", "season"], as_index=False).agg(
        g=("g", "sum"), gs=("gs", "sum"), ip=("ip", "sum"), tbf=("tbf", "sum")
    )
    mp_cur = mp_yr[mp_yr["season"] == stat_year].set_index("mlbam_id")
    mp_3y = mp_yr.groupby("mlbam_id").agg(
        seasons_3y=("season", "nunique"),
        gs_3y_tot=("gs", "sum"),
        ip_3y_tot=("ip", "sum"),
        ip_3y_avg=("ip", "mean"),
    )

    if len(p_all) == 0:
        return pd.DataFrame(), pd.DataFrame()

    p = p_all.dropna(subset=["pitcher", "pitch_type"]).copy()
    p["pitcher"] = p["pitcher"].astype(int)
    p["is_swing"] = p["description"].isin(SWING_DESCS).astype(int)
    p["is_whiff"] = p["description"].isin(WHIFF_DESCS).astype(int)
    # Statcast pfx_x: 포수 시점 (+ = 1루쪽, - = 3루쪽). 우완 암사이드 = 3루쪽(-x), 좌완 암사이드 = 1루쪽(+x)
    p["hb_arm_in"] = np.where(p["p_throws"] == "R", -p["pfx_x"], p["pfx_x"]) * 12.0
    p["ivb_in"] = p["pfx_z"] * 12.0

    # 구종별 집계 (AAA+MLB 통합, 3% 미만 희소 구종 포함하되 요약에서 5%+ 필터)
    tot_p = p.groupby("pitcher").size().rename("total_tracked_pitches")
    lvls = p.groupby("pitcher")["src_level"].apply(lambda s: "+".join(sorted(set(s)))).rename("tracking_level")
    ars = p.groupby(["pitcher", "pitch_type"], as_index=False).agg(
        pitches=("release_speed", "size"),
        avg_speed_mph=("release_speed", "mean"),
        avg_spin_rpm=("release_spin_rate", "mean"),
        ivb_in=("ivb_in", "mean"),
        hb_arm_in=("hb_arm_in", "mean"),
        avg_ext_ft=("release_extension", "mean"),
        swings=("is_swing", "sum"),
        whiffs=("is_whiff", "sum"),
    )
    ars = ars.merge(tot_p, on="pitcher").merge(lvls, on="pitcher")
    ars["usage_pct"] = (ars["pitches"] / ars["total_tracked_pitches"] * 100.0).round(1)
    ars["avg_speed_kmh"] = (ars["avg_speed_mph"] * 1.60934).round(1)
    ars["avg_speed_mph"] = ars["avg_speed_mph"].round(1)
    ars["avg_spin_rpm"] = ars["avg_spin_rpm"].round(0)
    ars["ivb_in"] = ars["ivb_in"].round(1)
    ars["ivb_cm"] = (ars["ivb_in"] * 2.54).round(1)
    ars["hb_arm_in"] = ars["hb_arm_in"].round(1)
    ars["hb_arm_cm"] = (ars["hb_arm_in"] * 2.54).round(1)
    ars["avg_ext_ft"] = ars["avg_ext_ft"].round(2)
    ars["whiff_pct"] = np.where(ars["swings"] >= 15, (ars["whiffs"] / ars["swings"] * 100.0).round(1), np.nan)
    ars["pitch_name_ko"] = ars["pitch_type"].map(lambda c: PITCH_KO.get(c, c))
    ars = ars.rename(columns={"pitcher": "mlbam_id"})

    # 2) 선발 등판(game_pk 내 min inning == 1)별 체력 지표 계산
    p_sorted = p.sort_values(["pitcher", "game_pk", "at_bat_number", "pitch_number"]).copy()
    p_sorted["start_pc"] = p_sorted.groupby(["pitcher", "game_pk"]).cumcount() + 1

    # 각 타석 종료 이벤트로 아웃 카운트 추정
    ev = p_sorted["events"].fillna("")
    p_sorted["outs_ev"] = np.where(
        ev.isin(OUT_EVENTS_1), 1,
        np.where(ev.isin(OUT_EVENTS_2), 2, np.where(ev.isin(OUT_EVENTS_3), 3, 0)),
    )

    g_out = p_sorted.groupby(["pitcher", "game_pk"], as_index=False).agg(
        min_inn=("inning", "min"),
        max_inn=("inning", "max"),
        n_pitches=("start_pc", "max"),
        outs_rec=("outs_ev", "sum"),
    )
    starts = g_out[g_out["min_inn"] == 1].copy()
    starts["ip_est"] = starts["outs_rec"] / 3.0

    # 등판 내 초반(1~25구) vs 후반(70구+) 직구 구속 유지력
    fb_p = p_sorted[p_sorted["pitch_type"].isin(FASTBALL_CODES) & p_sorted["release_speed"].notna()].copy()
    st_keys = set(zip(starts["pitcher"], starts["game_pk"]))
    fb_p = fb_p[[k in st_keys for k in zip(fb_p["pitcher"], fb_p["game_pk"])]]
    early_v = fb_p[fb_p["start_pc"] <= 25].groupby(["pitcher", "game_pk"])["release_speed"].mean()
    late_v = fb_p[fb_p["start_pc"] >= 70].groupby(["pitcher", "game_pk"])["release_speed"].mean()
    v_cmp = pd.concat([early_v.rename("v_early"), late_v.rename("v_late")], axis=1).dropna().reset_index()
    v_cmp["delta_mph"] = v_cmp["v_late"] - v_cmp["v_early"]
    v_agg = v_cmp.groupby("pitcher").agg(
        n_late_starts=("delta_mph", "size"),
        late_velo_delta_mph=("delta_mph", "mean"),
    )

    st_agg = starts.groupby("pitcher").agg(
        tracked_starts=("game_pk", "size"),
        pitches_per_start=("n_pitches", "mean"),
        max_pitches_start=("n_pitches", "max"),
        pct_85p_starts=("n_pitches", lambda s: (s >= 85).mean() * 100.0),
        ip_per_start_trk=("ip_est", "mean"),
        pct_5ip_starts=("outs_rec", lambda s: (s >= 15).mean() * 100.0),
        pct_6ip_starts=("outs_rec", lambda s: (s >= 18).mean() * 100.0),
    ).join(v_agg, how="left")

    # 투수별 대표 직구·최고 변화구 구위 요약
    summ_rows = []
    for pid in pids:
        sub = ars[ars["mlbam_id"] == pid].sort_values("usage_pct", ascending=False)
        fb = sub[sub["pitch_type"].isin(FASTBALL_CODES)]
        brk = sub[~sub["pitch_type"].isin(FASTBALL_CODES) & (sub["usage_pct"] >= 8.0)]
        rec = {"mlbam_id": int(pid)}
        if len(sub) > 0:
            rec["tracking_level"] = str(sub["tracking_level"].iloc[0])
            rec["total_tracked_pitches"] = int(sub["total_tracked_pitches"].iloc[0])
            rec["avg_ext_ft"] = round(float(np.average(sub["avg_ext_ft"].fillna(sub["avg_ext_ft"].mean()), weights=sub["pitches"])), 2) if sub["avg_ext_ft"].notna().any() else np.nan
        else:
            rec["tracking_level"] = ""
            rec["total_tracked_pitches"] = 0
            rec["avg_ext_ft"] = np.nan

        if len(fb) > 0:
            f0 = fb.iloc[0]
            rec["fb_spin_rpm"] = float(f0["avg_spin_rpm"]) if pd.notna(f0["avg_spin_rpm"]) else np.nan
            rec["fb_ivb_in"] = float(f0["ivb_in"]) if pd.notna(f0["ivb_in"]) else np.nan
            rec["fb_hb_arm_in"] = float(f0["hb_arm_in"]) if pd.notna(f0["hb_arm_in"]) else np.nan
            rec["fb_whiff_pct"] = float(f0["whiff_pct"]) if pd.notna(f0["whiff_pct"]) else np.nan
        else:
            rec["fb_spin_rpm"] = rec["fb_ivb_in"] = rec["fb_hb_arm_in"] = rec["fb_whiff_pct"] = np.nan

        if len(brk) > 0:
            # 헛스윙률 우선, 없으면 구사율 최상위 변화구
            brk_ord = brk.sort_values(["whiff_pct", "usage_pct"], ascending=[False, False], na_position="last")
            b0 = brk_ord.iloc[0]
            rec["best_sec_pitch"] = str(b0["pitch_name_ko"])
            rec["best_sec_spin_rpm"] = float(b0["avg_spin_rpm"]) if pd.notna(b0["avg_spin_rpm"]) else np.nan
            rec["best_sec_hb_in"] = float(b0["hb_arm_in"]) if pd.notna(b0["hb_arm_in"]) else np.nan
            rec["best_sec_ivb_in"] = float(b0["ivb_in"]) if pd.notna(b0["ivb_in"]) else np.nan
            rec["best_sec_whiff_pct"] = float(b0["whiff_pct"]) if pd.notna(b0["whiff_pct"]) else np.nan
        else:
            rec["best_sec_pitch"] = ""
            rec["best_sec_spin_rpm"] = rec["best_sec_hb_in"] = rec["best_sec_ivb_in"] = rec["best_sec_whiff_pct"] = np.nan

        # stat_year 공식 IP/GS + 다년 내구성 (순수 선발 비중 80%↑일 때만 총이닝/선발수 보완 허용)
        if pid in mp_cur.index:
            r25 = mp_cur.loc[pid]
            rec["ip_latest"] = round(float(r25["ip"]), 1)
            rec["gs_latest"] = int(r25["gs"])
            rec["g_latest"] = int(r25["g"])
            gs_ratio = float(r25["gs"]) / float(r25["g"]) if r25["g"] > 0 else 0.0
            raw_ip_gs = float(r25["ip"]) / float(r25["gs"]) if (r25["gs"] > 0 and gs_ratio >= 0.80) else np.nan
        else:
            rec["ip_latest"] = np.nan
            rec["gs_latest"] = 0
            rec["g_latest"] = 0
            gs_ratio = 0.0
            raw_ip_gs = np.nan

        if pid in mp_3y.index:
            r3 = mp_3y.loc[pid]
            rec["gs_3y_tot"] = int(r3["gs_3y_tot"])
            rec["ip_3y_avg"] = round(float(r3["ip_3y_avg"]), 1)
        else:
            rec["gs_3y_tot"] = 0
            rec["ip_3y_avg"] = np.nan

        if pid in st_agg.index:
            rs = st_agg.loc[pid]
            rec["tracked_starts"] = int(rs["tracked_starts"])
            rec["pitches_per_start"] = round(float(rs["pitches_per_start"]), 1)
            rec["max_pitches_start"] = int(rs["max_pitches_start"])
            rec["pct_85p_starts"] = round(float(rs["pct_85p_starts"]), 1)
            rec["ip_per_start"] = round(float(rs["ip_per_start_trk"]), 2) if rs["tracked_starts"] >= 1 else (round(raw_ip_gs, 2) if pd.notna(raw_ip_gs) else np.nan)
            rec["pct_5ip_starts"] = round(float(rs["pct_5ip_starts"]), 1)
            rec["pct_6ip_starts"] = round(float(rs["pct_6ip_starts"]), 1)
            if pd.notna(rs["n_late_starts"]) and rs["n_late_starts"] >= 4:
                rec["late_velo_delta_mph"] = round(float(rs["late_velo_delta_mph"]), 2)
                rec["late_velo_delta_kmh"] = round(float(rs["late_velo_delta_mph"]) * 1.60934, 2)
                rec["n_late_starts"] = int(rs["n_late_starts"])
            else:
                rec["late_velo_delta_mph"] = rec["late_velo_delta_kmh"] = np.nan
                rec["n_late_starts"] = int(rs["n_late_starts"]) if pd.notna(rs["n_late_starts"]) else 0
        else:
            rec["tracked_starts"] = 0
            rec["pitches_per_start"] = np.nan
            rec["max_pitches_start"] = np.nan
            rec["pct_85p_starts"] = np.nan
            rec["ip_per_start"] = round(raw_ip_gs, 2) if pd.notna(raw_ip_gs) else np.nan
            rec["pct_5ip_starts"] = rec["pct_6ip_starts"] = np.nan
            rec["late_velo_delta_mph"] = rec["late_velo_delta_kmh"] = np.nan
            rec["n_late_starts"] = 0

        # KBO 선발 체력·역할 등급 (직전 시즌 선발 횟수·비중 + 미국 IP/GS 기준)
        ip_s = rec["ip_per_start"]
        pc_s = rec["pitches_per_start"]
        ip_cur = rec["ip_latest"]
        gs_cur = rec["gs_latest"]
        yr_s = str(stat_year)[-2:]
        if gs_cur == 0:
            rec["stamina_grade"] = f"불펜 전환 ({yr_s}년 0선발 · 과거 선발)"
        elif gs_cur < 8 and gs_ratio < 0.50:
            rec["stamina_grade"] = "선발 전환·스윙맨 (미국 4.3↓)"
        elif pd.notna(ip_s) and ip_s >= 5.0 and gs_cur >= 8 and ((pd.notna(pc_s) and pc_s >= 78) or (pd.notna(ip_cur) and ip_cur >= 115)):
            rec["stamina_grade"] = "이닝이터 (미국 5.0+)"
        elif pd.notna(ip_s) and ip_s >= 4.3 and gs_cur >= 8:
            rec["stamina_grade"] = "선발 적합 (미국 4.3~5.0)"
        elif pd.notna(ip_s):
            rec["stamina_grade"] = "선발 전환·스윙맨 (미국 4.3↓)"
        else:
            rec["stamina_grade"] = "미확인"

        summ_rows.append(rec)

    return ars, pd.DataFrame(summ_rows)


def summarize_batters(b_all, bids):
    """타자별 타구 속도(EV · HardHit · Barrel · SweetSpot) & 타구 방향(Pull/Cent/Oppo/Pull-Air)"""
    if len(b_all) == 0:
        return pd.DataFrame()
    b = b_all.dropna(subset=["batter", "launch_speed"]).copy()
    b["batter"] = b["batter"].astype(int)
    b["hard_hit"] = (b["launch_speed"] >= 95.0).astype(int)
    b["barrel"] = _is_barrel(b["launch_speed"], b["launch_angle"]).astype(int)
    b["sweet_spot"] = b["launch_angle"].between(8.0, 32.0).astype(int)

    # 타구 방향: 홈플레이트 (125.42, 198.27) 기준 스프레이 각도 → 타석(stand) 보정
    has_hc = b["hc_x"].notna() & b["hc_y"].notna() & b["stand"].isin(["R", "L"])
    spray = np.degrees(np.arctan2(b["hc_x"] - 125.42, 198.27 - b["hc_y"]))
    pull_ang = np.where(b["stand"] == "R", -spray, spray)
    b["is_pull"] = np.where(has_hc, (pull_ang > 15.0).astype(float), np.nan)
    b["is_cent"] = np.where(has_hc, ((pull_ang >= -15.0) & (pull_ang <= 15.0)).astype(float), np.nan)
    b["is_oppo"] = np.where(has_hc, (pull_ang < -15.0).astype(float), np.nan)
    is_air = b["bb_type"].isin(["fly_ball", "line_drive"])
    b["is_pull_air"] = np.where(has_hc, ((pull_ang > 15.0) & is_air).astype(float), np.nan)
    b["is_gb"] = (b["bb_type"] == "ground_ball").astype(float)
    b["is_ld"] = (b["bb_type"] == "line_drive").astype(float)
    b["is_fb"] = b["bb_type"].isin(["fly_ball", "popup"]).astype(float)

    rows = []
    for bid in bids:
        sub = b[b["batter"] == bid]
        rec = {"mlbam_id": int(bid), "n_bip_tracked": int(len(sub))}
        if len(sub) < 20:
            rec.update({
                "tracking_level": "", "avg_ev_mph": np.nan, "avg_ev_kmh": np.nan,
                "ev90_mph": np.nan, "max_ev_mph": np.nan, "max_ev_kmh": np.nan,
                "hard_hit_pct": np.nan, "barrel_pct": np.nan, "sweet_spot_pct": np.nan,
                "avg_la": np.nan, "pull_pct": np.nan, "cent_pct": np.nan, "oppo_pct": np.nan,
                "pull_air_pct": np.nan, "gb_pct_trk": np.nan, "ld_pct_trk": np.nan, "fb_pct_trk": np.nan,
                "spray_type": "미확인",
            })
            rows.append(rec)
            continue

        avg_ev = float(sub["launch_speed"].mean())
        ev90 = float(np.percentile(sub["launch_speed"], 90))
        max_ev = float(sub["launch_speed"].max())
        pull_p = float(sub["is_pull"].mean() * 100.0) if sub["is_pull"].notna().sum() >= 15 else np.nan
        cent_p = float(sub["is_cent"].mean() * 100.0) if sub["is_cent"].notna().sum() >= 15 else np.nan
        oppo_p = float(sub["is_oppo"].mean() * 100.0) if sub["is_oppo"].notna().sum() >= 15 else np.nan
        pull_air = float(sub["is_pull_air"].mean() * 100.0) if sub["is_pull_air"].notna().sum() >= 15 else np.nan

        if pd.notna(pull_p) and pull_p >= 46.0:
            stype = "당겨치기형 (Pull)"
        elif pd.notna(oppo_p) and oppo_p >= 28.0:
            stype = "밀어치기·스프레이형 (Oppo)"
        elif pd.notna(pull_p):
            stype = "전방향 스프레이형 (Balanced)"
        else:
            stype = "미확인"

        rec.update({
            "tracking_level": "+".join(sorted(set(sub["src_level"]))),
            "avg_ev_mph": round(avg_ev, 1),
            "avg_ev_kmh": round(avg_ev * 1.60934, 1),
            "ev90_mph": round(ev90, 1),
            "max_ev_mph": round(max_ev, 1),
            "max_ev_kmh": round(max_ev * 1.60934, 1),
            "hard_hit_pct": round(float(sub["hard_hit"].mean() * 100.0), 1),
            "barrel_pct": round(float(sub["barrel"].mean() * 100.0), 1),
            "sweet_spot_pct": round(float(sub["sweet_spot"].mean() * 100.0), 1),
            "avg_la": round(float(sub["launch_angle"].mean()), 1),
            "pull_pct": round(pull_p, 1) if pd.notna(pull_p) else np.nan,
            "cent_pct": round(cent_p, 1) if pd.notna(cent_p) else np.nan,
            "oppo_pct": round(oppo_p, 1) if pd.notna(oppo_p) else np.nan,
            "pull_air_pct": round(pull_air, 1) if pd.notna(pull_air) else np.nan,
            "gb_pct_trk": round(float(sub["is_gb"].mean() * 100.0), 1),
            "ld_pct_trk": round(float(sub["is_ld"].mean() * 100.0), 1),
            "fb_pct_trk": round(float(sub["is_fb"].mean() * 100.0), 1),
            "spray_type": stype,
        })
        rows.append(rec)
    return pd.DataFrame(rows)


def fetch_batter_fielding(bids, stat_year=2026):
    """MLB Stats API(MLB·AAA·AA, 최근 2시즌)에서 타자 포지션별 수비 경기·이닝·수비율 수집"""
    bids_set = set(int(b) for b in bids)
    sess = requests.Session()
    sess.headers.update(HEADERS)
    raw_rows = []
    for yr in (stat_year, stat_year - 1):
        for sid, lvl in ((1, "MLB"), (11, "AAA"), (12, "AA")):
            offset = 0
            limit = 500
            while True:
                url = (
                    "https://statsapi.mlb.com/api/v1/stats"
                    f"?stats=season&group=fielding&season={yr}&sportId={sid}"
                    f"&playerPool=ALL&limit={limit}&offset={offset}"
                )
                for attempt in range(3):
                    try:
                        r = sess.get(url, timeout=25)
                        r.raise_for_status()
                        payload = r.json()
                        break
                    except Exception:
                        if attempt == 2:
                            raise
                        time.sleep(1.0 * (attempt + 1))
                blocks = payload.get("stats") or []
                if not blocks:
                    break
                splits = blocks[0].get("splits") or []
                if not splits:
                    break
                for sp in splits:
                    pid = (sp.get("player") or {}).get("id")
                    if pid is None or int(pid) not in bids_set:
                        continue
                    pos = (sp.get("position") or {}).get("abbreviation", "")
                    st = sp.get("stat") or {}
                    raw_rows.append({
                        "mlbam_id": int(pid),
                        "season": yr,
                        "level": lvl,
                        "pos": pos,
                        "games": int(st.get("gamesPlayed") or st.get("games") or 0),
                        "innings": _parse_ip(st.get("innings")),
                        "errors": int(st.get("errors") or 0),
                        "chances": int(st.get("chances") or 0),
                    })
                total = blocks[0].get("totalSplits", 0)
                offset += limit
                if offset >= total:
                    break
                time.sleep(0.03)
    print(f"  [StatsAPI 수비 기록] {stat_year - 1}~{stat_year} 타자 수비 분할 {len(raw_rows):,}행 수집", flush=True)
    fdf = pd.DataFrame(raw_rows)

    def _pos_group(primary, def_inn):
        if primary in ("DH", "") or def_inn < 40:
            return "1B/DH 전담"
        if primary == "C":
            return "포수 (C)"
        if primary == "CF":
            return "중견수 (CF)"
        if primary in ("LF", "RF", "OF"):
            return "코너 외야 (LF/RF)"
        if primary in ("SS", "2B"):
            return "센터 내야 (2B/SS)"
        if primary == "3B":
            return "3루수 (3B)"
        if primary == "1B":
            return "1루수 (1B)"
        return "유틸리티"

    out_rows = []
    span_tag = f"{str(stat_year - 1)[-2:]}~{str(stat_year)[-2:]}"
    for bid in bids:
        sub_cur = fdf[(fdf["mlbam_id"] == bid) & (fdf["season"] == stat_year) & (~fdf["pos"].isin(["P", "DH"]))] if len(fdf) else pd.DataFrame()
        sub_all = fdf[(fdf["mlbam_id"] == bid) & (~fdf["pos"].isin(["P", "DH"]))] if len(fdf) else pd.DataFrame()
        use = sub_cur if (len(sub_cur) > 0 and sub_cur["innings"].sum() >= 30) else sub_all
        yr_tag = str(stat_year) if (len(sub_cur) > 0 and sub_cur["innings"].sum() >= 30) else span_tag

        if len(use) == 0 or use["innings"].sum() < 10:
            out_rows.append({
                "mlbam_id": int(bid),
                "primary_pos": "DH",
                "pos_group": "1B/DH 전담",
                "playable_positions": "DH",
                "def_innings_latest": 0.0,
                "def_fld_pct": np.nan,
                "def_errors": 0,
                "pos_summary": "DH/수비 이닝 매우 적음",
                "is_multi_pos": 0,
            })
            continue

        by_pos = use.groupby("pos", as_index=False).agg(
            games=("games", "sum"), innings=("innings", "sum"),
            errors=("errors", "sum"), chances=("chances", "sum"),
        ).sort_values("innings", ascending=False)
        tot_inn = float(by_pos["innings"].sum())
        tot_ch = int(by_pos["chances"].sum())
        tot_err = int(by_pos["errors"].sum())
        primary = str(by_pos.iloc[0]["pos"])
        playable = by_pos[(by_pos["innings"] >= 45) | (by_pos["pos"] == primary)]["pos"].tolist()
        parts = [f"{r['pos']} {int(round(r['innings']))}이닝" for _, r in by_pos.head(4).iterrows() if r["innings"] >= 9]
        if yr_tag == span_tag:
            parts_txt = f"({span_tag}) " + " · ".join(parts)
        else:
            parts_txt = " · ".join(parts)
        inn_cur = float(sub_cur["innings"].sum()) if len(sub_cur) else 0.0
        fld_pct = round(1.0 - tot_err / tot_ch, 3) if tot_ch >= 20 else np.nan

        out_rows.append({
            "mlbam_id": int(bid),
            "primary_pos": primary,
            "pos_group": _pos_group(primary, tot_inn),
            "playable_positions": ",".join(playable),
            "def_innings_latest": round(inn_cur, 1),
            "def_fld_pct": fld_pct,
            "def_errors": tot_err,
            "pos_summary": parts_txt or primary,
            "is_multi_pos": int(len(playable) >= 2),
        })
    return pd.DataFrame(out_rows)


def main():
    t0 = time.time()
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=2027, help="대상 KBO 영입 시즌 (2026 또는 2027)")
    ap.add_argument("--full", action="store_true")
    args = ap.parse_args()
    target_yr = args.target
    stat_year = target_yr - 1
    full_refresh = args.full
    sfx = "" if target_yr == 2026 else f"_{target_yr}"

    con = sqlite3.connect(DB_PATH)
    pids = pd.read_sql(f"SELECT mlbam_id FROM v_candidates_{target_yr}_pit", con)["mlbam_id"].astype(int).tolist()
    bids = pd.read_sql(f"SELECT mlbam_id FROM v_candidates_{target_yr}_bat", con)["mlbam_id"].astype(int).tolist()
    print(f"대상 후보({target_yr} 보드 · {stat_year} 트래킹): 투수 {len(pids)}명 · 타자 {len(bids)}명 (full={full_refresh})", flush=True)

    p_ars_tbl = f"candidate_pitch_tracking{sfx}"
    p_stm_tbl = f"candidate_pitcher_stamina{sfx}"
    b_trk_tbl = f"candidate_batter_tracking{sfx}"
    b_fld_tbl = f"candidate_batter_fielding{sfx}"

    p_ars_csv = os.path.join(DATA_DIR, f"{p_ars_tbl}.csv")
    p_stm_csv = os.path.join(DATA_DIR, f"{p_stm_tbl}.csv")
    b_trk_csv = os.path.join(DATA_DIR, f"{b_trk_tbl}.csv")
    b_fld_csv = os.path.join(DATA_DIR, f"{b_fld_tbl}.csv")

    prev_ars = pd.read_csv(p_ars_csv) if (not full_refresh and os.path.exists(p_ars_csv)) else pd.DataFrame()
    prev_stm = pd.read_csv(p_stm_csv) if (not full_refresh and os.path.exists(p_stm_csv)) else pd.DataFrame()
    prev_btrk = pd.read_csv(b_trk_csv) if (not full_refresh and os.path.exists(b_trk_csv)) else pd.DataFrame()

    done_pids = set(prev_stm["mlbam_id"].astype(int)) if len(prev_stm) > 0 else set()
    done_bids = set(prev_btrk["mlbam_id"].astype(int)) if len(prev_btrk) > 0 else set()
    new_pids = [p for p in pids if p not in done_pids]
    new_bids = [b for b in bids if b not in done_bids]
    print(f"증분 대상: 신규 투수 {len(new_pids)}명 (기존 재사용 {len(pids) - len(new_pids)}명) · 신규 타자 {len(new_bids)}명 (기존 재사용 {len(bids) - len(new_bids)}명)", flush=True)

    # 1) 로컬 stat_year MLB Statcast 보완 로드 (신규 대상만)
    if new_pids or new_bids:
        p_mlb, b_mlb = load_local_mlb_statcast(set(new_pids), set(new_bids), stat_year=stat_year)
    else:
        p_mlb, b_mlb = pd.DataFrame(), pd.DataFrame()

    # 2) Savant stat_year 마이너(AAA) 투수·타자 트래킹 증분 수집
    p_aaa = fetch_savant_minors_pitchers(new_pids, stat_year=stat_year) if new_pids else pd.DataFrame()
    b_aaa = fetch_savant_minors_batters(new_bids, stat_year=stat_year) if new_bids else pd.DataFrame()

    p_all = pd.concat([d for d in (p_aaa, p_mlb) if len(d) > 0], ignore_index=True) if (len(p_aaa) or len(p_mlb)) else pd.DataFrame()
    b_all = pd.concat([d for d in (b_aaa, b_mlb) if len(d) > 0], ignore_index=True) if (len(b_aaa) or len(b_mlb)) else pd.DataFrame()

    # 3) 투수 구종 트래킹 + 선발 체력 집계 후 기존 데이터와 병합
    if new_pids:
        new_ars, new_stm = summarize_pitchers(p_all, con, new_pids, stat_year=stat_year)
    else:
        new_ars, new_stm = pd.DataFrame(), pd.DataFrame()
    keep_ars = prev_ars[prev_ars["mlbam_id"].isin(pids)] if len(prev_ars) else pd.DataFrame()
    keep_stm = prev_stm[prev_stm["mlbam_id"].isin(pids)] if len(prev_stm) else pd.DataFrame()
    ars_df = pd.concat([d for d in (keep_ars, new_ars) if len(d) > 0], ignore_index=True).sort_values(["mlbam_id", "usage_pct"], ascending=[True, False]).reset_index(drop=True)
    stam_df = pd.concat([d for d in (keep_stm, new_stm) if len(d) > 0], ignore_index=True).drop_duplicates(subset=["mlbam_id"], keep="last").sort_values("mlbam_id").reset_index(drop=True)

    # 4) 타자 타구속도·타구방향 집계(병합) + MLB Stats API 수비 포지션 전체 수집
    new_btrk = summarize_batters(b_all, new_bids) if new_bids else pd.DataFrame()
    keep_btrk = prev_btrk[prev_btrk["mlbam_id"].isin(bids)] if len(prev_btrk) else pd.DataFrame()
    b_trk_df = pd.concat([d for d in (keep_btrk, new_btrk) if len(d) > 0], ignore_index=True).drop_duplicates(subset=["mlbam_id"], keep="last").sort_values("mlbam_id").reset_index(drop=True)
    b_fld_df = fetch_batter_fielding(bids, stat_year=stat_year)

    # 5) CSV & SQLite 저장
    ars_df.to_csv(p_ars_csv, index=False, encoding="utf-8-sig")
    stam_df.to_csv(p_stm_csv, index=False, encoding="utf-8-sig")
    b_trk_df.to_csv(b_trk_csv, index=False, encoding="utf-8-sig")
    b_fld_df.to_csv(b_fld_csv, index=False, encoding="utf-8-sig")

    ars_df.to_sql(p_ars_tbl, con, if_exists="replace", index=False)
    stam_df.to_sql(p_stm_tbl, con, if_exists="replace", index=False)
    b_trk_df.to_sql(b_trk_tbl, con, if_exists="replace", index=False)
    b_fld_df.to_sql(b_fld_tbl, con, if_exists="replace", index=False)
    con.close()

    p_cov = int(stam_df["fb_spin_rpm"].notna().sum())
    p_st_cov = int(stam_df["ip_per_start"].notna().sum())
    p_lv_cov = int(stam_df["late_velo_delta_kmh"].notna().sum())
    b_ev_cov = int(b_trk_df["avg_ev_mph"].notna().sum())
    b_sp_cov = int(b_trk_df["pull_pct"].notna().sum())
    b_fl_cov = int((b_fld_df["primary_pos"] != "DH").sum())
    print("\n=== 세밀화 트래킹 & 수비 수집 완료 ===", flush=True)
    print(f"  투수 ({len(pids)}명): RPM/무브 확보 {p_cov}명 ({p_cov/len(pids):.1%}) · IP/GS 확보 {p_st_cov}명 ({p_st_cov/len(pids):.1%}) · 후반구속유지 확보 {p_lv_cov}명 ({p_lv_cov/len(pids):.1%})", flush=True)
    print(f"  타자 ({len(bids)}명): 타구속도 확보 {b_ev_cov}명 ({b_ev_cov/len(bids):.1%}) · 타구방향 확보 {b_sp_cov}명 ({b_sp_cov/len(bids):.1%}) · 야수 수비포지션 {b_fl_cov}명 ({b_fl_cov/len(bids):.1%})", flush=True)
    print(f"  총 소요 시간: {time.time() - t0:.1f}초", flush=True)


if __name__ == "__main__":
    main()
