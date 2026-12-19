"""
KBO 외국인 선수 스카우팅 & 리그 전환 대시보드 (Streamlit)

실행:
  streamlit run app.py
"""
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="KBO 외국인 스카우팅 · 리그 전환", page_icon="⚾", layout="wide")

ROOT = os.path.dirname(os.path.abspath(__file__))

TIER_ORDER = ["FA·방출·비MLB", "마이너 계약(4A)", "마이너 유망주(25세↓)", "MLB 40인 로스터"]
DEFAULT_TIERS = ["FA·방출·비MLB", "마이너 계약(4A)"]
TIER_COLORS = {
    "FA·방출·비MLB": "#16a34a",
    "마이너 계약(4A)": "#2563eb",
    "마이너 유망주(25세↓)": "#d97706",
    "MLB 40인 로스터": "#94a3b8",
}


@st.cache_data
def load_data():
    return {
        "cand_p": pd.read_csv(os.path.join(ROOT, "exports", "board_2026_pitchers.csv")),
        "cand_b": pd.read_csv(os.path.join(ROOT, "exports", "board_2026_batters.csv")),
        "ars_p": pd.read_csv(os.path.join(ROOT, "exports", "pitcher_arsenal_2026.csv")),
        "hist_p": pd.read_csv(os.path.join(ROOT, "exports", "historical_foreign_pitchers.csv")),
        "hist_b": pd.read_csv(os.path.join(ROOT, "exports", "historical_foreign_batters.csv")),
        "env_b": pd.read_csv(os.path.join(ROOT, "exports", "league_env_batting.csv")),
        "env_p": pd.read_csv(os.path.join(ROOT, "exports", "league_env_pitching.csv")),
        "val_m": pd.read_csv(os.path.join(ROOT, "results", "val_translation_summary.csv")),
        "val_s": pd.read_csv(os.path.join(ROOT, "results", "val_skill_translation.csv")),
    }


def _bullet_lines(text):
    parts = [p.strip() for p in str(text or "").split(" · ") if p.strip()]
    return "\n".join(f"- {p}" for p in parts) if parts else "-"


D = load_data()

st.title("⚾ MLB/AAA → KBO 외국인 선수 스카우팅 보드")
st.caption(
    "KBO 공식 기록실(2015~2025) · MLB Stats API(MLB·AAA·AA, 40인 로스터·계약 상태, 2025 AAA 구종·구속) · Baseball Savant 데이터 기반. "
    "모든 모델은 **시간 순서 검증(2019~2025 확장 윈도우 + 2023~2025 블라인드 홀드아웃)**을 통과한 지표만 전면에 싣고, "
    "검증에서 실패한 기능(중도 퇴출 분류·타자 OPS+ 단일 순위)은 제외했습니다."
)

tab1, tab2, tab3, tab4 = st.tabs([
    "🎯 2026 투수 영입 보드",
    "🏏 2026 타자 영입 보드",
    "📊 PCL·IL & KBO 리그 환경",
    "🔬 시간 순서 검증 근거",
])

