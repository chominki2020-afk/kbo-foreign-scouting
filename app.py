"""
KBO 외국인 선수 스카우팅 & 리그 전환 대시보드 (Streamlit)

실행:
  streamlit run app.py
"""
import html
import os

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="KBO 외국인 스카우팅 · 리그 전환",
    page_icon="⚾",
    layout="wide",
    initial_sidebar_state="collapsed",
)

ROOT = os.path.dirname(os.path.abspath(__file__))

TIER_ORDER = ["FA·방출·비MLB", "마이너 계약(4A)", "마이너 유망주(25세↓)", "MLB 40인 로스터"]
DEFAULT_TIERS = ["FA·방출·비MLB", "마이너 계약(4A)"]
TIER_COLORS = {
    "FA·방출·비MLB": "#16a34a",
    "마이너 계약(4A)": "#2563eb",
    "마이너 유망주(25세↓)": "#d97706",
    "MLB 40인 로스터": "#64748b",
}
TIER_BADGE = {
    "FA·방출·비MLB": ("#DCFCE7", "#166534"),
    "마이너 계약(4A)": ("#DBEAFE", "#1E40AF"),
    "마이너 유망주(25세↓)": ("#FEF3C7", "#92400E"),
    "MLB 40인 로스터": ("#F1F5F9", "#475569"),
}

CUSTOM_CSS = """
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard/dist/web/static/pretendard.css');

html, body, [class*="css"] {
    font-family: 'Pretendard', 'Noto Sans KR', 'Malgun Gothic', -apple-system, BlinkMacSystemFont, sans-serif;
}
.block-container {
    padding-top: 1.5rem;
    padding-bottom: 2.5rem;
    max-width: 1360px;
}

/* Hero banner */
.hero-banner {
    background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
    color: #FFFFFF;
    padding: 1.45rem 1.8rem;
    border-radius: 16px;
    margin-bottom: 1.15rem;
    box-shadow: 0 4px 14px rgba(15, 23, 42, 0.12);
}
.hero-banner h1 {
    margin: 0 0 0.35rem 0;
    font-size: 1.65rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #FFFFFF;
}
.hero-banner p {
    margin: 0 0 0.85rem 0;
    font-size: 0.93rem;
    line-height: 1.55;
    color: #CBD5E1;
}
.hero-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem;
}
.hero-chip {
    background: rgba(255, 255, 255, 0.13);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #F8FAFC;
    padding: 0.25rem 0.7rem;
    border-radius: 999px;
    font-size: 0.79rem;
    font-weight: 600;
}

/* Metric cards */
div[data-testid="stMetric"] {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 13px 16px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
div[data-testid="stMetricLabel"] {
    font-size: 0.80rem !important;
    font-weight: 600 !important;
    color: #475569 !important;
}
div[data-testid="stMetricValue"] {
    font-size: 1.50rem !important;
    font-weight: 800 !important;
    color: #0F172A !important;
}

/* Tabs */
button[data-baseweb="tab"] {
    font-weight: 700 !important;
    font-size: 0.94rem !important;
    padding: 0.6rem 1.15rem !important;
}

/* Player detail header & scouting cards */
.player-card-head {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 1rem 1.25rem;
    margin: 0.4rem 0 0.9rem 0;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.6rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
}
.player-card-name {
    font-size: 1.32rem;
    font-weight: 800;
    color: #0F172A;
    margin-right: 0.5rem;
}
.player-card-meta {
    font-size: 0.88rem;
    color: #475569;
    margin-top: 0.2rem;
}
.tier-badge {
    display: inline-block;
    padding: 0.3rem 0.75rem;
    border-radius: 999px;
    font-size: 0.82rem;
    font-weight: 700;
}
.scout-box {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-left-width: 5px;
    border-radius: 12px;
    padding: 0.85rem 1.05rem;
    margin-bottom: 0.65rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.scout-box-title {
    font-size: 0.88rem;
    font-weight: 800;
    margin-bottom: 0.4rem;
}
.scout-box ul {
    margin: 0;
    padding-left: 1.15rem;
    font-size: 0.90rem;
    line-height: 1.55;
    color: #1E293B;
}
.scout-box li {
    margin-bottom: 0.2rem;
}
.scout-pro { border-left-color: #16A34A; }
.scout-pro .scout-box-title { color: #166534; }
.scout-con { border-left-color: #D97706; }
.scout-con .scout-box-title { color: #92400E; }
.scout-tip { border-left-color: #2563EB; }
.scout-tip .scout-box-title { color: #1E40AF; }

.meta-strip {
    background: #F1F5F9;
    border-radius: 10px;
    padding: 0.75rem 1rem;
    font-size: 0.84rem;
    line-height: 1.6;
    color: #334155;
}
.section-note {
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 10px;
    padding: 0.75rem 1rem;
    font-size: 0.88rem;
    line-height: 1.55;
    color: #1E3A8A;
    margin-bottom: 0.9rem;
}
.warn-note {
    background: #FFFBEB;
    border: 1px solid #FDE68A;
    border-radius: 10px;
    padding: 0.75rem 1rem;
    font-size: 0.88rem;
    line-height: 1.55;
    color: #78350F;
    margin-bottom: 0.9rem;
}
</style>
"""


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


