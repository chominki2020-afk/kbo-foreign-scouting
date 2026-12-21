"""
2026 KBO 외국인 영입 후보(투수·타자)의 실시간 MLB 40인 로스터·계약/FA 상태 및
2025 AAA(보완 MLB) 투수 구종(구사율·평균 구속)·투타 손 정보를 공식 MLB Stats API에서 수집한다.

산출물:
  - data/candidate_profiles.csv       (후보 전원: 로스터 티어, KBO 영입 현실성, 현 소속, 최근 이동, 투/타 손, 구종 요약)
  - data/candidate_pitch_arsenal.csv  (투수 후보: 구종별 투구 수, 구사율, 평균 구속 mph & km/h)
  - data/kbo_scouting.db 내 candidate_profiles, candidate_pitch_arsenal 테이블 갱신

실행:
  python fetch_roster_arsenal.py
"""
import argparse
import os
import sqlite3
import time

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "kbo_scouting.db")

PITCH_KO = {
    "FF": "포심",
    "FA": "포심",
    "SI": "싱커",
    "FT": "투심",
    "FC": "커터",
    "SL": "슬라이더",
    "ST": "스위퍼",
    "SV": "슬러브",
    "CU": "커브",
    "KC": "너클커브",
    "CS": "슬로우커브",
    "CH": "체인지업",
    "FS": "스플리터",
    "FO": "포크볼",
    "SC": "스크류볼",
    "KN": "너클볼",
    "EP": "이퍼스",
}
FASTBALL_CODES = {"FF", "FA", "SI", "FT", "FC"}


def _get_json(sess, url, params=None, retries=3):
    for attempt in range(retries):
        try:
            r = sess.get(url, params=params, timeout=25)
            r.raise_for_status()
            return r.json()
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))


def fetch_affiliated_teams(sess):
    """MLB(1) 및 산하 마이너(AAA=11, AA=12, A+=13, A=14, Rookie=16) 팀 디렉터리"""
    d = _get_json(sess, "https://statsapi.mlb.com/api/v1/teams", {"sportIds": "1,11,12,13,14,16"})
    teams = {}
    mlb_team_ids = []
    for t in d.get("teams", []):
        tid = int(t["id"])
        sid = int(t.get("sport", {}).get("id", 0))
        teams[tid] = {
            "team_name": t.get("name", ""),
            "sport_id": sid,
            "sport_name": t.get("sport", {}).get("name", ""),
            "parent_org": t.get("parentOrgName") or t.get("name", ""),
        }
        if sid == 1:
            mlb_team_ids.append(tid)
    return teams, mlb_team_ids


def fetch_40man_map(sess, mlb_team_ids, teams):
    """MLB 30개 구단 실시간 40인 로스터 조회"""
    forty = {}
    for tid in mlb_team_ids:
        d = _get_json(sess, f"https://statsapi.mlb.com/api/v1/teams/{tid}/roster", {"rosterType": "40Man"})
        org_name = teams[tid]["team_name"]
        for row in d.get("roster", []):
            pid = int(row["person"]["id"])
            status = row.get("status", {}).get("description", "40-Man")
            forty[pid] = (org_name, status)
    return forty


def classify_roster(pid, age, person, forty_map, affiliated_teams):
    """공식 40인 로스터 + 개인 rosterEntries + 최근 트랜잭션으로 KBO 영입 현실성 분류"""
    txs = person.get("transactions") or []
    last_tx = txs[-1] if txs else {}
    last_tx_date = last_tx.get("date") or ""
    last_tx_desc = (last_tx.get("description") or "").strip()

    # 1) MLB 40인 로스터
    if pid in forty_map:
        org, st = forty_map[pid]
        return 1, "MLB 40인 로스터", "영입 매우 어려움", f"{org} ({st})", last_tx_date, last_tx_desc

    entries = person.get("rosterEntries") or []
    active_40 = [e for e in entries if e.get("isActive") and e.get("isActiveFortyMan")]
    if active_40:
        tname = active_40[0].get("team", {}).get("name", "MLB")
        st = active_40[0].get("status", {}).get("description", "40-Man")
        return 1, "MLB 40인 로스터", "영입 매우 어려움", f"{tname} ({st})", last_tx_date, last_tx_desc

    # 2) MLB 산하 마이너 비40인 소속
    active_aff = []
    active_other = []
    for e in entries:
        if not e.get("isActive"):
            continue
        t = e.get("team") or {}
        tid = t.get("id")
        if tid in affiliated_teams:
            active_aff.append((affiliated_teams[tid], e.get("status", {}).get("description", "Active")))
        else:
            active_other.append(t.get("name", ""))

    if active_aff:
        info, _ = active_aff[0]
        org_label = f"{info['parent_org']} · {info['team_name']} ({info['sport_name']})"
        if age is not None and age <= 25:
            return 0, "마이너 유망주(25세↓)", "협의 어려움", org_label, last_tx_date, last_tx_desc
        return 0, "마이너 계약(4A)", "협의·바이아웃 가능", org_label, last_tx_date, last_tx_desc

    # 3) FA · 방출 · 윈터/독립/해외 리그 (비MLB 소속)
    if active_other:
        org_label = f"비MLB/윈터리그 ({active_other[0]})"
    elif "free agency" in last_tx_desc.lower():
        org_label = "FA (자유계약)"
    elif "released" in last_tx_desc.lower():
        org_label = "방출 (FA)"
    else:
        org_label = "비소속/FA"
    return 0, "FA·방출·비MLB", "즉시 협상 가능", org_label, last_tx_date, last_tx_desc


