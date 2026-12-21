"""
KBO 외국인 선수 영입 후보 스카우팅 보드 및 Tableau/BI 연계 마트 CSV 생성기 (기본 --target 2027).

- 투수: 검증을 통과한 2단계 스킬 분해 KBO FIP- [90% 구간] + 예상 K%·BB%·K-BB% +
        실시간 MLB 40인 로스터/계약 현실성 + 직전 시즌 AAA·MLB 구종(구속·RPM·IVB/HB 무브·헛스윙률) +
        선발 체력(IP/GS·투구수·후반 구속유지) + 데이터 기반 강점·단점·보완 포인트 + 과거 유사 KBO 외국인 Top 3
- 타자: 검증된 KBO K%(r=0.604)·BB%(r=0.312) [90% 구간] + PCL 보정 OPS+ +
        실시간 MLB 40인 로스터/계약 현실성 + 직전 시즌 AAA·MLB 타구속도(EV·HardHit·Barrel)·타구방향(Pull/Cent/Oppo) +
        실제 수비 포지션·이닝 + 데이터 기반 강점·단점·보완 포인트 + 과거 유사 KBO 외국인 Top 3

실행:
  python scouting_board.py --target 2027
"""
import argparse
import os
import pickle
import sqlite3
import unicodedata

import numpy as np
import pandas as pd
from scipy.stats import norm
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


def _pit_scouting_notes(r, stat_year=2026):
    """투수 데이터 기반 강점 / 단점(리스크) / 코칭·적응 보완 포인트 생성 (구위·무브·체력 포함)"""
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
    fb_rpm = float(r["fb_spin_rpm"]) if pd.notna(r.get("fb_spin_rpm")) else np.nan
    fb_ivb = float(r["fb_ivb_in"]) if pd.notna(r.get("fb_ivb_in")) else np.nan
    fb_hb = float(r["fb_hb_arm_in"]) if pd.notna(r.get("fb_hb_arm_in")) else np.nan
    sec_name = str(r.get("best_sec_pitch") or "")
    sec_whiff = float(r["best_sec_whiff_pct"]) if pd.notna(r.get("best_sec_whiff_pct")) else np.nan
    ip_gs = float(r["ip_per_start"]) if pd.notna(r.get("ip_per_start")) else np.nan
    pc_gs = float(r["pitches_per_start"]) if pd.notna(r.get("pitches_per_start")) else np.nan
    late_dv = float(r["late_velo_delta_kmh"]) if pd.notna(r.get("late_velo_delta_kmh")) else np.nan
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
        rpm_s = f" · {int(round(fb_rpm)):,} RPM" if pd.notna(fb_rpm) else ""
        pros.append(f"강속구 보유({fb_type} 평균 {fb_kmh:.1f}km/h{rpm_s})")
    elif pd.notna(fb_rpm) and fb_rpm >= 2350:
        pros.append(f"고회전 직구({fb_type} {int(round(fb_rpm)):,} RPM)")
    if pd.notna(fb_ivb) and fb_ivb >= 16.5 and fb_type in ("포심", "직구"):
        pros.append(f"우수한 수직 무브먼트(포심 IVB +{fb_ivb:.1f}in, 하이존 공략 유리)")
    elif pd.notna(fb_hb) and fb_hb >= 14.0 and fb_type in ("싱커", "투심"):
        pros.append(f"강한 암사이드 무브(싱커 HB +{fb_hb:.1f}in, 땅볼 유도 특화)")
    if sec_name and pd.notna(sec_whiff) and sec_whiff >= 36.0:
        pros.append(f"결정구 구위 우수({sec_name} 헛스윙률 {sec_whiff:.1f}%)")
    if pd.notna(ip_gs) and ip_gs >= 5.0:
        pc_s = f" · 평균 {pc_gs:.0f}구" if pd.notna(pc_gs) else ""
        pros.append(f"선발 이닝 소화력 우수(미국 {ip_gs:.2f}이닝/선발{pc_s})")
    if pd.notna(late_dv) and late_dv >= -0.2:
        pros.append(f"후반 구속 유지력 우수(70구+ Δ{late_dv:+.1f}km/h)")
    if eff_cnt >= 4:
        pros.append(f"풍부한 구종(8%↑ 실전 구종 {eff_cnt}개)")
    if hand == "L":
        pros.append("좌완 선발 희소성")
    if pcl >= 0.40 and float(r["pre_fip_minus"]) < 105:
        pros.append(f"PCL 극단적 타고투저 극복(PCL {pcl * 100:.0f}%)")
    if tier == "FA·방출·비MLB":
        pros.append("이적료 부담 적은 즉시 협상 가능 자원")
    if not pros:
        pros.append(f"전반적 지표 균형(예상 KBO FIP- {fip:.1f})")

    # 단점 · 리스크
    if tier == "MLB 40인 로스터":
        cons.append(f"계약 장벽: MLB 40인 로스터 소속({org})")
    elif tier == "MLB 베테랑 FA (고액 예상)":
        cons.append("계약 장벽: MLB 주전급 베테랑 FA(신규 외인 연봉 상한 100만$ 초과 우려)")
    elif tier == "마이너 유망주(25세↓)":
        cons.append(f"계약 장벽: 저연차 유망주({age}세, 구단 이적 허용 불투명)")
    gs_cur = r.get("gs_latest") if pd.notna(r.get("gs_latest")) else r.get("gs_2025")
    if pd.notna(gs_cur) and int(gs_cur) == 0:
        gs3 = int(r["gs_3y_tot"]) if pd.notna(r.get("gs_3y_tot")) else 0
        cons.append(f"{stat_year}년 불펜 전업(0선발 · 최근 3년 통산 {gs3}선발, 선발 재전환 빌드업 필요)")
        tips.append("KBO 선발 복귀를 위한 스프링캠프 투구수 단계적 증량(70→100구) 및 3순환 구위 유지 검증 필수")
    elif pd.notna(ip_gs) and ip_gs < 4.3:
        pc_s = f", 평균 {pc_gs:.0f}구" if pd.notna(pc_gs) else ""
        cons.append(f"선발 전환·이닝 리스크(미국 {ip_gs:.2f}이닝/선발{pc_s} · 대체선발/스윙맨)")
        tips.append("KBO 1·2선발(6이닝·100구 기준) 전환을 위한 캠프 단계적 투구수 빌드업 및 후반 구위 검증 필수")
    elif pd.notna(gs) and gs < 0.65:
        cons.append(f"스윙맨·불펜 겸업 이력(선발 비중 {gs * 100:.0f}%)")
        tips.append("선발 고정 시 투구수 빌드업 및 5이닝 이후 구위 유지 점검")
    if pd.notna(late_dv) and late_dv <= -1.5:
        cons.append(f"후반 구속 저하 뚜렷(70구+ 직구 {late_dv:+.1f}km/h)")
        tips.append("경기 후반 구속 저하 시 변화구 비중 확대 및 투구 폼 하체 밸런스 유지 보강")
    if bb >= 9.5:
        cons.append(f"제구 불안(예상 KBO BB% {bb:.1f}%)")
        tips.append("초구 스트라이크 선점 및 KBO ABS 상·하단 존 적응으로 볼넷 억제(BB% 1%p↓ 시 FIP- 약 3.1 개선)")
    if k < 19.5:
        cons.append(f"탈삼진 약함(예상 KBO K% {k:.1f}%)")
        tips.append("2스트라이크 이후 존 하단 브레이킹볼·오프스피드 결정구 헛스윙 유도 패턴 보강")
    if pd.notna(fb_kmh) and fb_kmh < 146.5:
        cons.append(f"직구 구속 열세({fb_type} 평균 {fb_kmh:.1f}km/h)")
        tips.append("직구 단독 승부 비중을 줄이고 변화구 터널링·좌우 코너 로케이션 활용 강화")
    if pd.notna(fb_ivb) and fb_ivb < 12.5 and fb_type == "포심":
        cons.append(f"포심 수직 무브 평범(IVB {fb_ivb:+.1f}in, 높은 존 장타 주의)")
        tips.append("높은 포심 일변도를 피하고 낮은 존·싱커/변화구 조합으로 정타 억제")
    if 0 < eff_cnt <= 2:
        cons.append(f"구종 단조로움(8%↑ 실전 구종 {eff_cnt}개)")
        tips.append("선발 3순환(TTO) 대응을 위해 제3 구종(체인지업·스플리터 등 반대 궤적 변화구) 비중 확대 필요")
    if pd.notna(hr9) and hr9 >= 1.35:
        cons.append(f"피홈런 위험(미국 HR/9 {hr9:.2f})")
        tips.append("높은 실투 억제 및 낮은 스트라이크존 공략 강화(대구·문학 등 타자친화 구장 원정 대비)")
    if age >= 32:
        cons.append(f"나이·체력 부담({age}세)")
    if mlb == 0:
        cons.append("최근 3년 MLB 등판 없음(마이너 표본 한정)")

    has_offspeed = any(tok in p_types for tok in ("체인지업", "스플리터", "포크볼"))
    if p_types and not has_offspeed and len(tips) < 3:
        tips.append("KBO 좌·우타자 밸런스를 고려해 체인지업·스플리터 등 오프스피드 완성도 보강 권장")

    if not cons:
        cons.append(f"뚜렷한 수치 결함 적음(단, 90% 상한 FIP- {hi90:.0f} 변동성 유의)")
    if not tips:
        tips.append("KBO ABS 스트라이크존 상·하단 적응과 주 1~2회 선발 로테이션 체력 유지에 집중")

    return " · ".join(pros[:4]), " · ".join(cons[:4]), " · ".join(tips[:3])