def _scout_box_html(cls_name, title, text):
    items = [html.escape(p.strip()) for p in str(text or "").split(" · ") if p.strip()]
    lis = "".join(f"<li>{it}</li>" for it in items) if items else "<li>-</li>"
    return (
        f'<div class="scout-box {cls_name}">'
        f'<div class="scout-box-title">{html.escape(title)}</div>'
        f'<ul>{lis}</ul></div>'
    )


def _player_header_html(name, meta_line, tier, feasibility):
    bg, fg = TIER_BADGE.get(str(tier), ("#F1F5F9", "#334155"))
    return (
        f'<div class="player-card-head">'
        f'<div><span class="player-card-name">{html.escape(str(name))}</span>'
        f'<div class="player-card-meta">{html.escape(meta_line)}</div></div>'
        f'<span class="tier-badge" style="background:{bg};color:{fg};">'
        f'{html.escape(str(tier))} · {html.escape(str(feasibility))}</span>'
        f'</div>'
    )


def _style_plotly(fig, height=400):
    fig.update_layout(
        height=height,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Pretendard, Noto Sans KR, sans-serif", color="#0F172A", size=12),
        margin=dict(l=14, r=22, t=36, b=34),
    )
    fig.update_xaxes(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#F1F5F9", zerolinecolor="#CBD5E1")
    return fig


st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
D = load_data()

st.markdown(
    """
    <div class="hero-banner">
      <h1>⚾ KBO Foreign Scouting — MLB/AAA → KBO 외국인 영입 보드</h1>
      <p>KBO 공식 기록실(2015~2025) · MLB Stats API(MLB·AAA·AA, 실시간 40인 로스터 · 2025 AAA 구종) · Baseball Savant를 SQL과 경험적 베이즈로 통합했습니다. 시간 순서 검증을 통과한 지표만 전면에 싣고, 검증 실패 가설은 제외했습니다.</p>
      <div class="hero-chips">
        <span class="hero-chip">투수 2단계 FIP- 홀드아웃 RMSE 17.2 (90% 구간 92%)</span>
        <span class="hero-chip">타자 K% 전환 r = +0.604 · BB% r = +0.312</span>
        <span class="hero-chip">실시간 MLB 40인 로스터 필터 · 투수 구종 100% 확보</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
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

    st.markdown(
        '<div class="section-note">'
        '<b>선발 8경기+ 후보 144명</b> 중 기본값으로 <b>MLB 40인 로스터와 25세 이하 유망주를 제외</b>해 '
        '현실적인 KBO 영입 후보(FA·방출·4A 마이너)를 우선 표시합니다. '
        '순위 기준은 2단계 스킬 분해 <b>예상 KBO FIP-</b>(낮을수록 우수, 100 = KBO 평균)입니다.'
        '</div>',
        unsafe_allow_html=True,
    )

    avail_tiers_p = [t for t in TIER_ORDER if t in set(df["roster_tier"])]
    default_tiers_p = [t for t in DEFAULT_TIERS if t in avail_tiers_p] or avail_tiers_p
    all_pitch_tags = sorted({
        tok.strip()
        for s in df["pitch_types"].dropna()
        for tok in str(s).split(",")
        if tok.strip()
    })

    # 핵심 필터 3개만 전면 배치
    f1, f2, f3 = st.columns([2.4, 1.0, 1.3])
    sel_tiers_p = f1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_p, default=default_tiers_p, key="p_tier")
    sel_hand_p = f2.multiselect("투구 손", sorted(df["hand_ko"].dropna().unique()), default=sorted(df["hand_ko"].dropna().unique()), key="p_hand")
    min_velo = f3.slider("최소 주력 직구 구속 (km/h)", 135.0, 156.0, 140.0, 0.5, key="p_velo")

    with st.expander("⚙️ 세부 조건 필터 (나이 · 예상 K% / BB% · 보유 구종 · 유형)", expanded=False):
        c1, c2, c3 = st.columns(3)
        max_age = c1.slider("최대 나이", 24, 34, 34, key="p_age")
        min_k = c2.slider("최소 예상 KBO K% (%)", 14.0, 28.0, 20.0, 0.5, key="p_k")
        max_bb = c3.slider("최대 예상 KBO BB% (%)", 6.0, 12.0, 9.5, 0.5, key="p_bb")
        c4, c5 = st.columns(2)
        req_pitches = c4.multiselect("보유 구종 포함 (5%↑)", all_pitch_tags, default=[], key="p_pitch")
        arch_p = c5.multiselect("투수 유형", sorted(df["archetype"].unique()), default=sorted(df["archetype"].unique()), key="p_arch")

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
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("조건 충족 후보", f"{len(f)}명", f"전체 {len(df)}명 중")
    k2.metric("FA·방출 (즉시 협상)", f"{n_fa}명")
    k3.metric("마이너 4A (협의 가능)", f"{n_4a}명")
    k4.metric("평균 예상 KBO FIP-", f"{f['pred_kbo_fip_minus'].mean():.1f}" if len(f) else "-", "낮을수록 우수 (100=평균)")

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
                marker=dict(size=10, color=TIER_COLORS.get(tier_name, "#1d4ed8"), line=dict(width=1.5, color="#FFFFFF")),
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
            title="상위 15명 예상 KBO FIP- [90% 구간]",
            yaxis=dict(categoryorder="array", categoryarray=top["name_en"].tolist()[::-1]),
            xaxis_title="예상 KBO FIP- (낮을수록 우수)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(_style_plotly(fig, height=430), width="stretch")

        # 스캔용 핵심 10컬럼 표 (긴 단점/보완 문장은 아래 상세 카드에서 쾌적하게 표시)
        tbl_p = f.copy()
        tbl_p["fip_range"] = [
            f"{p:.1f}  [{lo:.0f}~{hi:.0f}]"
            for p, lo, hi in zip(tbl_p["pred_kbo_fip_minus"], tbl_p["fip_minus_lo90"], tbl_p["fip_minus_hi90"])
        ]
        show_cols = [
            "rank", "name_en", "hand_ko", "debut_age", "roster_tier",
            "fip_range", "fb_velo_kmh", "pred_kbo_k_pct", "pred_kbo_bb_pct",
            "arsenal_summary", "current_org",
        ]
        st.dataframe(
            tbl_p[show_cols].rename(columns={
                "rank": "순위", "name_en": "선수", "hand_ko": "투구", "debut_age": "나이",
                "roster_tier": "로스터 상태", "fip_range": "예상 FIP- [90%]",
                "fb_velo_kmh": "직구(km/h)", "pred_kbo_k_pct": "예상 K%",
                "pred_kbo_bb_pct": "예상 BB%", "arsenal_summary": "주요 구종(구사율·구속)",
                "current_org": "현 소속",
            }),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "직구(km/h)": st.column_config.NumberColumn(format="%.1f"),
                "예상 K%": st.column_config.NumberColumn(format="%.1f%%"),
                "예상 BB%": st.column_config.NumberColumn(format="%.1f%%"),
            },
        )
        st.download_button(
            "📥 필터링된 투수 전체 스카우팅 보드 CSV 다운로드 (강점·단점·보완 포함)",
            data=f.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2026_pitchers_filtered.csv",
            mime="text/csv",
            key="dl_p",
        )

        st.markdown("### 🔎 투수 상세 스카우팅 리포트")
        sel_p = st.selectbox("상세 리포트를 볼 투수 선택", f["name_en"].tolist(), key="p_sel", label_visibility="collapsed")
        row = f[f["name_en"] == sel_p].iloc[0]
        age_str = f"{int(round(row['debut_age']))}세" if pd.notna(row["debut_age"]) else "-"
        meta_p = f"{row['hand_ko']} · {age_str} · {row['archetype']} · 현 소속: {row['current_org']}"
        st.markdown(_player_header_html(row["name_en"], meta_p, row["roster_tier"], row["kbo_feasibility"]), unsafe_allow_html=True)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("예상 KBO FIP-", f"{row['pred_kbo_fip_minus']:.1f}", f"90% [{row['fip_minus_lo90']:.0f}~{row['fip_minus_hi90']:.0f}]")
        m2.metric("예상 KBO K%", f"{row['pred_kbo_k_pct']:.1f}%", f"90% [{row['k_pct_lo90']:.1f}~{row['k_pct_hi90']:.1f}%]")
        m3.metric("예상 KBO BB%", f"{row['pred_kbo_bb_pct']:.1f}%", f"90% [{row['bb_pct_lo90']:.1f}~{row['bb_pct_hi90']:.1f}%]")
        velo_main = f"{row['fb_velo_kmh']:.1f} km/h" if pd.notna(row["fb_velo_kmh"]) else "-"
        velo_sub = f"{row['primary_fb_type']} {row['fb_velo_mph']:.1f} mph" if pd.notna(row["fb_velo_mph"]) else "-"
        m4.metric("주력 직구 평균", velo_main, velo_sub)

        left, right = st.columns([1.05, 1.35], gap="large")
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
                    orientation="h", marker_color="#1D4ED8",
                    text=labels, textposition="outside",
                ))
                fig_a.update_layout(
                    title=f"2025 {lvl} 구종 레퍼토리 ({int(sub_ars['total_pitches'].iloc[0]):,}구)",
                    xaxis_title="구사율 (%)",
                    xaxis=dict(range=[0, max(float(sub_ars["usage_pct"].max()) * 1.52, 38)]),
                )
                st.plotly_chart(_style_plotly(fig_a, height=315), width="stretch")
            else:
                st.info("구종 상세 기록이 없습니다.")

            tx_line = f"{row['last_tx_date']} · {row['last_tx_desc']}" if str(row["last_tx_desc"]).strip() else "최근 이동 기록 없음"
            st.markdown(
                f'<div class="meta-strip">'
                f'<b>미국 환경</b>: PCL {row["pcl_share"]*100:.0f}% · MLB {row["mlb_share"]*100:.0f}% · 원시 ERA {row["pre_era_raw"]:.2f} (미국 FIP- {row["pre_fip_minus"]:.0f})<br/>'
                f'<b>최근 이동</b>: {html.escape(tx_line)}<br/>'
                f'<b>과거 유사 KBO 외인 Top 3</b>: {html.escape(str(row["kbo_comps"]))}'
                f'</div>',
                unsafe_allow_html=True,
            )

        with right:
            st.markdown(
                _scout_box_html("scout-pro", "✅ 강점", row["scouting_pros"])
                + _scout_box_html("scout-con", "⚠️ 단점 · 리스크", row["scouting_cons"])
                + _scout_box_html("scout-tip", "🔧 보완 포인트 (코칭 · KBO 적응)", row["improvement_plan"]),
                unsafe_allow_html=True,
            )
    else:
        st.info("조건을 만족하는 투수 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 2: 타자 보드
with tab2:
    dfb = D["cand_b"].copy()
    st.markdown(
        '<div class="warn-note">'
        '<b>검증 원칙에 따른 표시 기준</b>: 외국인 타자는 구단 선발 편향(range restriction) 때문에 종합 <code>OPS+</code> 예측이 기준선(RMSE 28.5)을 넘지 못했습니다. '
        '대신 강하게 검증된 <b>삼진율(r = +0.604) · 볼넷률(r = +0.312) 전환 + PCL 보정 미국 OPS+ + 계약 현실성</b>으로 후보를 탐색합니다.'
        '</div>',
        unsafe_allow_html=True,
    )

    avail_tiers_b = [t for t in TIER_ORDER if t in set(dfb["roster_tier"])]
    default_tiers_b = [t for t in DEFAULT_TIERS if t in avail_tiers_b] or avail_tiers_b

    b1, b2, b3 = st.columns([2.4, 1.0, 1.3])
    sel_tiers_b = b1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_b, default=default_tiers_b, key="b_tier")
    sel_hand_b = b2.multiselect("타석", sorted(dfb["hand_ko"].dropna().unique()), default=sorted(dfb["hand_ko"].dropna().unique()), key="b_hand")
    b_min_ops = b3.slider("최소 미국 PCL보정 OPS+", 55, 140, 105, 5, key="b_ops")

    with st.expander("⚙️ 세부 조건 필터 (나이 · 예상 K% / BB% · 타자 유형)", expanded=False):
        c1, c2, c3, c4 = st.columns(4)
        b_age = c1.slider("최대 나이", 24, 34, 34, key="b_age")
        b_max_k = c2.slider("최대 예상 KBO K% (%)", 14.0, 32.0, 23.0, 0.5, key="b_k")
        b_min_bb = c3.slider("최소 예상 KBO BB% (%)", 5.0, 14.0, 8.5, 0.5, key="b_bb")
        sel_arch_b = c4.multiselect("타자 유형", sorted(dfb["archetype"].unique()), default=sorted(dfb["archetype"].unique()), key="b_arch")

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
    bk1, bk2, bk3, bk4 = st.columns(4)
    bk1.metric("조건 충족 후보", f"{len(fb)}명", f"전체 {len(dfb)}명 중")
    bk2.metric("FA·방출 (즉시 협상)", f"{nb_fa}명")
    bk3.metric("마이너 4A (협의 가능)", f"{nb_4a}명")
    bk4.metric("평균 예상 KBO K%", f"{fb['pred_kbo_k_pct'].mean():.1f}%" if len(fb) else "-", "낮을수록 컨택 우수")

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
            title="상위 60명 선구안·컨택 분포 (원 크기 = 미국 PCL 보정 OPS+)",
        )
        fig_b.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
        st.plotly_chart(_style_plotly(fig_b, height=400), width="stretch")

        tbl_b = fb.copy()
        tbl_b["pcl_pct"] = (tbl_b["pcl_share"] * 100).round(0)
        show_b = [
            "rank_us_ops_plus", "name_en", "hand_ko", "debut_age", "roster_tier",
            "pre_ops_plus", "pre_ops_raw", "pcl_pct",
            "pred_kbo_k_pct", "pred_kbo_bb_pct", "pred_kbo_iso", "archetype", "current_org",
        ]
        st.dataframe(
            tbl_b[show_b].rename(columns={
                "rank_us_ops_plus": "순위", "name_en": "선수", "hand_ko": "타석", "debut_age": "나이",
                "roster_tier": "로스터 상태", "pre_ops_plus": "보정OPS+", "pre_ops_raw": "원시OPS",
                "pcl_pct": "PCL%", "pred_kbo_k_pct": "예상 K%", "pred_kbo_bb_pct": "예상 BB%",
                "pred_kbo_iso": "예상 ISO", "archetype": "유형", "current_org": "현 소속",
            }),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "보정OPS+": st.column_config.NumberColumn(format="%.1f"),
                "원시OPS": st.column_config.NumberColumn(format="%.3f"),
                "PCL%": st.column_config.NumberColumn(format="%.0f%%"),
                "예상 K%": st.column_config.NumberColumn(format="%.1f%%"),
                "예상 BB%": st.column_config.NumberColumn(format="%.1f%%"),
                "예상 ISO": st.column_config.NumberColumn(format="%.3f"),
            },
        )
        st.download_button(
            "📥 필터링된 타자 전체 스카우팅 보드 CSV 다운로드 (강점·단점·보완 포함)",
            data=fb.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2026_batters_filtered.csv",
            mime="text/csv",
            key="dl_b",
        )

        st.markdown("### 🔎 타자 상세 스카우팅 리포트")
        sel_b = st.selectbox("상세 리포트를 볼 타자 선택", fb["name_en"].tolist(), key="b_sel", label_visibility="collapsed")
        rb = fb[fb["name_en"] == sel_b].iloc[0]
        b_age_str = f"{int(round(rb['debut_age']))}세" if pd.notna(rb["debut_age"]) else "-"
        meta_b = f"{rb['hand_ko']} · {b_age_str} · {rb['archetype']} · 현 소속: {rb['current_org']}"
        st.markdown(_player_header_html(rb["name_en"], meta_b, rb["roster_tier"], rb["kbo_feasibility"]), unsafe_allow_html=True)

        bm1, bm2, bm3, bm4 = st.columns(4)
        bm1.metric("미국 PCL보정 OPS+", f"{rb['pre_ops_plus']:.1f}", f"원시 OPS {rb['pre_ops_raw']:.3f} · PCL {rb['pcl_share']*100:.0f}%")
        bm2.metric("예상 KBO K%", f"{rb['pred_kbo_k_pct']:.1f}%", f"90% [{rb['k_pct_lo90']:.1f}~{rb['k_pct_hi90']:.1f}%]")
        bm3.metric("예상 KBO BB%", f"{rb['pred_kbo_bb_pct']:.1f}%", f"90% [{rb['bb_pct_lo90']:.1f}~{rb['bb_pct_hi90']:.1f}%]")
        bm4.metric("예상 KBO ISO", f"{rb['pred_kbo_iso']:.3f}", f"MLB 비중 {rb['mlb_share']*100:.0f}%")

        bc1, bc2 = st.columns(2, gap="large")
        with bc1:
            st.markdown(
                _scout_box_html("scout-pro", "✅ 강점", rb["scouting_pros"])
                + _scout_box_html("scout-con", "⚠️ 단점 · 리스크", rb["scouting_cons"]),
                unsafe_allow_html=True,
            )
        with bc2:
            st.markdown(_scout_box_html("scout-tip", "🔧 보완 포인트 (코칭 · KBO 적응)", rb["improvement_plan"]), unsafe_allow_html=True)
            tx_b = f"{rb['last_tx_date']} · {rb['last_tx_desc']}" if str(rb["last_tx_desc"]).strip() else "최근 이동 기록 없음"
            st.markdown(
                f'<div class="meta-strip">'
                f'<b>최근 이동</b>: {html.escape(tx_b)}<br/>'
                f'<b>과거 유사 KBO 외인 Top 3</b>: {html.escape(str(rb["kbo_comps"]))}'
                f'</div>',
                unsafe_allow_html=True,
            )
    else:
        st.info("조건을 만족하는 타자 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 3: 리그 환경
with tab3:
    st.markdown(
        '<div class="section-note">'
        '<b>왜 원시 성적을 그대로 비교하면 안 되나?</b> 최근 4년 평균 OPS는 <b>PCL 0.806 vs IL 0.765 (+41포인트)</b> vs MLB 0.718입니다. '
        'SQL(<code>01_league_env.sql</code>)로 연도·리그별 환경을 분리 보정해 PCL 타자 과대평가와 PCL 투수 과소평가를 바로잡았습니다.'
        '</div>',
        unsafe_allow_html=True,
    )
    l1, l2 = st.columns(2, gap="large")
    with l1:
        eb = D["env_b"][D["env_b"]["league_group"].isin(["KBO", "MLB", "PCL", "IL", "AA"]) & (D["env_b"]["season"] >= 2015)]
        fig_eb = px.line(eb, x="season", y="lg_ops", color="league_group", markers=True,
                         title="리그별 연도 평균 OPS (PCL vs IL · KBO 공인구 변화)",
                         labels={"season": "시즌", "lg_ops": "리그 평균 OPS", "league_group": "리그"})
        st.plotly_chart(_style_plotly(fig_eb, height=390), width="stretch")
    with l2:
        ep = D["env_p"][D["env_p"]["league_group"].isin(["KBO", "MLB", "PCL", "IL", "AA"]) & (D["env_p"]["season"] >= 2015)]
        fig_ep = px.line(ep, x="season", y="lg_era", color="league_group", markers=True,
                         title="리그별 연도 평균 ERA (PCL 투수 고전 환경)",
                         labels={"season": "시즌", "lg_era": "리그 평균 ERA", "league_group": "리그"})
        st.plotly_chart(_style_plotly(fig_ep, height=390), width="stretch")

# ------------------------------------------------------------------ Tab 4: 검증 근거
with tab4:
    st.markdown(
        '<div class="section-note">'
        '모든 모델은 <b>2019~2025 확장 윈도우</b>(매 시즌 t마다 t 미만 시즌만 학습)와 '
        '<b>2023~2025 블라인드 홀드아웃</b>으로 검증했습니다.'
        '</div>',
        unsafe_allow_html=True,
    )
    vs = D["val_s"].copy()
    vs["label"] = vs["role"].map({"B": "타자", "P": "투수"}) + " " + vs["target"]
    fig_sk = px.bar(
        vs, x="label", y="r",
        error_y=vs["r_hi"] - vs["r"], error_y_minus=vs["r"] - vs["r_lo"],
        color="role", color_discrete_map={"B": "#2563EB", "P": "#0F172A"},
        title="스킬 지표별 미국 → KBO 전환 상관 (95% 부트스트랩 구간)",
        labels={"label": "지표", "r": "예측-실제 상관계수 (r)", "role": "구분"},
    )
    fig_sk.add_hline(y=0, line_color="#64748b")
    st.plotly_chart(_style_plotly(fig_sk, height=370), width="stretch")

    st.markdown("#### 모델 비교 요약 (`results/val_translation_summary.csv`)")
    st.dataframe(
        D["val_m"][["window", "target", "model", "n", "rmse", "r", "r_lo", "r_hi", "cov90", "width90"]].round(3),
        hide_index=True, width="stretch",
    )
    st.markdown(
        _scout_box_html(
            "scout-con",
            "검증에서 기각한 가설 3가지",
            "중도 퇴출/저볼륨 위험 분류: 타자 AUC 0.450 · 투수 AUC 0.376 → 부상·적응·구단 인내심은 박스스코어로 예측 불가해 폐기 · "
            "부분 MLB Statcast 추가(M4): 4A 후보의 MLB 표본 부족으로 오차 미개선 → 핵심 모델에서 제외 · "
            "타자 종합 OPS+ 단일 순위: 구단 선발 편향으로 기준선(RMSE 28.5) 미달 → 검증된 K%(r=0.604)·BB%(r=0.312) 중심으로 재설계",
        ),
        unsafe_allow_html=True,
    )
