"""
공식 MLB Stats API(MLB·Triple-A·Double-A, PCL/IL 리그 구분 포함) 및
Baseball Savant Statcast 리더보드(2015~2025) 수집기.

실행:
  python fetch_mlb_milb.py             # 2012~2025 MLB/AAA/AA + 2015~2025 Savant 수집
  python fetch_mlb_milb.py --force
"""
import argparse
import io
import os
import time

import pandas as pd
import requests

DATA_DIR = "data"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
SPORTS = {1: "MLB", 11: "AAA", 12: "AA"}


def _parse_ip(val):
    if val is None or val == "":
        return None
    s = str(val).strip()
    if "." in s:
        whole, frac = s.split(".", 1)
        try:
            return float(whole) + int(frac) / 3.0
        except Exception:
            return None
    try:
        return float(s)
    except Exception:
        return None


def _f(v):
    try:
        return float(v)
    except Exception:
        return None


def _i(v):
    try:
        return int(v)
    except Exception:
        return None


def fetch_statsapi_group(group, start_year, end_year):
    """MLB Stats API에서 시즌·레벨별 전체 선수 시즌 성적(팀·리그 단위 분할 포함) 수집"""
    sess = requests.Session()
    sess.headers.update(HEADERS)
    rows = []
    for yr in range(start_year, end_year + 1):
        for sid, level in SPORTS.items():
            offset = 0
            limit = 500
            lvl_cnt = 0
            while True:
                url = (
                    f"https://statsapi.mlb.com/api/v1/stats"
                    f"?stats=season&group={group}&season={yr}&sportId={sid}"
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
                        time.sleep(0.8 * (attempt + 1))
                stats_blocks = payload.get("stats") or []
                if not stats_blocks:
                    break
                splits = stats_blocks[0].get("splits") or []
                if not splits:
                    break
                for sp in splits:
                    pl = sp.get("player") or {}
                    lg = sp.get("league") or {}
                    tm = sp.get("team") or {}
                    st = sp.get("stat") or {}
                    rec = {
                        "season": yr,
                        "sport_id": sid,
                        "level": level,
                        "league_id": lg.get("id"),
                        "league_name": lg.get("name"),
                        "team_name": tm.get("name"),
                        "mlbam_id": pl.get("id"),
                        "player_name": pl.get("fullName"),
                        "age": _i(st.get("age")),
                    }
                    if group == "hitting":
                        rec.update({
                            "g": _i(st.get("gamesPlayed")),
                            "pa": _i(st.get("plateAppearances")),
                            "ab": _i(st.get("atBats")),
                            "r": _i(st.get("runs")),
                            "h": _i(st.get("hits")),
                            "doubles": _i(st.get("doubles")),
                            "triples": _i(st.get("triples")),
                            "hr": _i(st.get("homeRuns")),
                            "rbi": _i(st.get("rbi")),
                            "sb": _i(st.get("stolenBases")),
                            "bb": _i(st.get("baseOnBalls")),
                            "ibb": _i(st.get("intentionalWalks")),
                            "hbp": _i(st.get("hitByPitch")),
                            "so": _i(st.get("strikeOuts")),
                            "sf": _i(st.get("sacFlies")),
                            "go": _i(st.get("groundOuts")),
                            "ao": _i(st.get("airOuts")),
                            "avg": _f(st.get("avg")),
                            "obp": _f(st.get("obp")),
                            "slg": _f(st.get("slg")),
                            "ops": _f(st.get("ops")),
                        })
                    else:
                        rec.update({
                            "g": _i(st.get("gamesPlayed")),
                            "gs": _i(st.get("gamesStarted")),
                            "w": _i(st.get("wins")),
                            "l": _i(st.get("losses")),
                            "sv": _i(st.get("saves")),
                            "ip": _parse_ip(st.get("inningsPitched")),
                            "tbf": _i(st.get("battersFaced")),
                            "h": _i(st.get("hits")),
                            "hr": _i(st.get("homeRuns")),
                            "bb": _i(st.get("baseOnBalls")),
                            "ibb": _i(st.get("intentionalWalks")),
                            "hbp": _i(st.get("hitByPitch")),
                            "so": _i(st.get("strikeOuts")),
                            "er": _i(st.get("earnedRuns")),
                            "go": _i(st.get("groundOuts")),
                            "ao": _i(st.get("airOuts")),
                            "era": _f(st.get("era")),
                            "whip": _f(st.get("whip")),
                        })
                    rows.append(rec)
                    lvl_cnt += 1
                total = stats_blocks[0].get("totalSplits", 0)
                offset += limit
                if offset >= total:
                    break
                time.sleep(0.05)
        print(f"  [StatsAPI {group}] {yr} 완료 (누적 {len(rows):,}행)")
    return pd.DataFrame(rows)


def fetch_savant(kind, start_year, end_year):
    """Baseball Savant MLB Statcast 커스텀 리더보드 CSV (2015~2025)"""
    sess = requests.Session()
    sess.headers.update(HEADERS)
    if kind == "batter":
        sels = "pa,k_percent,bb_percent,xwoba,exit_velocity_avg,barrel_batted_rate,hard_hit_percent,oz_swing_percent,whiff_percent"
    else:
        sels = "pa,k_percent,bb_percent,xwoba,exit_velocity_avg,barrel_batted_rate,whiff_percent,fastball_avg_speed,fastball_avg_spin"
    dfs = []
    for yr in range(max(2015, start_year), end_year + 1):
        url = (
            f"https://baseballsavant.mlb.com/leaderboard/custom"
            f"?year={yr}&type={kind}&filter=&min=25&selections={sels}"
            f"&chart=false&x=pa&y=pa&r=no&chartType=beeswarm&csv=true"
        )
        r = sess.get(url, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df["season"] = yr
        dfs.append(df)
        print(f"  [Savant {kind}] {yr}: {len(df)}명")
        time.sleep(0.15)
    out = pd.concat(dfs, ignore_index=True)
    out = out.rename(columns={"player_id": "mlbam_id", "last_name, first_name": "savant_name"})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=2012)
    ap.add_argument("--end", type=int, default=2026)
    ap.add_argument("--append-year", type=int, default=None, help="기존 CSV를 유지하고 지정 연도 1시즌만 추가/갱신")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    os.makedirs(DATA_DIR, exist_ok=True)

    def _save_or_append(path, new_df, yr_only):
        if yr_only is not None and os.path.exists(path):
            prev = pd.read_csv(path, low_memory=False)
            prev = prev[prev["season"] != yr_only]
            out = pd.concat([prev, new_df], ignore_index=True)
        else:
            out = new_df
        out.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"저장: {path} (총 {len(out):,}행)")

    s_yr = a.append_year if a.append_year is not None else a.start
    e_yr = a.append_year if a.append_year is not None else a.end

    for grp, fname in (("hitting", "mlb_milb_batting.csv"), ("pitching", "mlb_milb_pitching.csv")):
        path = os.path.join(DATA_DIR, fname)
        if a.append_year is not None or a.force or not os.path.exists(path):
            _save_or_append(path, fetch_statsapi_group(grp, s_yr, e_yr), a.append_year)

    for kind, fname in (("batter", "savant_batting.csv"), ("pitcher", "savant_pitching.csv")):
        path = os.path.join(DATA_DIR, fname)
        if a.append_year is not None or a.force or not os.path.exists(path):
            _save_or_append(path, fetch_savant(kind, max(2015, s_yr), e_yr), a.append_year)