def _bat_scouting_notes(r):
    """타자 데이터 기반 강점 / 단점(리스크) / 코칭·적응 보완 포인트 생성 (타구속도·방향·수비 포함)"""
    pros, cons, tips = [], [], []
    k = float(r["pred_kbo_k_pct"])
    bb = float(r["pred_kbo_bb_pct"])
    iso = float(r["pred_kbo_iso"])
    ops_p = float(r["pre_ops_plus"])
    ops_raw = float(r["pre_ops_raw"])
    age = int(round(float(r["debut_age"]))) if pd.notna(r["debut_age"]) else 0
    gb = float(r["gb_pct_trk"]) / 100.0 if pd.notna(r.get("gb_pct_trk")) else (float(r["pre_gb_rate"]) if pd.notna(r["pre_gb_rate"]) else np.nan)
    pcl = float(r["pcl_share"]) if pd.notna(r["pcl_share"]) else 0.0
    mlb = float(r["mlb_share"]) if pd.notna(r["mlb_share"]) else 0.0
    ev_mph = float(r["avg_ev_mph"]) if pd.notna(r.get("avg_ev_mph")) else np.nan
    ev_kmh = float(r["avg_ev_kmh"]) if pd.notna(r.get("avg_ev_kmh")) else np.nan
    max_ev = float(r["max_ev_mph"]) if pd.notna(r.get("max_ev_mph")) else np.nan
    hh = float(r["hard_hit_pct"]) if pd.notna(r.get("hard_hit_pct")) else np.nan
    brl = float(r["barrel_pct"]) if pd.notna(r.get("barrel_pct")) else np.nan
    pull = float(r["pull_pct"]) if pd.notna(r.get("pull_pct")) else np.nan
    oppo = float(r["oppo_pct"]) if pd.notna(r.get("oppo_pct")) else np.nan
    pull_air = float(r["pull_air_pct"]) if pd.notna(r.get("pull_air_pct")) else np.nan
    pos_grp = str(r.get("pos_group") or "")
    primary_pos = str(r.get("primary_pos") or "")
    is_multi = int(r["is_multi_pos"]) if pd.notna(r.get("is_multi_pos")) else 0
    bside = str(r.get("bat_side") or "")
    tier = str(r.get("roster_tier") or "")
    org = str(r.get("current_org") or "")

    # 강점
    if k <= 18.0:
        pros.append(f"우수한 컨택·낮은 삼진율(예상 KBO K% {k:.1f}%, 전환 상관 0.604)")
    if bb >= 10.5:
        pros.append(f"뛰어난 선구안(예상 KBO BB% {bb:.1f}%)")
    if (pd.notna(ev_mph) and ev_mph >= 89.5) or (pd.notna(hh) and hh >= 43.0):
        pros.append(f"강한 타구 속도(평균 {ev_kmh:.1f}km/h · HardHit {hh:.1f}% · 최고 {max_ev:.1f}mph)")
    elif pd.notna(brl) and brl >= 9.0:
        pros.append(f"우수한 정타 생산(Barrel {brl:.1f}%)")
    if pd.notna(pull_air) and pull_air >= 19.0:
        pros.append(f"당겨친 장타 생산력 우수(Pull {pull:.0f}% · Pull-Air {pull_air:.1f}%)")
    elif pd.notna(oppo) and oppo >= 30.0:
        pros.append(f"전방향 스프레이 히팅(Oppo {oppo:.1f}%, 넓은 구장 적응 유리)")
    if pos_grp in ("중견수 (CF)", "센터 내야 (2B/SS)"):
        pros.append(f"센터라인 수비 가치 보유({pos_grp})")
    elif is_multi and pos_grp not in ("1루수 (1B)", "1B/DH 전담"):
        pros.append(f"멀티 포지션 수비 활용도({r.get('playable_positions', primary_pos)})")
    if ops_p >= 125:
        pros.append(f"리그 보정 최상위 타격(미국 보정 OPS+ {ops_p:.0f})")
    if bside == "S":
        pros.append("스위치 히터(좌·우완 플래툰 대응)")
    if tier == "FA·방출·비MLB":
        pros.append("이적료 부담 적은 즉시 협상 가능 자원")
    if not pros:
        pros.append(f"리그 보정 OPS+ {ops_p:.0f} · 선구안/컨택 균형형")

    # 단점 · 리스크
    if tier == "MLB 40인 로스터":
        cons.append(f"계약 장벽: MLB 40인 로스터 소속({org})")
    elif tier == "MLB 베테랑 FA (고액 예상)":
        cons.append("계약 장벽: MLB 주전급 베테랑 FA(신규 외인 연봉 상한 100만$ 초과 우려)")
    elif tier == "마이너 유망주(25세↓)":
        cons.append(f"계약 장벽: 저연차 유망주({age}세, 구단 이적 허용 불투명)")
    if pos_grp == "포수 (C)":
        cons.append("포지션 특수성: 주 포지션 포수(KBO 외국인 타자 포수 기용 사례 극소수 → 1B/DH 겸업 검토 필요)")
    elif pos_grp in ("1루수 (1B)", "1B/DH 전담") and not is_multi:
        cons.append(f"수비 활용도 제한({pos_grp} 전담, 타격 생산성 요구치 높음)")
        tips.append("1루·지명타자 전담인 만큼 장타 생산 극대화 및 국내 코너 야수와의 로스터 교통정리 선행")
    if k >= 24.0:
        cons.append(f"삼진 위험 높음(예상 KBO K% {k:.1f}%, KBO 전환 상관 높아 지속 우려)")
        tips.append("KBO 투수의 떨어지는 포크볼·슬라이더 유인구 체이스 억제 및 2스트라이크 컨택 어프로치 보완")
    if bb < 8.0:
        cons.append(f"볼넷·선구안 약함(예상 KBO BB% {bb:.1f}%)")
        tips.append("초구 성급한 스윙 절제와 KBO ABS 존 경계선 선구안 적응으로 출루율 바닥 보강")
    if pd.notna(ev_mph) and ev_mph < 85.5 and (pd.isna(hh) or hh < 30.0):
        hh_s = f" · HardHit {hh:.1f}%" if pd.notna(hh) else ""
        cons.append(f"타구 속도 열세(평균 {ev_kmh:.1f}km/h{hh_s})")
        tips.append("정타 발사각(SweetSpot) 최적화와 중심 타선보다 상위·수비 특화 롤로 기용 검토")
    elif iso < 0.165:
        cons.append(f"외인 타자 기준 장타력 아쉬움(예상 ISO {iso:.3f})")
        tips.append("당겨치기·정타 발사각 보강(장타보다 출루·수비 가치가 필요한 구단에 적합)")
    if pd.notna(pull) and pull >= 50.0 and k >= 22.0:
        cons.append(f"극단적 당겨치기 편향(Pull {pull:.0f}%, 바깥쪽 변화구 약점 노출 우려)")
        tips.append("바깥쪽 유인구 억지 당겨치기 대신 중견·반대 방향 타구 비중 확대 훈련")
    if pcl >= 0.45:
        cons.append(f"PCL 고지대 환경 비중 높음(PCL {pcl * 100:.0f}%, 원시 OPS {ops_raw:.3f} 거품 주의)")
        if pd.notna(ev_mph) and ev_mph < 87.5:
            tips.append("고지대 비거리 거품 대비 평균 타구속도가 평범해 실전 파워 직접 검증 필요")
    if pd.notna(gb) and gb >= 0.50:
        cons.append(f"땅볼 편향(GB {gb * 100:.0f}%, 장타 전환 제약)")
        tips.append("어택 앵글(발사각) 상향 조정으로 땅볼 병살 위험 축소 및 외야 장타 전환 유도")
    if age >= 32:
        cons.append(f"나이 부담({age}세)")
    if mlb == 0:
        cons.append("최근 3년 MLB 출전 없음(마이너 표본 한정)")

    if not cons:
        cons.append("수치상 뚜렷한 결함은 적으나 타자 종합 OPS+ 첫해 변동성(90% 구간 폭 ±47) 유의")
    if not tips:
        tips.append("KBO 투수의 변화구 타이밍과 ABS 상·하단 존 적응, 홈구장 크기에 맞춘 타구 방향 최적화")

    return " · ".join(pros[:4]), " · ".join(cons[:4]), " · ".join(tips[:3])