def extract_arsenal_rows(pid, person, sess, stat_year=2025):
    """stat_year AAA pitchArsenal 추출 (AAA 누락 시 MLB pitchArsenal 보완)"""
    def _parse(stats_list, level_tag):
        rows = []
        for st in stats_list or []:
            for sp in st.get("splits") or []:
                s = sp.get("stat") or {}
                t = s.get("type") or {}
                code = t.get("code")
                pct = s.get("percentage")
                spd = s.get("averageSpeed")
                cnt = s.get("count")
                tot = s.get("totalPitches")
                if not code or pct is None:
                    continue
                rows.append({
                    "mlbam_id": pid,
                    "arsenal_level": level_tag,
                    "pitch_code": code,
                    "pitch_name_en": t.get("description", code),
                    "pitch_name_ko": PITCH_KO.get(code, t.get("description", code)),
                    "usage_pct": round(float(pct) * 100.0, 1),
                    "avg_speed_mph": round(float(spd), 1) if spd is not None else None,
                    "avg_speed_kmh": round(float(spd) * 1.60934, 1) if spd is not None else None,
                    "pitch_count": int(cnt) if cnt is not None else 0,
                    "total_pitches": int(tot) if tot is not None else 0,
                })
        rows.sort(key=lambda r: r["usage_pct"], reverse=True)
        return rows

    rows = _parse(person.get("stats"), "AAA")
    if not rows:
        d = _get_json(
            sess,
            f"https://statsapi.mlb.com/api/v1/people/{pid}/stats",
            {"stats": "pitchArsenal", "group": "pitching", "season": stat_year, "sportId": 1},
        )
        rows = _parse(d.get("stats"), "MLB")
    return rows