# ------------------------------------------------------------------ Tab 1: 투수 보드
with tab1:
    df = D["cand_p"].copy()
    ars_all = D["ars_p"]
    st.subheader("2026 KBO 외국인 투수 후보 (2025 AAA 선발 8경기+ · 실시간 로스터·구종 반영)")
    st.caption(
        "순위 기준 = **2단계 스킬 분해 KBO 예상 FIP-** (홀드아웃 RMSE 17.2). 낮을수록 우수(100 = KBO 리그 평균). "
        "**기본값은 MLB 40인 로스터와 25세 이하 유망주를 제외**해 현실적인 KBO 영입 후보(FA·방출·4A 마이너)를 먼저 보여줍니다."
    )

    avail_tiers_p = [t for t in TIER_ORDER if t in set(df["roster_tier"])]
    default_tiers_p = [t for t in DEFAULT_TIERS if t in avail_tiers_p] or avail_tiers_p
    all_pitch_tags = sorted({
        tok.strip()
        for s in df["pitch_types"].dropna()
        for tok in str(s).split(",")
        if tok.strip()
    })

    r1c1, r1c2, r1c3, r1c4 = st.columns([2.2, 1.0, 1.3, 1.5])
    sel_tiers_p = r1c1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_p, default=default_tiers_p, key="p_tier")
    sel_hand_p = r1c2.multiselect("투구 손", sorted(df["hand_ko"].dropna().unique()), default=sorted(df["hand_ko"].dropna().unique()), key="p_hand")
    min_velo = r1c3.slider("최소 주력 직구 구속 (km/h)", 135.0, 156.0, 140.0, 0.5, key="p_velo")
    req_pitches = r1c4.multiselect("보유 구종 포함 (5%↑)", all_pitch_tags, default=[], key="p_pitch")

    c1, c2, c3, c4 = st.columns(4)
    max_age = c1.slider("최대 나이", 24, 34, 34, key="p_age")
    min_k = c2.slider("최소 예상 KBO K% (%)", 14.0, 28.0, 20.0, 0.5, key="p_k")
    max_bb = c3.slider("최대 예상 KBO BB% (%)", 6.0, 12.0, 9.5, 0.5, key="p_bb")
    arch_p = c4.multiselect("투수 유형", sorted(df["archetype"].unique()), default=sorted(df["archetype"].unique()), key="p_arch")

    mask = (
        df["roster_tier"].isin(sel_tiers_p)
        & df["hand_ko"].isin(sel_hand_p)
        & (df["fb_velo_kmh"].fillna(999.0) >= min_velo)
        & (df["debut_age"] <= max_age)
        & (df["pred_kbo_k_pct"] >= min_k)
        & (df["pred_kbo_bb_pct"] <= max_bb)
        & df["archetype"].isin(arch_p)
    )
    if req_pitches:
        mask = mask & df["pitch_types"].fillna("").apply(lambda s: all(p in s for p in req_pitches))
    f = df[mask].copy()

    n_fa = int((f["roster_tier"] == "FA·방출·비MLB").sum())
    n_4a = int((f["roster_tier"] == "마이너 계약(4A)").sum())
    st.write(f"조건 충족 후보 **{len(f)}명** / 전체 {len(df)}명 (FA·방출 {n_fa}명 · 마이너 4A {n_4a}명)")

    if len(f) > 0:
        top = f.head(15)
        fig = go.Figure()
        for tier_name in TIER_ORDER:
            sub = top[top["roster_tier"] == tier_name]
            if len(sub) == 0:
                continue
            fig.add_trace(go.Scatter(
                x=sub["pred_kbo_fip_minus"], y=sub["name_en"],
                mode="markers",
                marker=dict(size=10, color=TIER_COLORS.get(tier_name, "#1d4ed8")),
                error_x=dict(
                    type="data", symmetric=False,
                    array=sub["fip_minus_hi90"] - sub["pred_kbo_fip_minus"],
                    arrayminus=sub["pred_kbo_fip_minus"] - sub["fip_minus_lo90"],
                    color="rgba(148,163,184,0.65)", thickness=2,
                ),
                customdata=sub[["hand_ko", "fb_velo_kmh", "arsenal_summary", "current_org"]].to_numpy(),
                hovertemplate=(
                    "<b>%{y}</b> (%{customdata[0]})<br>"
                    "예상 KBO FIP-: %{x:.1f}<br>"
                    "직구 평균: %{customdata[1]:.1f} km/h<br>"
                    "구종: %{customdata[2]}<br>"
                    "소속: %{customdata[3]}<extra>" + tier_name + "</extra>"
                ),
                name=tier_name,
            ))
        fig.add_vline(x=100, line_dash="dash", line_color="#64748b", annotation_text="KBO 평균(100)")
        fig.update_layout(
            height=430,
            yaxis=dict(categoryorder="array", categoryarray=top["name_en"].tolist()[::-1]),
            xaxis_title="예상 KBO FIP- (낮을수록 우수, 90% 구간)",
            margin=dict(l=10, r=20, t=20, b=30),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        )
        st.plotly_chart(fig, width="stretch")

        show_cols = [
            "rank", "name_en", "hand_ko", "debut_age", "roster_tier", "current_org",
            "pred_kbo_fip_minus", "fip_minus_lo90", "fip_minus_hi90",
            "fb_velo_kmh", "arsenal_summary", "pred_kbo_k_pct", "pred_kbo_bb_pct",
            "scouting_cons", "improvement_plan", "kbo_comps",
        ]
        st.dataframe(f[show_cols].rename(columns={
            "rank": "전체순위", "name_en": "선수", "hand_ko": "투구", "debut_age": "나이",
            "roster_tier": "로스터 상태", "current_org": "현 소속",
            "pred_kbo_fip_minus": "예상 FIP-", "fip_minus_lo90": "하한(90%)", "fip_minus_hi90": "상한(90%)",
            "fb_velo_kmh": "직구(km/h)", "arsenal_summary": "주요 구종(구사율·구속)",
            "pred_kbo_k_pct": "예상 K%", "pred_kbo_bb_pct": "예상 BB%",
            "scouting_cons": "단점 · 리스크", "improvement_plan": "보완 포인트",
            "kbo_comps": "과거 유사 KBO 외인 Top 3",
        }), hide_index=True, width="stretch")

        st.markdown("---")
        sel_p = st.selectbox("🔎 투수 상세 스카우팅 리포트 보기", f["name_en"].tolist(), key="p_sel")
        row = f[f["name_en"] == sel_p].iloc[0]
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("예상 KBO FIP-", f"{row['pred_kbo_fip_minus']:.1f}", f"90% [{row['fip_minus_lo90']:.0f}~{row['fip_minus_hi90']:.0f}]")
        m2.metric("예상 KBO K%", f"{row['pred_kbo_k_pct']:.1f}%", f"90% [{row['k_pct_lo90']:.1f}~{row['k_pct_hi90']:.1f}%]")
        m3.metric("예상 KBO BB%", f"{row['pred_kbo_bb_pct']:.1f}%", f"90% [{row['bb_pct_lo90']:.1f}~{row['bb_pct_hi90']:.1f}%]")
        velo_main = f"{row['fb_velo_kmh']:.1f} km/h" if pd.notna(row["fb_velo_kmh"]) else "-"
        velo_sub = f"{row['primary_fb_type']} {row['fb_velo_mph']:.1f} mph · {row['hand_ko']}" if pd.notna(row["fb_velo_mph"]) else str(row["hand_ko"])
        m4.metric("주력 직구 평균", velo_main, velo_sub)
        m5.metric("계약·영입 현실성", str(row["roster_tier"]), str(row["kbo_feasibility"]))

        left, right = st.columns([1.15, 1.35])
        with left:
            sub_ars = ars_all[ars_all["mlbam_id"] == int(row["mlbam_id"])].sort_values("usage_pct", ascending=True)
            if len(sub_ars) > 0:
                lvl = sub_ars["arsenal_level"].iloc[0]
                labels = [
                    f"{r['usage_pct']:.1f}% · {r['avg_speed_kmh']:.1f}km/h ({r['avg_speed_mph']:.1f}mph)"
                    if pd.notna(r["avg_speed_kmh"]) else f"{r['usage_pct']:.1f}%"
                    for _, r in sub_ars.iterrows()
                ]
                fig_a = go.Figure(go.Bar(
                    x=sub_ars["usage_pct"], y=sub_ars["pitch_name_ko"],
                    orientation="h", marker_color="#2563eb",
                    text=labels, textposition="outside",
                ))
                fig_a.update_layout(
                    title=f"2025 {lvl} 구종 레퍼토리 ({int(sub_ars['total_pitches'].iloc[0]):,}구)",
                    xaxis_title="구사율 (%)",
                    xaxis=dict(range=[0, max(float(sub_ars["usage_pct"].max()) * 1.48, 35)]),
                    height=310, margin=dict(l=10, r=20, t=40, b=30),
                )
                st.plotly_chart(fig_a, width="stretch")
            else:
                st.info("구종 상세 기록이 없습니다.")
            tx_line = f"{row['last_tx_date']} · {row['last_tx_desc']}" if str(row["last_tx_desc"]).strip() else "최근 기록 없음"
            st.caption(f"**현 소속**: {row['current_org']}  \n**최근 이동**: {tx_line}  \n**미국 환경**: PCL {row['pcl_share']*100:.0f}% · MLB {row['mlb_share']*100:.0f}% · 원시 ERA {row['pre_era_raw']:.2f}")

        with right:
            st.success(f"**✅ 강점**\n{_bullet_lines(row['scouting_pros'])}")
            st.warning(f"**⚠️ 단점 · 리스크**\n{_bullet_lines(row['scouting_cons'])}")
            st.info(f"**🔧 보완 포인트 (코칭 · KBO 적응)**\n{_bullet_lines(row['improvement_plan'])}")
            st.caption(f"**과거 유사 KBO 외국인 투수 (입단 전 프로파일 기준)**: {row['kbo_comps']}")
    else:
        st.info("조건을 만족하는 투수 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 2: 타자 보드
with tab2:
    dfb = D["cand_b"].copy()
    st.subheader("2026 KBO 외국인 타자 후보 (2025 AAA 180타석+ · 실시간 로스터 반영)")
    st.warning(
        "**검증 결과에 따른 표시 원칙**: 외국인 타자는 KBO 구단이 이미 상위 타자만 선별해 영입하는 **선발 편향(range restriction)** 때문에 "
        "종합 `OPS+` 자체는 기준선을 넘지 못했습니다(확장 RMSE 28.5). 반면 **삼진율(`r = +0.604`)과 볼넷률(`r = +0.312`)**은 강하게 이어지므로, "
        "단일 OPS+ 순위 대신 **검증된 선구안·컨택 전환 + PCL 보정 미국 OPS+ + 계약 현실성** 중심으로 후보를 탐색합니다."
    )

    avail_tiers_b = [t for t in TIER_ORDER if t in set(dfb["roster_tier"])]
    default_tiers_b = [t for t in DEFAULT_TIERS if t in avail_tiers_b] or avail_tiers_b

    b1c1, b1c2, b1c3 = st.columns([2.2, 1.2, 1.8])
    sel_tiers_b = b1c1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_b, default=default_tiers_b, key="b_tier")
    sel_hand_b = b1c2.multiselect("타석", sorted(dfb["hand_ko"].dropna().unique()), default=sorted(dfb["hand_ko"].dropna().unique()), key="b_hand")
    sel_arch_b = b1c3.multiselect("타자 유형", sorted(dfb["archetype"].unique()), default=sorted(dfb["archetype"].unique()), key="b_arch")

    c1, c2, c3, c4 = st.columns(4)
    b_age = c1.slider("최대 나이", 24, 34, 34, key="b_age")
    b_max_k = c2.slider("최대 예상 KBO K% (%)", 14.0, 32.0, 23.0, 0.5, key="b_k")
    b_min_bb = c3.slider("최소 예상 KBO BB% (%)", 5.0, 14.0, 8.5, 0.5, key="b_bb")
    b_min_ops = c4.slider("최소 미국 PCL보정 OPS+", 55, 140, 105, 5, key="b_ops")

    fb = dfb[
        dfb["roster_tier"].isin(sel_tiers_b)
        & dfb["hand_ko"].isin(sel_hand_b)
        & dfb["archetype"].isin(sel_arch_b)
        & (dfb["debut_age"] <= b_age)
        & (dfb["pred_kbo_k_pct"] <= b_max_k)
        & (dfb["pred_kbo_bb_pct"] >= b_min_bb)
        & (dfb["pre_ops_plus"] >= b_min_ops)
    ].copy()

    nb_fa = int((fb["roster_tier"] == "FA·방출·비MLB").sum())
    nb_4a = int((fb["roster_tier"] == "마이너 계약(4A)").sum())
    st.write(f"조건 충족 후보 **{len(fb)}명** / 전체 {len(dfb)}명 (FA·방출 {nb_fa}명 · 마이너 4A {nb_4a}명)")

    if len(fb) > 0:
        fig_b = px.scatter(
            fb.head(60), x="pred_kbo_k_pct", y="pred_kbo_bb_pct",
            size="pre_ops_plus", color="roster_tier", color_discrete_map=TIER_COLORS,
            hover_name="name_en",
            hover_data=["hand_ko", "debut_age", "pre_ops_plus", "pre_ops_raw", "pcl_share", "current_org", "archetype"],
            labels={
                "pred_kbo_k_pct": "예상 KBO K% (낮을수록 컨택 우수)",
                "pred_kbo_bb_pct": "예상 KBO BB% (높을수록 출루 우수)",
                "roster_tier": "로스터 상태",
            },
        )
        fig_b.update_layout(height=400, margin=dict(l=10, r=20, t=20, b=30))
        st.plotly_chart(fig_b, width="stretch")

        show_b = [
            "rank_us_ops_plus", "name_en", "hand_ko", "debut_age", "roster_tier", "current_org",
            "pre_ops_plus", "pre_ops_raw", "pcl_share",
            "pred_kbo_k_pct", "pred_kbo_bb_pct", "pred_kbo_iso",
            "scouting_cons", "improvement_plan", "kbo_comps",
        ]
        st.dataframe(fb[show_b].rename(columns={
            "rank_us_ops_plus": "전체OPS+순", "name_en": "선수", "hand_ko": "타석", "debut_age": "나이",
            "roster_tier": "로스터 상태", "current_org": "현 소속",
            "pre_ops_plus": "미국보정OPS+", "pre_ops_raw": "미국원시OPS", "pcl_share": "PCL비중",
            "pred_kbo_k_pct": "예상 K%", "pred_kbo_bb_pct": "예상 BB%", "pred_kbo_iso": "예상 ISO",
            "scouting_cons": "단점 · 리스크", "improvement_plan": "보완 포인트",
            "kbo_comps": "과거 유사 KBO 외인 Top 3",
        }), hide_index=True, width="stretch")

        st.markdown("---")
        sel_b = st.selectbox("🔎 타자 상세 스카우팅 리포트 보기", fb["name_en"].tolist(), key="b_sel")
        rb = fb[fb["name_en"] == sel_b].iloc[0]
        bm1, bm2, bm3, bm4, bm5 = st.columns(5)
        bm1.metric("미국 PCL보정 OPS+", f"{rb['pre_ops_plus']:.1f}", f"원시 OPS {rb['pre_ops_raw']:.3f} · PCL {rb['pcl_share']*100:.0f}%")
        bm2.metric("예상 KBO K%", f"{rb['pred_kbo_k_pct']:.1f}%", f"90% [{rb['k_pct_lo90']:.1f}~{rb['k_pct_hi90']:.1f}%]")
        bm3.metric("예상 KBO BB%", f"{rb['pred_kbo_bb_pct']:.1f}%", f"90% [{rb['bb_pct_lo90']:.1f}~{rb['bb_pct_hi90']:.1f}%]")
        bm4.metric("예상 KBO ISO / 유형", f"{rb['pred_kbo_iso']:.3f}", f"{rb['hand_ko']} · {rb['archetype']}")
        bm5.metric("계약·영입 현실성", str(rb["roster_tier"]), str(rb["kbo_feasibility"]))

        bc1, bc2 = st.columns(2)
        with bc1:
            st.success(f"**✅ 강점**\n{_bullet_lines(rb['scouting_pros'])}")
            st.warning(f"**⚠️ 단점 · 리스크**\n{_bullet_lines(rb['scouting_cons'])}")
        with bc2:
            st.info(f"**🔧 보완 포인트 (코칭 · KBO 적응)**\n{_bullet_lines(rb['improvement_plan'])}")
            tx_b = f"{rb['last_tx_date']} · {rb['last_tx_desc']}" if str(rb["last_tx_desc"]).strip() else "최근 기록 없음"
            st.caption(f"**현 소속**: {rb['current_org']}  \n**최근 이동**: {tx_b}  \n**과거 유사 KBO 외국인 타자**: {rb['kbo_comps']}")
    else:
        st.info("조건을 만족하는 타자 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 3: 리그 환경
with tab3:
    st.subheader("연도별 리그 득점·투구 환경 (SQL `01_league_env.sql` 결과)")
    l1, l2 = st.columns(2)
    with l1:
        eb = D["env_b"][D["env_b"]["league_group"].isin(["KBO", "MLB", "PCL", "IL", "AA"]) & (D["env_b"]["season"] >= 2015)]
        fig_eb = px.line(eb, x="season", y="lg_ops", color="league_group", markers=True,
                         title="리그별 연도 평균 OPS (PCL vs IL 격차 · KBO 공인구 변화)",
                         labels={"season": "시즌", "lg_ops": "리그 평균 OPS", "league_group": "리그"})
        st.plotly_chart(fig_eb, width="stretch")
    with l2:
        ep = D["env_p"][D["env_p"]["league_group"].isin(["KBO", "MLB", "PCL", "IL", "AA"]) & (D["env_p"]["season"] >= 2015)]
        fig_ep = px.line(ep, x="season", y="lg_era", color="league_group", markers=True,
                         title="리그별 연도 평균 ERA (PCL 투수 고전 환경)",
                         labels={"season": "시즌", "lg_era": "리그 평균 ERA", "league_group": "리그"})
        st.plotly_chart(fig_ep, width="stretch")
    st.caption("PCL(태평양 연안 리그)의 최근 4년 평균 OPS는 0.806으로 인터내셔널 리그(0.765)보다 +41포인트 높습니다. 원시 ERA·OPS로 비교하면 PCL 타자는 과대평가되고 PCL 투수는 과소평가됩니다.")

# ------------------------------------------------------------------ Tab 4: 검증 근거
with tab4:
    st.subheader("시간 순서 검증 결과 (2019~2025 확장 윈도우 + 2023~2025 블라인드 홀드아웃)")
    vs = D["val_s"].copy()
    vs["label"] = vs["role"].map({"B": "타자", "P": "투수"}) + " " + vs["target"]
    fig_sk = px.bar(
        vs, x="label", y="r",
        error_y=vs["r_hi"] - vs["r"], error_y_minus=vs["r"] - vs["r_lo"],
        color="role", title="스킬 지표별 미국 → KBO 전환 상관 (95% 부트스트랩 구간)",
        labels={"label": "지표", "r": "예측-실제 상관계수 (r)"},
    )
    fig_sk.add_hline(y=0, line_color="#64748b")
    st.plotly_chart(fig_sk, width="stretch")

    st.markdown("#### 모델 비교 요약 (`results/val_translation_summary.csv`)")
    st.dataframe(D["val_m"][["window", "target", "model", "n", "rmse", "r", "r_lo", "r_hi", "cov90", "width90"]].round(3),
                 hide_index=True, width="stretch")
    st.markdown(
        """
        **검증에서 기각한 가설 3가지**
        1. **중도 퇴출/저볼륨 위험 분류**: 타자 AUC `0.450`, 투수 AUC `0.376` → 부상·단기 적응·구단 인내심은 입단 전 박스스코어로 예측 불가해 제외.
        2. **부분 MLB Statcast 추가 (`M4`)**: 4A 경계선 선수는 MLB 표본이 없거나 작아 오차가 개선되지 않음 → 기본 모델에서 제외.
        3. **타자 종합 `OPS+` 단일 순위**: 구단 선발 편향 때문에 기준선(RMSE 28.5)을 넘지 못함 → 검증된 **삼진율(`r = 0.604`)·볼넷률(`r = 0.312`)** 중심으로 재설계.
        """
    )