def _pit_pi90_assessment(r, stat_year=2026):
    """90% 예측 구간 기반 확률(천장/바닥) 및 2019~2026 백테스트 반영 이탈 신호 측정"""
    lo, hi = float(r["fip_minus_lo90"]), float(r["fip_minus_hi90"])
    p_avg, p_ace = float(r["prob_kbo_above_avg"]), float(r["prob_kbo_ace"])
    k_lo, k_hi = float(r["k_pct_lo90"]), float(r["k_pct_hi90"])
    bb_lo, bb_hi = float(r["bb_pct_lo90"]), float(r["bb_pct_hi90"])
    ff_ivb = float(r["ff_ivb_in"]) if pd.notna(r.get("ff_ivb_in")) else np.nan
    ff_use = float(r["ff_usage_pct"]) if pd.notna(r.get("ff_usage_pct")) else 0.0
    rec_lvl = str(r.get("recent_level") or "AAA")
    f_cur = float(r["recent_fip_latest"]) if pd.notna(r.get("recent_fip_latest")) else np.nan
    dfip = float(r["recent_fip_delta_1y"]) if pd.notna(r.get("recent_fip_delta_1y")) else np.nan
    yr_s = str(stat_year)[-2:]
    prev_span = f"{str(stat_year - 2)[-2:]}~{str(stat_year - 1)[-2:]}"

    # 백테스트 채택(24~26, n=33): 포심 IVB >= 16in (구사율 15%↑) 그룹 K% +3.7%p · FIP- -9.2점 상방
    # 백테스트 기각(19~26, n=100): 미국 HR/9 >= 1.35 (p=0.749) · 저IVB(n=4)는 오탐 방지로 신호에서 제외
    up_ivb = pd.notna(ff_ivb) and ff_ivb >= 16.0 and ff_use >= 15.0
    dn_dec = (pd.notna(f_cur) and f_cur >= 110.0) or (pd.notna(f_cur) and f_cur >= 100.0 and pd.notna(dfip) and dfip >= 15.0)

    if up_ivb and dn_dec:
        sig = f"⬆️🔎 양면(하이IVB·{yr_s}년 하락)"
    elif up_ivb:
        sig = "⬆️ 상방 잠재(포심 하이IVB)"
    elif dn_dec:
        sig = f"🔎 참고 주의({yr_s}년 하락)"
    else:
        sig = "✅ 구간 안정"

    parts = [
        f"FIP- 90% 구간 [{lo:.0f}(상방 천장) ~ {hi:.0f}(하방 바닥)] · 평균 이상(≤100) 확률 {p_avg:.0f}% · 에이스급(≤85) 확률 {p_ace:.0f}%",
        f"세부 90% 구간: K% [{k_lo:.1f}~{k_hi:.1f}%] · BB% [{bb_lo:.1f}~{bb_hi:.1f}%]",
    ]
    reasons = []
    if up_ivb:
        reasons.append(f"검증 상방 신호: 포심 IVB {ff_ivb:+.1f}in(구사율 {ff_use:.0f}%, 24~26 ≥16in 그룹 KBO K% 예측 대비 +3.7%p·FIP- −9.2점)")
    if dn_dec:
        d_s = f", {prev_span} {rec_lvl} 대비 Δ{dfip:+.0f}" if pd.notna(dfip) else ""
        reasons.append(f"참고 주의: {stat_year} {rec_lvl} FIP- {f_cur:.0f}{d_s}(19~26 하방 이탈률 11.5% vs 5.4%, 비유의 p=0.43 참고용)")
    if not reasons:
        f_s = f"{stat_year} {rec_lvl} FIP- {f_cur:.0f}" if pd.notna(f_cur) else "최근 추세 안정"
        ff_s = f" · 포심 IVB {ff_ivb:+.1f}in" if pd.notna(ff_ivb) and ff_use >= 15.0 else ""
        reasons.append(f"구간 이탈 특이 신호 없음({f_s}{ff_s}, 단 모델 미포함 KBO 구장·피홈런 변동 유의)")
    parts.append("이탈 신호 진단: " + " / ".join(reasons))
    return sig, " · ".join(parts)


