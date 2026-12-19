"""
2026 KBO 외국인 선수 영입 후보 스카우팅 보드 및 Tableau/BI 연계 마트 CSV 생성기.

- 투수: 검증을 통과한 2단계 스킬 분해 KBO FIP- [90% 구간] + 예상 K%·BB%·K-BB% +
        실시간 MLB 40인 로스터/계약 현실성 + 2025 AAA 구종·구속 + 데이터 기반 강점·단점·보완 포인트 + 과거 유사 KBO 외국인 Top 3
- 타자: 검증된 KBO K%(r=0.604)·BB%(r=0.312) [90% 구간] + PCL 보정 OPS+ +
        실시간 MLB 40인 로스터/계약 현실성 + 데이터 기반 강점·단점·보완 포인트 + 과거 유사 KBO 외국인 Top 3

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

HAND_KO = {"L": "좌완", "R": "우완"}
BAT_SIDE_KO = {"L": "좌타", "R": "우타", "S": "스위치"}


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


def _pit_scouting_notes(r):
    """투수 데이터 기반 강점 / 단점(리스크) / 코칭·적응 보완 포인트 생성"""
    pros, cons, tips = [], [], []
    k = float(r["pred_kbo_k_pct"])
    bb = float(r["pred_kbo_bb_pct"])
    fip = float(r["pred_kbo_fip_minus"])
    hi90 = float(r["fip_minus_hi90"])
    age = int(round(float(r["debut_age"]))) if pd.notna(r["debut_age"]) else 0
    gb = float(r["pre_gb_rate"]) if pd.notna(r["pre_gb_rate"]) else np.nan
    hr9 = float(r["pre_hr9"]) if pd.notna(r["pre_hr9"]) else np.nan
    gs = float(r["pre_gs_share"]) if pd.notna(r["pre_gs_share"]) else np.nan
    pcl = float(r["pcl_share"]) if pd.notna(r["pcl_share"]) else 0.0
    mlb = float(r["mlb_share"]) if pd.notna(r["mlb_share"]) else 0.0
    fb_kmh = float(r["fb_velo_kmh"]) if pd.notna(r.get("fb_velo_kmh")) else np.nan
    fb_type = str(r.get("primary_fb_type") or "직구")
    eff_cnt = int(r["effective_pitch_count"]) if pd.notna(r.get("effective_pitch_count")) else 0
    p_types = str(r.get("pitch_types") or "")
    hand = str(r.get("pitch_hand") or "")
    tier = str(r.get("roster_tier") or "")
    org = str(r.get("current_org") or "")

    # 강점
    if k >= 24.0:
        pros.append(f"높은 탈삼진 능력(예상 KBO K% {k:.1f}%)")
    if bb <= 7.8:
        pros.append(f"안정적 제구(예상 KBO BB% {bb:.1f}%)")
    if pd.notna(fb_kmh) and fb_kmh >= 151.0:
        pros.append(f"강속구 보유({fb_type} 평균 {fb_kmh:.1f}km/h)")
    if eff_cnt >= 4:
        pros.append(f"풍부한 구종(8%↑ 실전 구종 {eff_cnt}개)")
    if hand == "L":
        pros.append("좌완 선발 희소성")
    if pd.notna(gb) and gb >= 0.48:
        pros.append(f"땅볼 유도력 우수(GB {gb * 100:.0f}%)")
    if pcl >= 0.40 and float(r["pre_fip_minus"]) < 105:
        pros.append(f"PCL 극단적 타고투저 극복(PCL {pcl * 100:.0f}%)")
    if tier == "FA·방출·비MLB":
        pros.append("이적료 부담 적은 즉시 협상 가능 자원")
    if not pros:
        pros.append(f"전반적 지표 균형(예상 KBO FIP- {fip:.1f})")

    # 단점 · 리스크
    if tier == "MLB 40인 로스터":
        cons.append(f"계약 장벽: MLB 40인 로스터 소속({org})")
    elif tier == "마이너 유망주(25세↓)":
        cons.append(f"계약 장벽: 저연차 유망주({age}세, 구단 이적 허용 불투명)")
    if bb >= 9.5:
        cons.append(f"제구 불안(예상 KBO BB% {bb:.1f}%)")
        tips.append("초구 스트라이크 선점 및 KBO ABS 상·하단 존 적응으로 볼넷 억제(BB% 1%p↓ 시 FIP- 약 3.1 개선)")
    if k < 19.5:
        cons.append(f"탈삼진 약함(예상 KBO K% {k:.1f}%)")
        tips.append("2스트라이크 이후 존 하단 브레이킹볼·오프스피드 결정구 헛스윙 유도 패턴 보강")
    if pd.notna(fb_kmh) and fb_kmh < 146.5:
        cons.append(f"직구 구속 열세({fb_type} 평균 {fb_kmh:.1f}km/h)")
        tips.append("직구 단독 승부 비중을 줄이고 변화구 터널링·좌우 코너 로케이션 활용 강화")
    if 0 < eff_cnt <= 2:
        cons.append(f"구종 단조로움(8%↑ 실전 구종 {eff_cnt}개)")
        tips.append("선발 3순환(TTO) 대응을 위해 제3 구종(체인지업·스플리터 등 반대 궤적 변화구) 비중 확대 필요")
    if pd.notna(gs) and gs < 0.65:
        cons.append(f"선발 내구성 주의(미국 선발 등판 비중 {gs * 100:.0f}%)")
        tips.append("스프링캠프 단계적 투구 수 빌드업과 5이닝 이후 구속 유지력 점검")
    if pd.notna(hr9) and hr9 >= 1.35:
        cons.append(f"피홈런 위험(미국 HR/9 {hr9:.2f})")
        tips.append("높은 실투 억제 및 낮은 스트라이크존 공략 강화(대구·문학 등 타자친화 구장 원정 대비)")
    elif pd.notna(gb) and gb < 0.38:
        cons.append(f"뜬공 편향(GB {gb * 100:.0f}%, 타자친화 구장 주의)")
        tips.append("존 상단 실투 관리 및 땅볼 유도용 싱커·투심 또는 낮은 변화구 배합 보강")
    if age >= 32:
        cons.append(f"나이·체력 부담({age}세)")
        tips.append("시즌 중반 구속 저하 방지를 위한 등판 간격·투구 수 관리")
    if mlb == 0:
        cons.append("최근 3년 MLB 등판 없음(마이너 표본 한정)")

    # 좌·우타자 대응 오프스피드(체인지업·스플리터·포크볼) 부재 점검
    has_offspeed = any(tok in p_types for tok in ("체인지업", "스플리터", "포크볼"))
    if p_types and not has_offspeed and len(tips) < 3:
        tips.append("KBO 좌·우타자 밸런스를 고려해 체인지업·스플리터 등 오프스피드 완성도 보강 권장")

    if not cons:
        cons.append(f"뚜렷한 수치 결함 적음(단, 90% 상한 FIP- {hi90:.0f} 변동성 유의)")
    if not tips:
        tips.append("KBO ABS 스트라이크존 상·하단 적응과 주 1~2회 선발 로테이션 체력 유지에 집중")

    return " · ".join(pros[:3]), " · ".join(cons[:4]), " · ".join(tips[:3])


def _bat_scouting_notes(r):
    """타자 데이터 기반 강점 / 단점(리스크) / 코칭·적응 보완 포인트 생성"""
    pros, cons, tips = [], [], []
    k = float(r["pred_kbo_k_pct"])
    bb = float(r["pred_kbo_bb_pct"])
    iso = float(r["pred_kbo_iso"])
    ops_p = float(r["pre_ops_plus"])
    ops_raw = float(r["pre_ops_raw"])
    age = int(round(float(r["debut_age"]))) if pd.notna(r["debut_age"]) else 0
    gb = float(r["pre_gb_rate"]) if pd.notna(r["pre_gb_rate"]) else np.nan
    pcl = float(r["pcl_share"]) if pd.notna(r["pcl_share"]) else 0.0
    mlb = float(r["mlb_share"]) if pd.notna(r["mlb_share"]) else 0.0
    bside = str(r.get("bat_side") or "")
    tier = str(r.get("roster_tier") or "")
    org = str(r.get("current_org") or "")

    # 강점
    if k <= 18.0:
        pros.append(f"우수한 컨택·낮은 삼진율(예상 KBO K% {k:.1f}%, 전환 상관 0.604)")
    if bb >= 10.5:
        pros.append(f"뛰어난 선구안(예상 KBO BB% {bb:.1f}%)")
    if iso >= 0.200:
        pros.append(f"장타력 보유(예상 KBO ISO {iso:.3f})")
    if ops_p >= 125:
        pros.append(f"리그 보정 최상위 타격(미국 보정 OPS+ {ops_p:.0f})")
    if bside == "S":
        pros.append("스위치 히터(좌·우완 플래툰 대응)")
    elif bside == "L":
        pros.append("좌타 라인업 활용도")
    if mlb >= 0.15:
        pros.append(f"MLB 상위 레벨 검증 경험(MLB {mlb * 100:.0f}%)")
    if tier == "FA·방출·비MLB":
        pros.append("이적료 부담 적은 즉시 협상 가능 자원")
    if not pros:
        pros.append(f"리그 보정 OPS+ {ops_p:.0f} · 선구안/컨택 균형형")

    # 단점 · 리스크
    if tier == "MLB 40인 로스터":
        cons.append(f"계약 장벽: MLB 40인 로스터 소속({org})")
    elif tier == "마이너 유망주(25세↓)":
        cons.append(f"계약 장벽: 저연차 유망주({age}세, 구단 이적 허용 불투명)")
    if k >= 24.0:
        cons.append(f"삼진 위험 높음(예상 KBO K% {k:.1f}%, KBO 전환 상관 높아 지속 우려)")
        tips.append("KBO 투수의 떨어지는 포크볼·슬라이더 유인구 체이스 억제 및 2스트라이크 컨택 어프로치 보완")
    if bb < 8.0:
        cons.append(f"볼넷·선구안 약함(예상 KBO BB% {bb:.1f}%)")
        tips.append("초구 성급한 스윙 절제와 KBO ABS 존 경계선 선구안 적응으로 출루율 바닥 보강")
    if iso < 0.165:
        cons.append(f"외인 타자 기준 장타력 아쉬움(예상 ISO {iso:.3f})")
        tips.append("당겨치기·정타 발사각 보강(장타보다 1~2번 출루·수비 가치가 필요한 구단에 적합)")
    if pcl >= 0.45:
        cons.append(f"PCL 고지대 환경 비중 높음(PCL {pcl * 100:.0f}%, 원시 OPS {ops_raw:.3f} 거품 주의)")
        tips.append("고지대 비거리 거품을 감안해 스프링캠프 실전 타구속도·정타율(배럴) 직접 검증 필요")
    if pd.notna(gb) and gb >= 0.50:
        cons.append(f"땅볼 편향(GB {gb * 100:.0f}%, 장타 전환 제약)")
        tips.append("어택 앵글(발사각) 상향 조정으로 땅볼 병살 위험 축소 및 외야 장타 전환 유도")
    if age >= 32:
        cons.append(f"나이 부담({age}세)")
    if mlb == 0:
        cons.append("최근 3년 MLB 출전 없음(마이너 표본 한정)")
        if len(tips) < 3:
            tips.append("KBO 특유의 느린 변화구·사이드암 투수 대응 적응 기간 확보")

    if not cons:
        cons.append("수치상 뚜렷한 결함은 적으나 타자 종합 OPS+ 첫해 변동성(90% 구간 폭 ±47) 유의")
    if not tips:
        tips.append("KBO 투수의 변화구 타이밍과 ABS 상·하단 존 적응, 홈구장 특성에 맞춘 타구 방향 최적화")

    return " · ".join(pros[:3]), " · ".join(cons[:4]), " · ".join(tips[:3])


def _merge_profiles(df, prof_df, is_pitcher):
    if prof_df is None or len(prof_df) == 0:
        df["pitch_hand"] = ""
        df["bat_side"] = ""
        df["hand_ko"] = "-"
        df["is_40man"] = 0
        df["roster_tier"] = "미확인"
        df["kbo_feasibility"] = "미확인"
        df["current_org"] = "-"
        df["last_tx_date"] = ""
        df["last_tx_desc"] = ""
        df["primary_fb_type"] = None
        df["fb_velo_mph"] = np.nan
        df["fb_velo_kmh"] = np.nan
        df["effective_pitch_count"] = 0
        df["arsenal_summary"] = ""
        df["pitch_types"] = ""
        return df

    keep_cols = [
        "mlbam_id", "pitch_hand", "bat_side", "is_40man", "roster_tier",
        "kbo_feasibility", "current_org", "last_tx_date", "last_tx_desc",
        "primary_fb_type", "fb_velo_mph", "fb_velo_kmh",
        "effective_pitch_count", "arsenal_summary", "pitch_types",
    ]
    m = df.merge(prof_df[keep_cols], on="mlbam_id", how="left")
    m["is_40man"] = m["is_40man"].fillna(0).astype(int)
    m["roster_tier"] = m["roster_tier"].fillna("미확인")
    m["kbo_feasibility"] = m["kbo_feasibility"].fillna("미확인")
    m["current_org"] = m["current_org"].fillna("-")
    m["last_tx_date"] = m["last_tx_date"].fillna("")
    m["last_tx_desc"] = m["last_tx_desc"].fillna("")
    m["effective_pitch_count"] = m["effective_pitch_count"].fillna(0).astype(int)
    m["arsenal_summary"] = m["arsenal_summary"].fillna("")
    m["pitch_types"] = m["pitch_types"].fillna("")
    if is_pitcher:
        m["hand_ko"] = m["pitch_hand"].map(HAND_KO).fillna("-")
    else:
        m["hand_ko"] = m["bat_side"].map(BAT_SIDE_KO).fillna("-")
    return m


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

    existing_tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    prof_df = pd.read_sql("SELECT * FROM candidate_profiles", con) if "candidate_profiles" in existing_tables else None
    ars_df = pd.read_sql("SELECT * FROM candidate_pitch_arsenal", con) if "candidate_pitch_arsenal" in existing_tables else None
    con.close()

    # 1) 2026 투수 영입 보드 (2단계 스킬 분해 FIP- + 90% 구간 + 예상 K%/BB%/K-BB% + 로스터·구종·단점·보완)
    fip_p, fip_sd = T.predict_2stage_pit(bundle["pit"]["fip_minus_2s"], cand_p)
    fip_m2, _ = T.predict_from_fit(bundle["pit"]["fip_minus_m2"], cand_p)
    pk, pk_sd = T.predict_from_fit(bundle["pit"]["k_pct"], cand_p)
    pb, pb_sd = T.predict_from_fit(bundle["pit"]["bb_pct"], cand_p)
    pkbb, _ = T.predict_from_fit(bundle["pit"]["k_bb_pct"], cand_p)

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
    cand_p = _merge_profiles(cand_p, prof_df, is_pitcher=True)
    p_notes = [_pit_scouting_notes(row) for _, row in cand_p.iterrows()]
    cand_p["scouting_pros"] = [x[0] for x in p_notes]
    cand_p["scouting_cons"] = [x[1] for x in p_notes]
    cand_p["improvement_plan"] = [x[2] for x in p_notes]

    cand_p = cand_p.sort_values("pred_kbo_fip_minus", ascending=True).reset_index(drop=True)
    cand_p.insert(0, "rank", np.arange(1, len(cand_p) + 1))

    # 2) 2026 타자 영입 보드 (검증된 K%·BB% 전환 + PCL 보정 OPS+ + 로스터·단점·보완)
    bk, bk_sd = T.predict_from_fit(bundle["bat"]["k_pct"], cand_b)
    bbb, bbb_sd = T.predict_from_fit(bundle["bat"]["bb_pct"], cand_b)
    biso, _ = T.predict_from_fit(bundle["bat"]["iso"], cand_b)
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
    cand_b = _merge_profiles(cand_b, prof_df, is_pitcher=False)
    b_notes = [_bat_scouting_notes(row) for _, row in cand_b.iterrows()]
    cand_b["scouting_pros"] = [x[0] for x in b_notes]
    cand_b["scouting_cons"] = [x[1] for x in b_notes]
    cand_b["improvement_plan"] = [x[2] for x in b_notes]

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
    if ars_df is not None and len(ars_df) > 0:
        ars_exp = ars_df.merge(cand_p[["mlbam_id", "name_en", "roster_tier"]], on="mlbam_id", how="inner")
        ars_exp.to_csv(os.path.join(EXPORTS_DIR, "pitcher_arsenal_2026.csv"), index=False, encoding="utf-8-sig")

    print(f"스카우팅 보드 및 Tableau 마트 저장 완료 ({EXPORTS_DIR}/):")
    print(f"  - 2026 투수 후보 {len(cand_p)}명 (비40인 {int((cand_p['is_40man'] == 0).sum())}명) / 타자 후보 {len(cand_b)}명 (비40인 {int((cand_b['is_40man'] == 0).sum())}명)")
    real_p = cand_p[cand_p["roster_tier"].isin(["FA·방출·비MLB", "마이너 계약(4A)"])]
    print("\n=== 2026 현실적 KBO 투수 영입 후보 Top 10 (FA·마이너 4A, 40인 로스터 제외) ===")
    print(real_p[["rank", "name_en", "hand_ko", "debut_age", "roster_tier", "pred_kbo_fip_minus",
                  "fb_velo_kmh", "arsenal_summary"]].head(10).to_string(index=False))
    real_b = cand_b[cand_b["roster_tier"].isin(["FA·방출·비MLB", "마이너 계약(4A)"])]
    print("\n=== 2026 현실적 KBO 타자 영입 후보 Top 10 (FA·마이너 4A, 40인 로스터 제외) ===")
    print(real_b[["rank_us_ops_plus", "name_en", "hand_ko", "debut_age", "roster_tier", "pre_ops_plus",
                  "pred_kbo_k_pct", "pred_kbo_bb_pct"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