def summarize_arsenal(rows):
    if not rows:
        return None, None, None, 0, "", ""
    # 주력 패스트볼(구사율 최다인 FF/SI/FC) 구속
    fbs = [r for r in rows if r["pitch_code"] in FASTBALL_CODES and r["avg_speed_mph"] is not None]
    fb_row = max(fbs, key=lambda r: r["usage_pct"]) if fbs else None
    if fb_row is None:
        spd_rows = [r for r in rows if r["avg_speed_mph"] is not None]
        fb_row = max(spd_rows, key=lambda r: r["avg_speed_mph"]) if spd_rows else None

    fb_code = fb_row["pitch_name_ko"] if fb_row else None
    fb_mph = fb_row["avg_speed_mph"] if fb_row else None
    fb_kmh = fb_row["avg_speed_kmh"] if fb_row else None
    # 실전 구종 수 (구사율 8% 이상)
    eff_cnt = sum(1 for r in rows if r["usage_pct"] >= 8.0)
    top4 = [r for r in rows if r["usage_pct"] >= 3.0][:4]
    summary = " · ".join(
        f"{r['pitch_name_ko']} {r['usage_pct']:.0f}%({r['avg_speed_kmh']:.0f}km)"
        if r["avg_speed_kmh"] is not None else f"{r['pitch_name_ko']} {r['usage_pct']:.0f}%"
        for r in top4
    )
    pitch_tags = ", ".join(r["pitch_name_ko"] for r in rows if r["usage_pct"] >= 5.0)
    return fb_code, fb_mph, fb_kmh, eff_cnt, summary, pitch_tags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=2027, help="대상 KBO 영입 시즌 (2026 또는 2027)")
    args = ap.parse_args()
    target_yr = args.target
    stat_year = target_yr - 1
    sfx = "" if target_yr == 2026 else f"_{target_yr}"

    con = sqlite3.connect(DB_PATH)
    cp = pd.read_sql(f"SELECT mlbam_id, name_en, debut_age FROM v_candidates_{target_yr}_pit", con)
    cb = pd.read_sql(f"SELECT mlbam_id, name_en, debut_age FROM v_candidates_{target_yr}_bat", con)
    con.close()

    pit_ids = set(cp["mlbam_id"].astype(int).tolist())
    all_cands = pd.concat([cp, cb], ignore_index=True).drop_duplicates(subset=["mlbam_id"])
    age_map = dict(zip(all_cands["mlbam_id"].astype(int), all_cands["debut_age"]))
    name_map = dict(zip(all_cands["mlbam_id"].astype(int), all_cands["name_en"]))

    sess = requests.Session()
    sess.headers.update({"User-Agent": "kbo-foreign-scouting/1.0"})

    print(f"1) MLB·산하 마이너 팀 디렉터리 및 30개 구단 40인 로스터 조회 (대상={target_yr}, 구종={stat_year})...")
    affiliated_teams, mlb_team_ids = fetch_affiliated_teams(sess)
    forty_map = fetch_40man_map(sess, mlb_team_ids, affiliated_teams)
    print(f"   소속 팀 {len(affiliated_teams)}개 / 현역 40인 로스터 {len(forty_map)}명 확인")

    profile_rows = []
    arsenal_rows = []

    def process_batch(ids_chunk, include_arsenal):
        hyd = "currentTeam,rosterEntries,transactions"
        if include_arsenal:
            hyd += f",stats(group=[pitching],type=[pitchArsenal],season={stat_year},sportId=11)"
        d = _get_json(
            sess,
            "https://statsapi.mlb.com/api/v1/people",
            {"personIds": ",".join(map(str, ids_chunk)), "hydrate": hyd},
        )
        for p in d.get("people", []):
            pid = int(p["id"])
            age = age_map.get(pid)
            is40, tier, feas, org, tx_dt, tx_desc = classify_roster(pid, age, p, forty_map, affiliated_teams)
            p_hand = (p.get("pitchHand") or {}).get("code", "")
            b_side = (p.get("batSide") or {}).get("code", "")

            fb_code = fb_mph = fb_kmh = None
            eff_cnt = 0
            ars_sum = pitch_tags = ""
            if include_arsenal:
                a_rows = extract_arsenal_rows(pid, p, sess, stat_year=stat_year)
                arsenal_rows.extend(a_rows)
                fb_code, fb_mph, fb_kmh, eff_cnt, ars_sum, pitch_tags = summarize_arsenal(a_rows)

            profile_rows.append({
                "mlbam_id": pid,
                "name_en": name_map.get(pid, p.get("fullName", "")),
                "pitch_hand": p_hand,
                "bat_side": b_side,
                "is_40man": is40,
                "roster_tier": tier,
                "kbo_feasibility": feas,
                "current_org": org,
                "last_tx_date": tx_dt,
                "last_tx_desc": tx_desc,
                "primary_fb_type": fb_code,
                "fb_velo_mph": fb_mph,
                "fb_velo_kmh": fb_kmh,
                "effective_pitch_count": eff_cnt,
                "arsenal_summary": ars_sum,
                "pitch_types": pitch_tags,
            })

    pit_list = sorted(pit_ids)
    bat_only_list = sorted(set(all_cands["mlbam_id"].astype(int)) - pit_ids)
    print(f"2) 투수 후보 {len(pit_list)}명 로스터·구종 배치 조회...")
    for i in range(0, len(pit_list), 30):
        process_batch(pit_list[i:i + 30], include_arsenal=True)
        time.sleep(0.2)

    print(f"3) 타자 후보 {len(bat_only_list)}명 로스터 배치 조회...")
    for i in range(0, len(bat_only_list), 50):
        process_batch(bat_only_list[i:i + 50], include_arsenal=False)
        time.sleep(0.2)

    df_prof = pd.DataFrame(profile_rows).sort_values("mlbam_id").reset_index(drop=True)
    df_ars = pd.DataFrame(arsenal_rows).sort_values(["mlbam_id", "usage_pct"], ascending=[True, False]).reset_index(drop=True)

    prof_tbl = f"candidate_profiles{sfx}"
    ars_tbl = f"candidate_pitch_arsenal{sfx}"
    df_prof.to_csv(os.path.join(DATA_DIR, f"{prof_tbl}.csv"), index=False, encoding="utf-8-sig")
    df_ars.to_csv(os.path.join(DATA_DIR, f"{ars_tbl}.csv"), index=False, encoding="utf-8-sig")

    con = sqlite3.connect(DB_PATH)
    df_prof.to_sql(prof_tbl, con, if_exists="replace", index=False)
    df_ars.to_sql(ars_tbl, con, if_exists="replace", index=False)
    con.execute(f"CREATE INDEX IF NOT EXISTS idx_{prof_tbl}_id ON {prof_tbl}(mlbam_id)")
    con.execute(f"CREATE INDEX IF NOT EXISTS idx_{ars_tbl}_id ON {ars_tbl}(mlbam_id)")
    con.commit()
    con.close()

    pit_cov = df_prof[df_prof["mlbam_id"].isin(pit_ids)]["arsenal_summary"].ne("").sum()
    print(f"\n저장 완료: {prof_tbl}({len(df_prof)}명), {ars_tbl}({len(df_ars)}행)")
    print(f"투수 구종 확보: {pit_cov}/{len(pit_ids)}명 ({pit_cov / len(pit_ids) * 100:.1f}%)")
    print("\n[투수 후보 로스터·영입 현실성 분포]")
    print(df_prof[df_prof["mlbam_id"].isin(pit_ids)]["roster_tier"].value_counts().to_string())
    print("\n[타자 후보 로스터·영입 현실성 분포]")
    print(df_prof[~df_prof["mlbam_id"].isin(pit_ids)]["roster_tier"].value_counts().to_string())


if __name__ == "__main__":
    main()