def _bat_pi90_assessment(r, stat_year=2026):
    """타자 90% 예측 구간(K%·BB%·참고 OPS+) 확률 및 2019~2026 백테스트 반영 이탈 신호 측정"""
    k_lo, k_hi = float(r["k_pct_lo90"]), float(r["k_pct_hi90"])
    bb_lo, bb_hi = float(r["bb_pct_lo90"]), float(r["bb_pct_hi90"])
    o_lo, o_hi = float(r["ref_ops_lo90"]), float(r["ref_ops_hi90"])
    p_k22, p_bb9 = float(r["prob_k_under22"]), float(r["prob_bb_over9"])
    rec_lvl = str(r.get("recent_level") or "AAA")
    o_cur = float(r["recent_ops_latest"]) if pd.notna(r.get("recent_ops_latest")) else np.nan
    dops = float(r["recent_ops_delta_1y"]) if pd.notna(r.get("recent_ops_delta_1y")) else np.nan
    aa_sh = float(r["aa_share"]) if pd.notna(r.get("aa_share")) else 0.0
    tot_pa = float(r["pre_tot_pa"]) if pd.notna(r.get("pre_tot_pa")) else 0.0
    ev = float(r["avg_ev_kmh"]) if pd.notna(r.get("avg_ev_kmh")) else np.nan
    brl = float(r["barrel_pct"]) if pd.notna(r.get("barrel_pct")) else np.nan
    prev_span = f"{str(stat_year - 2)[-2:]}~{str(stat_year - 1)[-2:]}"

    # 백테스트(19~26, n=54): AA·소표본 경계 유의(OPS+ 94.7 vs 118.6, p=0.066)만 주의 신호 유지
    # 백테스트 기각: MLB고삼진(p=0.935) · 직전연도 하락(평균회귀 반등 OPS+ 124.4 vs 114.2)은 오탐 방지로 제거
    up_ev = pd.notna(ev) and ev >= 145.0 and pd.notna(brl) and brl >= 10.0
    up_tr = pd.notna(o_cur) and o_cur >= 125.0 and pd.notna(dops) and dops >= 10.0
    up_pow = up_ev or up_tr
    dn_smp = aa_sh >= 0.50 or tot_pa < 300

    if up_pow and dn_smp:
        sig = "🔎⚠️ 양면(강타·AA소표본)"
    elif dn_smp:
        sig = "⚠️ 표본·레벨 주의(AA·소표본)"
    elif up_pow:
        sig = "🔎 강타·상승 참고(EV·추세)"
    else:
        sig = "✅ 구간 안정"

    parts = [
        f"K% 90% 구간 [{k_lo:.1f}~{k_hi:.1f}%] (안정 컨택 K%≤22% 확률 {p_k22:.0f}%) · BB% 90% 구간 [{bb_lo:.1f}~{bb_hi:.1f}%] (BB%≥9% 확률 {p_bb9:.0f}%)",
        f"참고 OPS+ 90% 구간 [{o_lo:.0f}~{o_hi:.0f}] (선발 편향으로 폭 넓음)",
    ]
    reasons = []
    if dn_smp:
        reasons.append(f"경계 주의: 표본·레벨 부족(총 {int(tot_pa)}PA, AA 비중 {aa_sh*100:.0f}% · 19~26 해당 그룹 OPS+ 94.7 vs 118.6, p=0.066)")
    if up_ev:
        reasons.append(f"강한 타구 품질 참고(EV {ev:.1f}km/h · Barrel {brl:.1f}%)")
    if up_tr:
        reasons.append(f"{stat_year} {rec_lvl} OPS+ {o_cur:.0f} 상승 추세 참고({prev_span} 대비 Δ{dops:+.0f}, 19~26 +13.1점 방향·비유의)")
    if not reasons:
        o_s = f"{stat_year} {rec_lvl} OPS+ {o_cur:.0f}" if pd.notna(o_cur) else "최근 추세 안정"
        reasons.append(f"구간 이탈 특이 신호 없음({o_s})")
    parts.append("이탈 신호 진단: " + " / ".join(reasons))
    return sig, " · ".join(parts)


def _merge_profiles(df, prof_df, is_pitcher):
    if prof_df is None or len(prof_df) == 0:
        df["hand_ko"] = "-"
        df["is_40man"] = 0
        df["roster_tier"] = "미확인"
        df["kbo_feasibility"] = "미확인"
        df["current_org"] = "-"
        df["last_tx_date"] = ""
        df["last_tx_desc"] = ""
        if is_pitcher:
            df["pitch_hand"] = ""
            df["primary_fb_type"] = None
            df["fb_velo_mph"] = np.nan
            df["fb_velo_kmh"] = np.nan
            df["effective_pitch_count"] = 0
            df["arsenal_summary"] = ""
            df["pitch_types"] = ""
        else:
            df["bat_side"] = ""
        return df

    base_cols = [
        "mlbam_id", "is_40man", "roster_tier",
        "kbo_feasibility", "current_org", "last_tx_date", "last_tx_desc",
    ]
    if is_pitcher:
        keep_cols = base_cols + [
            "pitch_hand", "primary_fb_type", "fb_velo_mph", "fb_velo_kmh",
            "effective_pitch_count", "arsenal_summary", "pitch_types",
        ]
    else:
        keep_cols = base_cols + ["bat_side"]

    m = df.merge(prof_df[keep_cols], on="mlbam_id", how="left")
    m["is_40man"] = m["is_40man"].fillna(0).astype(int)
    m["roster_tier"] = m["roster_tier"].fillna("미확인")
    m["kbo_feasibility"] = m["kbo_feasibility"].fillna("미확인")
    m["current_org"] = m["current_org"].fillna("-")
    m["last_tx_date"] = m["last_tx_date"].fillna("")
    m["last_tx_desc"] = m["last_tx_desc"].fillna("")

    # KBO 신규 외인 연봉 상한(100만$) 초과가 유력한 MLB 주전급 베테랑 FA를 별도 티어로 분리
    if is_pitcher:
        m["effective_pitch_count"] = m["effective_pitch_count"].fillna(0).astype(int)
        m["arsenal_summary"] = m["arsenal_summary"].fillna("")
        m["pitch_types"] = m["pitch_types"].fillna("")
        m["hand_ko"] = m["pitch_hand"].map(HAND_KO).fillna("-")
        vet_fa = (m["roster_tier"] == "FA·방출·비MLB") & (m["mlb_share"] >= 0.70) & (m["pre_aaa_ip"] < 50.0)
    else:
        m["hand_ko"] = m["bat_side"].map(BAT_SIDE_KO).fillna("-")
        vet_fa = (m["roster_tier"] == "FA·방출·비MLB") & (m["mlb_share"] >= 0.70) & (m["pre_aaa_pa"] < 150)

    m.loc[vet_fa, "roster_tier"] = "MLB 베테랑 FA (고액 예상)"
    m.loc[vet_fa, "kbo_feasibility"] = "연봉 상한(100만$) 초과 우려"
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=2027, help="대상 KBO 영입 시즌 (2026 또는 2027)")
    args = ap.parse_args()
    target_yr = args.target
    stat_year = target_yr - 1
    yr_s = str(stat_year)[-2:]
    sfx = "" if target_yr == 2026 else f"_{target_yr}"

    os.makedirs(EXPORTS_DIR, exist_ok=True)
    with open(MODEL_PATH, "rb") as f:
        bundle = pickle.load(f)
    con = sqlite3.connect(DB_PATH)

    cand_b = T.prep_df(pd.read_sql(f"SELECT * FROM v_candidates_{target_yr}_bat", con), "B")
    cand_p = T.prep_df(pd.read_sql(f"SELECT * FROM v_candidates_{target_yr}_pit", con), "P")
    cand_b["pcl_share"] = cand_b["pcl_share"].fillna(0.0)
    cand_p["pcl_share"] = cand_p["pcl_share"].fillna(0.0)
    hist_b = T.prep_df(pd.read_sql("SELECT * FROM v_panel_batters", con), "B")
    hist_p = T.prep_df(pd.read_sql("SELECT * FROM v_panel_pitchers", con), "P")
    kbo_b_env = pd.read_sql("SELECT season, 'KBO' AS level, 'KBO' AS league_group, lg_ops, lg_iso, lg_k_pct, lg_bb_pct FROM v_kbo_bat_env", con)
    us_b_env = pd.read_sql("SELECT season, level, league_group, lg_ops, lg_iso, lg_k_pct, lg_bb_pct FROM v_us_bat_env WHERE league_group != 'MEX'", con)
    kbo_p_env = pd.read_sql("SELECT season, 'KBO' AS level, 'KBO' AS league_group, lg_era, lg_k_pct, lg_bb_pct, lg_k_bb_pct, lg_hr9 FROM v_kbo_pit_env", con)
    us_p_env = pd.read_sql("SELECT season, level, league_group, lg_era, lg_k_pct, lg_bb_pct, lg_k_bb_pct, lg_hr9 FROM v_us_pit_env WHERE league_group != 'MEX'", con)

    existing_tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    def _load_tbl(base):
        t = f"{base}{sfx}"
        return pd.read_sql(f"SELECT * FROM {t}", con) if t in existing_tables else None
    prof_df = _load_tbl("candidate_profiles")
    ars_df = _load_tbl("candidate_pitch_arsenal")
    ars_trk_df = _load_tbl("candidate_pitch_tracking")
    stam_df = _load_tbl("candidate_pitcher_stamina")
    b_trk_df = _load_tbl("candidate_batter_tracking")
    b_fld_df = _load_tbl("candidate_batter_fielding")
    us_p_3y = pd.read_sql(f"SELECT mlbam_id, season, level, ip, fip_minus FROM v_us_pit_norm WHERE season BETWEEN {stat_year - 2} AND {stat_year}", con)
    us_b_3y = pd.read_sql(f"SELECT mlbam_id, season, level, pa, ops_plus, k_pct FROM v_us_bat_norm WHERE season BETWEEN {stat_year - 2} AND {stat_year}", con)
    wiki_df = pd.read_sql("SELECT role, name_en, name_ko, debut_year FROM wiki_foreign_kbo", con) if "wiki_foreign_kbo" in existing_tables else pd.DataFrame()
    con.close()

    def _norm_en(s):
        s = unicodedata.normalize("NFKD", str(s or ""))
        return "".join(ch for ch in s if not unicodedata.combining(ch)).strip().lower()

    # 2026~2027 KBO 기입단 선수 상태 맵 구축 (MLB API가 잡지 못하는 KBO 계약 표시)
    kbo_signed_by_id = {}
    for fn in ("val_2026_blind_pitchers.csv", "val_2026_blind_batters.csv"):
        vp_path = os.path.join(EXPORTS_DIR, fn)
        if os.path.exists(vp_path):
            vdf = pd.read_csv(vp_path)
            for _, vr in vdf.iterrows():
                if pd.notna(vr.get("mlbam_id")):
                    kbo_signed_by_id[int(vr["mlbam_id"])] = f"KBO 2026 입단 ({vr['team_name']} · {vr['player_name_ko']})"
    wiki_new_by_name = {}
    if len(wiki_df) > 0:
        for _, wr in wiki_df[wiki_df["debut_year"].isna()].iterrows():
            nm = _norm_en(wr.get("name_en"))
            ko = str(wr.get("name_ko") or "").strip()
            if nm:
                wiki_new_by_name[nm] = f"KBO 2027 입단 ({ko})" if ko else "KBO 2027 입단"

    def _apply_kbo_signed(df_in):
        statuses = []
        orgs = df_in["current_org"].tolist()
        for idx, (_, r) in enumerate(df_in.iterrows()):
            mid = int(r["mlbam_id"])
            nm = _norm_en(r.get("name_en"))
            st_txt = kbo_signed_by_id.get(mid) or wiki_new_by_name.get(nm, "")
            statuses.append(st_txt)
            if st_txt:
                cur = str(orgs[idx])
                if cur in ("FA (자유계약)", "방출 (FA)", "비소속/FA", "-"):
                    orgs[idx] = st_txt
                elif "KBO" not in cur:
                    orgs[idx] = f"{cur} · {st_txt}"
        df_in["kbo_signed_status"] = statuses
        df_in["current_org"] = orgs
        return df_in

    # 직전 시즌(stat_year) vs 직전 2시즌 동일 레벨(AAA 우선, MLB 전용 선수는 MLB 보조) 추세 집계
    def _pit_recent_df(df_u):
        rows = []
        for mid, g in df_u.groupby("mlbam_id"):
            rec_lvl, f_cur, f_prev = "", np.nan, np.nan
            for lv in ("AAA", "MLB"):
                gl = g[g["level"] == lv]
                g1 = gl[gl["season"] == stat_year]
                if len(g1) and g1["ip"].sum() >= 15:
                    g23 = gl[gl["season"].isin([stat_year - 2, stat_year - 1])]
                    rec_lvl = lv
                    f_cur = float(np.average(g1["fip_minus"], weights=g1["ip"]))
                    f_prev = float(np.average(g23["fip_minus"], weights=g23["ip"])) if len(g23) and g23["ip"].sum() >= 15 else np.nan
                    break
            rows.append({
                "mlbam_id": int(mid),
                "recent_level": rec_lvl,
                "recent_fip_latest": round(f_cur, 1) if pd.notna(f_cur) else np.nan,
                "recent_fip_delta_1y": round(f_cur - f_prev, 1) if pd.notna(f_cur) and pd.notna(f_prev) else np.nan,
            })
        return pd.DataFrame(rows)

    def _bat_recent_df(df_u):
        rows = []
        for mid, g in df_u.groupby("mlbam_id"):
            rec_lvl, o_cur, o_prev = "", np.nan, np.nan
            for lv in ("AAA", "MLB"):
                gl = g[g["level"] == lv]
                g1 = gl[gl["season"] == stat_year]
                if len(g1) and g1["pa"].sum() >= 40:
                    g23 = gl[gl["season"].isin([stat_year - 2, stat_year - 1])]
                    rec_lvl = lv
                    o_cur = float(np.average(g1["ops_plus"], weights=g1["pa"]))
                    o_prev = float(np.average(g23["ops_plus"], weights=g23["pa"])) if len(g23) and g23["pa"].sum() >= 40 else np.nan
                    break
            rows.append({
                "mlbam_id": int(mid),
                "recent_level": rec_lvl,
                "recent_ops_latest": round(o_cur, 1) if pd.notna(o_cur) else np.nan,
                "recent_ops_delta_1y": round(o_cur - o_prev, 1) if pd.notna(o_cur) and pd.notna(o_prev) else np.nan,
            })
        return pd.DataFrame(rows)

    pit_rec_df = _pit_recent_df(us_p_3y)
    bat_rec_df = _bat_recent_df(us_b_3y)

    # 순수 선발 투수(선발 비중 80%↑ & 8선발↑)는 공식 IP/GS로 하향 편향 보정 + KBO 실전 체력 등급 재산정
    if stam_df is not None and len(stam_df) > 0:
        stam_df = stam_df.copy()
        if "ip_latest" not in stam_df.columns and "ip_2025" in stam_df.columns:
            stam_df = stam_df.rename(columns={"ip_2025": "ip_latest", "gs_2025": "gs_latest", "g_2025": "g_latest"})
        pure_st = (stam_df["gs_latest"] >= 8) & (stam_df["g_latest"] > 0) & ((stam_df["gs_latest"] / stam_df["g_latest"]) >= 0.80)
        stam_df.loc[pure_st, "ip_per_start"] = (stam_df.loc[pure_st, "ip_latest"] / stam_df.loc[pure_st, "gs_latest"]).round(2)

        def _grade(row):
            ip_s = row["ip_per_start"]
            pc_s = row["pitches_per_start"]
            ip_cur = row["ip_latest"]
            gs_cur = int(row["gs_latest"]) if pd.notna(row.get("gs_latest")) else 0
            g_cur = int(row["g_latest"]) if pd.notna(row.get("g_latest")) else 0
            gs_ratio = gs_cur / g_cur if g_cur > 0 else 0.0
            if gs_cur == 0:
                return f"불펜 전환 ({yr_s}년 0선발 · 과거 선발)"
            if gs_cur < 8 and gs_ratio < 0.50:
                return "선발 전환·스윙맨 (미국 4.3↓)"
            if pd.notna(ip_s) and ip_s >= 5.0 and gs_cur >= 8 and ((pd.notna(pc_s) and pc_s >= 78) or (pd.notna(ip_cur) and ip_cur >= 115)):
                return "이닝이터 (미국 5.0+)"
            if pd.notna(ip_s) and ip_s >= 4.3 and gs_cur >= 8:
                return "선발 적합 (미국 4.3~5.0)"
            if pd.notna(ip_s):
                return "선발 전환·스윙맨 (미국 4.3↓)"
            return "미확인"

        stam_df["stamina_grade"] = stam_df.apply(_grade, axis=1)
    fip_p, fip_sd = T.predict_2stage_pit(bundle["pit"]["fip_minus_2s"], cand_p)
    fip_m2, _ = T.predict_from_fit(bundle["pit"]["fip_minus_m2"], cand_p)
    pk, pk_sd = T.predict_from_fit(bundle["pit"]["k_pct"], cand_p)
    pb, pb_sd = T.predict_from_fit(bundle["pit"]["bb_pct"], cand_p)
    pkbb, _ = T.predict_from_fit(bundle["pit"]["k_bb_pct"], cand_p)

    ref_era_yr = stat_year if (kbo_p_env["season"] == stat_year).any() else int(kbo_p_env["season"].max())
    kbo_era_ref = float(kbo_p_env.loc[kbo_p_env["season"] == ref_era_yr, "lg_era"].iloc[0])
    cand_p["pred_kbo_fip_minus"] = np.round(fip_p, 1)
    cand_p["fip_minus_lo90"] = np.round(fip_p - 1.645 * fip_sd, 1)
    cand_p["fip_minus_hi90"] = np.round(fip_p + 1.645 * fip_sd, 1)
    cand_p["fip_pi90_width"] = np.round(cand_p["fip_minus_hi90"] - cand_p["fip_minus_lo90"], 1)
    cand_p["prob_kbo_above_avg"] = np.round(norm.cdf((100.0 - fip_p) / np.maximum(fip_sd, 1e-6)) * 100, 1)
    cand_p["prob_kbo_ace"] = np.round(norm.cdf((85.0 - fip_p) / np.maximum(fip_sd, 1e-6)) * 100, 1)
    cand_p[f"pred_kbo_fip_{ref_era_yr}eq"] = np.round(kbo_era_ref * fip_p / 100.0, 2)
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
    if stam_df is not None and len(stam_df) > 0:
        cand_p = cand_p.merge(stam_df, on="mlbam_id", how="left")
    if ars_trk_df is not None and len(ars_trk_df) > 0:
        # Align primary fastball label/velocity with the exact AAA+MLB pitch behind fb_spin_rpm & fb_ivb_in
        fb_trk = (
            ars_trk_df[ars_trk_df["pitch_type"].isin(["FF", "FA", "SI", "FT", "FC"])]
            .sort_values(["mlbam_id", "usage_pct"], ascending=[True, False])
            .drop_duplicates("mlbam_id")
            .set_index("mlbam_id")
        )
        has_fb = cand_p["mlbam_id"].isin(fb_trk.index)
        cand_p.loc[has_fb, "primary_fb_type"] = cand_p.loc[has_fb, "mlbam_id"].map(fb_trk["pitch_name_ko"])
        cand_p.loc[has_fb, "fb_velo_mph"] = cand_p.loc[has_fb, "mlbam_id"].map(fb_trk["avg_speed_mph"])
        cand_p.loc[has_fb, "fb_velo_kmh"] = cand_p.loc[has_fb, "mlbam_id"].map(fb_trk["avg_speed_kmh"])
        # 싱커/커터 주력 투수라도 포심(FF/FA) 15%↑ 병행 시 포심 IVB 신호를 정확히 포착하도록 별도 컬럼 추출
        ff_trk = (
            ars_trk_df[ars_trk_df["pitch_type"].isin(["FF", "FA"])]
            .sort_values(["mlbam_id", "usage_pct"], ascending=[True, False])
            .drop_duplicates("mlbam_id")
            .set_index("mlbam_id")
        )
        cand_p["ff_usage_pct"] = cand_p["mlbam_id"].map(ff_trk["usage_pct"])
        cand_p["ff_ivb_in"] = cand_p["mlbam_id"].map(ff_trk["ivb_in"])
    cand_p = _apply_kbo_signed(cand_p)
    cand_p = cand_p.merge(pit_rec_df, on="mlbam_id", how="left")
    p_pi90 = [_pit_pi90_assessment(row, stat_year=stat_year) for _, row in cand_p.iterrows()]
    cand_p["pi90_signal"] = [x[0] for x in p_pi90]
    cand_p["pi90_detail"] = [x[1] for x in p_pi90]
    p_notes = [_pit_scouting_notes(row, stat_year=stat_year) for _, row in cand_p.iterrows()]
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
    cand_b["prob_k_under22"] = np.round(norm.cdf((0.22 - bk) / np.maximum(bk_sd, 1e-6)) * 100, 1)
    cand_b["pred_kbo_bb_pct"] = np.round(bbb * 100, 1)
    cand_b["bb_pct_lo90"] = np.round((bbb - 1.645 * bbb_sd) * 100, 1)
    cand_b["bb_pct_hi90"] = np.round((bbb + 1.645 * bbb_sd) * 100, 1)
    cand_b["prob_bb_over9"] = np.round((1.0 - norm.cdf((0.09 - bbb) / np.maximum(bbb_sd, 1e-6))) * 100, 1)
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
    cand_b = _apply_kbo_signed(cand_b)
    if b_trk_df is not None and len(b_trk_df) > 0:
        cand_b = cand_b.merge(b_trk_df, on="mlbam_id", how="left")
    if b_fld_df is not None and len(b_fld_df) > 0:
        cand_b = cand_b.merge(b_fld_df, on="mlbam_id", how="left")
    cand_b = cand_b.merge(bat_rec_df, on="mlbam_id", how="left")
    b_pi90 = [_bat_pi90_assessment(row, stat_year=stat_year) for _, row in cand_b.iterrows()]
    cand_b["pi90_signal"] = [x[0] for x in b_pi90]
    cand_b["pi90_detail"] = [x[1] for x in b_pi90]
    b_notes = [_bat_scouting_notes(row) for _, row in cand_b.iterrows()]
    cand_b["scouting_pros"] = [x[0] for x in b_notes]
    cand_b["scouting_cons"] = [x[1] for x in b_notes]
    cand_b["improvement_plan"] = [x[2] for x in b_notes]
    cand_b = cand_b.sort_values(["pre_ops_plus", "discipline_index"], ascending=[False, False]).reset_index(drop=True)
    cand_b.insert(0, "rank_us_ops_plus", np.arange(1, len(cand_b) + 1))

    # 3) 과거 외국인 패널 + OOF 예측 병합 (Tableau 검증 대시보드 & 앱 대조용)
    def _oof_skill_df(panel_df, feats, target, vol_col, min_vol, pfx):
        sub = panel_df[panel_df[vol_col] >= min_vol].copy()
        chunks = []
        for yr in sorted(sub["debut_season"].unique()):
            if yr < 2019:
                continue
            tr = sub[sub["debut_season"] < yr]
            te = sub[sub["debut_season"] == yr].copy()
            if len(tr) < 10 or len(te) == 0:
                continue
            pred, sd, _ = T.fit_predict_bayes(tr, te, feats, target, vol_col)
            chunks.append(pd.DataFrame({
                "kbo_player_id": te["kbo_player_id"].values,
                f"oof_pred_{pfx}": np.round(pred * 100, 1),
                f"oof_{pfx}_lo90": np.round((pred - 1.645 * sd) * 100, 1),
                f"oof_{pfx}_hi90": np.round((pred + 1.645 * sd) * 100, 1),
            }))
        return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=["kbo_player_id"])

    oof_b = pd.read_csv(os.path.join(RESULTS_DIR, "oof_batters.csv"))[["kbo_player_id", "pred", "lo90", "hi90"]].rename(
        columns={"pred": "oof_pred_ops_plus", "lo90": "oof_lo90", "hi90": "oof_hi90"})
    oof_p = pd.read_csv(os.path.join(RESULTS_DIR, "oof_pitchers.csv"))[["kbo_player_id", "pred", "lo90", "hi90"]].rename(
        columns={"pred": "oof_pred_fip_minus", "lo90": "oof_lo90", "hi90": "oof_hi90"})
    hist_b_exp = (
        hist_b.merge(oof_b, on="kbo_player_id", how="left")
        .merge(_oof_skill_df(hist_b, T.SKILL_COLS_BAT["kbo_k_pct"], "kbo_k_pct", "kbo_pa", 100, "k_pct"), on="kbo_player_id", how="left")
        .merge(_oof_skill_df(hist_b, T.SKILL_COLS_BAT["kbo_bb_pct"], "kbo_bb_pct", "kbo_pa", 100, "bb_pct"), on="kbo_player_id", how="left")
    )
    hist_p_exp = (
        hist_p.merge(oof_p, on="kbo_player_id", how="left")
        .merge(_oof_skill_df(hist_p, T.SKILL_COLS_PIT["kbo_k_pct"], "kbo_k_pct", "kbo_ip", 40.0, "k_pct"), on="kbo_player_id", how="left")
        .merge(_oof_skill_df(hist_p, T.SKILL_COLS_PIT["kbo_bb_pct"], "kbo_bb_pct", "kbo_ip", 40.0, "bb_pct"), on="kbo_player_id", how="left")
    )

    # 4) 저장 (UTF-8-SIG: Excel·Tableau 한글 호환)
    cand_p.to_csv(os.path.join(EXPORTS_DIR, f"board_{target_yr}_pitchers.csv"), index=False, encoding="utf-8-sig")
    cand_b.to_csv(os.path.join(EXPORTS_DIR, f"board_{target_yr}_batters.csv"), index=False, encoding="utf-8-sig")
    hist_p_exp.to_csv(os.path.join(EXPORTS_DIR, "historical_foreign_pitchers.csv"), index=False, encoding="utf-8-sig")
    hist_b_exp.to_csv(os.path.join(EXPORTS_DIR, "historical_foreign_batters.csv"), index=False, encoding="utf-8-sig")
    pd.concat([kbo_b_env, us_b_env], ignore_index=True).to_csv(
        os.path.join(EXPORTS_DIR, "league_env_batting.csv"), index=False, encoding="utf-8-sig")
    pd.concat([kbo_p_env, us_p_env], ignore_index=True).to_csv(
        os.path.join(EXPORTS_DIR, "league_env_pitching.csv"), index=False, encoding="utf-8-sig")
    if ars_trk_df is not None and len(ars_trk_df) > 0:
        ars_use = ars_trk_df.rename(columns={
            "tracking_level": "arsenal_level",
            "total_tracked_pitches": "total_pitches",
        })
        ars_exp = ars_use.merge(cand_p[["mlbam_id", "name_en", "roster_tier"]], on="mlbam_id", how="inner")
        ars_exp.to_csv(os.path.join(EXPORTS_DIR, f"pitcher_arsenal_{target_yr}.csv"), index=False, encoding="utf-8-sig")
    elif ars_df is not None and len(ars_df) > 0:
        ars_exp = ars_df.merge(cand_p[["mlbam_id", "name_en", "roster_tier"]], on="mlbam_id", how="inner")
        ars_exp.to_csv(os.path.join(EXPORTS_DIR, f"pitcher_arsenal_{target_yr}.csv"), index=False, encoding="utf-8-sig")
    print(f"스카우팅 보드 및 Tableau 마트 저장 완료 ({EXPORTS_DIR}/):")
    print(f"  - {target_yr} 투수 후보 {len(cand_p)}명 (비40인 {int((cand_p['is_40man'] == 0).sum())}명) / 타자 후보 {len(cand_b)}명 (비40인 {int((cand_b['is_40man'] == 0).sum())}명)")
    real_p = cand_p[cand_p["roster_tier"].isin(["FA·방출·비MLB", "마이너 계약(4A)"])]
    print(f"\n=== {target_yr} 현실적 KBO 투수 영입 후보 Top 10 (FA·마이너 4A, 40인/고액 베테랑 제외) ===")
    print(real_p[["rank", "name_en", "hand_ko", "debut_age", "roster_tier", "pred_kbo_fip_minus",
                  "fb_velo_kmh", "arsenal_summary"]].head(10).to_string(index=False))
    real_b = cand_b[cand_b["roster_tier"].isin(["FA·방출·비MLB", "마이너 계약(4A)"])]
    print(f"\n=== {target_yr} 현실적 KBO 타자 영입 후보 Top 10 (FA·마이너 4A, 40인/고액 베테랑 제외) ===")
    print(real_b[["rank_us_ops_plus", "name_en", "hand_ko", "debut_age", "roster_tier", "pre_ops_plus",
                  "pred_kbo_k_pct", "pred_kbo_bb_pct"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
