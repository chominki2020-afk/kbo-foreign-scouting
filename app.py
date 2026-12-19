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
STAMINA_ORDER = ["이닝이터형 (5.0이닝+)", "표준 선발형 (4.3~5.0이닝)", "이닝 제한형 (4.3이닝↓)", "미확인"]
POS_GROUP_ORDER = ["중견수 (CF)", "코너 외야 (LF/RF)", "3루수 (3B)", "센터 내야 (2B/SS)", "1루수 (1B)", "포수 (C)", "1B/DH 전담"]
PITCH_PALETTE = {
    "FF": "#DC2626", "FA": "#DC2626", "SI": "#EA580C", "FT": "#EA580C", "FC": "#B45309",
    "SL": "#2563EB", "ST": "#0284C7", "SV": "#4F46E5", "CU": "#7C3AED", "KC": "#7C3AED",
    "CH": "#16A34A", "FS": "#059669", "FO": "#059669", "KN": "#64748B",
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
    max-width: 1380px;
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
    font-size: 1.44rem !important;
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
.scout-neu { border-left-color: #0F172A; }
.scout-neu .scout-box-title { color: #0F172A; }

.meta-strip {
    background: #F1F5F9;
    border-radius: 10px;
    padding: 0.75rem 1rem;
    font-size: 0.84rem;
    line-height: 1.65;
    color: #334155;
    margin-top: 0.5rem;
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
        margin=dict(l=14, r=22, t=38, b=34),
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
      <p>KBO 공식 기록실(2015~2025) · MLB Stats API(MLB·AAA·AA, 실시간 40인 로스터 · 수비 포지션) · Baseball Savant 2025 AAA/MLB 트래킹(RPM·무브먼트·선발 체력·타구속도/방향)을 SQL과 경험적 베이즈로 통합했습니다.</p>
      <div class="hero-chips">
        <span class="hero-chip">투수 2단계 FIP- 홀드아웃 RMSE 17.2 (90% 구간 92%)</span>
        <span class="hero-chip">투수 구종별 RPM · IVB/HB 무브 · 선발 IP/GS 100% 확보</span>
        <span class="hero-chip">타자 K% r = +0.604 · EV · Pull/Cent/Oppo · 수비 포지션 100%</span>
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
        '구종별 <b>RPM · 수직/수평 무브먼트(IVB/HB) · 헛스윙률</b>과 KBO 선발 핵심 조건인 <b>선발당 이닝(IP/GS) · 투구수 · 후반 구속 유지력</b>을 함께 점검할 수 있습니다.'
        '</div>',
        unsafe_allow_html=True,
    )

    avail_tiers_p = [t for t in TIER_ORDER if t in set(df["roster_tier"])]
    default_tiers_p = [t for t in DEFAULT_TIERS if t in avail_tiers_p] or avail_tiers_p
    avail_stamina = [s for s in STAMINA_ORDER if "stamina_grade" in df.columns and s in set(df["stamina_grade"].dropna())]
    all_pitch_tags = sorted({
        tok.strip()
        for s in df["pitch_types"].dropna()
        for tok in str(s).split(",")
        if tok.strip()
    })

    # 핵심 필터 3개 전면 배치
    f1, f2, f3 = st.columns([2.3, 1.0, 1.3])
    sel_tiers_p = f1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_p, default=default_tiers_p, key="p_tier")
    sel_hand_p = f2.multiselect("투구 손", sorted(df["hand_ko"].dropna().unique()), default=sorted(df["hand_ko"].dropna().unique()), key="p_hand")
    min_velo = f3.slider("최소 주력 직구 구속 (km/h)", 135.0, 156.0, 140.0, 0.5, key="p_velo")

    with st.expander("⚙️ 세부 조건 필터 (선발 체력·IP/GS · 직구 RPM · 나이 · K%/BB% · 보유 구종)", expanded=False):
        s1, s2, s3 = st.columns(3)
        sel_stamina = s1.multiselect("선발 체력 등급", avail_stamina, default=avail_stamina, key="p_stam") if avail_stamina else []
        min_ip_gs = s2.slider("최소 선발당 이닝 (IP/GS)", 2.5, 6.0, 2.5, 0.1, key="p_ipgs")
        min_rpm = s3.slider("최소 주력 직구 RPM", 1800, 2500, 1800, 50, key="p_rpm")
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
    if avail_stamina:
        mask = mask & df["stamina_grade"].isin(sel_stamina)
    if "ip_per_start" in df.columns:
        mask = mask & (df["ip_per_start"].fillna(99.0) >= min_ip_gs)
    if "fb_spin_rpm" in df.columns:
        mask = mask & (df["fb_spin_rpm"].fillna(9999.0) >= min_rpm)
    if req_pitches:
        mask = mask & df["pitch_types"].fillna("").apply(lambda s: all(p in s for p in req_pitches))
    f = df[mask].copy()

    n_fa = int((f["roster_tier"] == "FA·방출·비MLB").sum())
    n_ie = int((f["stamina_grade"] == "이닝이터형 (5.0이닝+)").sum()) if "stamina_grade" in f.columns else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("조건 충족 후보", f"{len(f)}명", f"전체 {len(df)}명 중 · FA/방출 {n_fa}명")
    k2.metric("이닝이터형 (5.0이닝+)", f"{n_ie}명", f"평균 IP/GS {f['ip_per_start'].mean():.2f}" if len(f) and "ip_per_start" in f.columns else "-")
    k3.metric("평균 직구 구속 · RPM", f"{f['fb_velo_kmh'].mean():.1f} km/h" if len(f) else "-", f"{f['fb_spin_rpm'].mean():.0f} RPM" if len(f) and "fb_spin_rpm" in f.columns else "-")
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
                customdata=sub[["hand_ko", "fb_velo_kmh", "fb_spin_rpm", "fb_ivb_in", "ip_per_start", "current_org"]].to_numpy(),
                hovertemplate=(
                    "<b>%{y}</b> (%{customdata[0]})<br>"
                    "예상 KBO FIP-: %{x:.1f}<br>"
                    "직구: %{customdata[1]:.1f} km/h · %{customdata[2]:.0f} RPM · IVB %{customdata[3]:+.1f}in<br>"
                    "선발 체력: 평균 %{customdata[4]:.2f}이닝/선발<br>"
                    "소속: %{customdata[5]}<extra>" + tier_name + "</extra>"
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

        tbl_p = f.copy()
        tbl_p["fip_range"] = [
            f"{p:.1f}  [{lo:.0f}~{hi:.0f}]"
            for p, lo, hi in zip(tbl_p["pred_kbo_fip_minus"], tbl_p["fip_minus_lo90"], tbl_p["fip_minus_hi90"])
        ]
        show_cols = [
            "rank", "name_en", "hand_ko", "debut_age", "roster_tier",
            "fip_range", "fb_velo_kmh", "fb_spin_rpm", "fb_ivb_in",
            "ip_per_start", "pitches_per_start", "stamina_grade", "current_org",
        ]
        st.dataframe(
            tbl_p[show_cols].rename(columns={
                "rank": "순위", "name_en": "선수", "hand_ko": "투구", "debut_age": "나이",
                "roster_tier": "로스터 상태", "fip_range": "예상 FIP- [90%]",
                "fb_velo_kmh": "직구(km/h)", "fb_spin_rpm": "직구 RPM", "fb_ivb_in": "직구 IVB(in)",
                "ip_per_start": "선발 IP/GS", "pitches_per_start": "투구/선발",
                "stamina_grade": "선발 체력", "current_org": "현 소속",
            }),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "직구(km/h)": st.column_config.NumberColumn(format="%.1f"),
                "직구 RPM": st.column_config.NumberColumn(format="%.0f"),
                "직구 IVB(in)": st.column_config.NumberColumn(format="%+.1f"),
                "선발 IP/GS": st.column_config.NumberColumn(format="%.2f"),
                "투구/선발": st.column_config.NumberColumn(format="%.0f구"),
            },
        )
        st.download_button(
            "📥 필터링된 투수 전체 스카우팅 보드 CSV 다운로드 (RPM·무브·체력·강점/단점 포함)",
            data=f.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2026_pitchers_filtered.csv",
            mime="text/csv",
            key="dl_p",
        )

        st.markdown("### 🔎 투수 상세 스카우팅 리포트 (구위 · 무브먼트 · 선발 체력)")
        sel_p = st.selectbox("상세 리포트를 볼 투수 선택", f["name_en"].tolist(), key="p_sel", label_visibility="collapsed")
        row = f[f["name_en"] == sel_p].iloc[0]
        age_str = f"{int(round(row['debut_age']))}세" if pd.notna(row["debut_age"]) else "-"
        meta_p = f"{row['hand_ko']} · {age_str} · {row['archetype']} · {row.get('stamina_grade', '-')} · 현 소속: {row['current_org']}"
        st.markdown(_player_header_html(row["name_en"], meta_p, row["roster_tier"], row["kbo_feasibility"]), unsafe_allow_html=True)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("예상 KBO FIP-", f"{row['pred_kbo_fip_minus']:.1f}", f"K% {row['pred_kbo_k_pct']:.1f}% · BB% {row['pred_kbo_bb_pct']:.1f}%")
        velo_main = f"{row['fb_velo_kmh']:.1f} km/h" if pd.notna(row["fb_velo_kmh"]) else "-"
        rpm_sub = f"{row['primary_fb_type']} · {int(round(row['fb_spin_rpm'])):,} RPM" if pd.notna(row.get("fb_spin_rpm")) else "-"
        m2.metric("주력 직구 구속 · 회전", velo_main, rpm_sub)
        ivb_main = f"IVB {row['fb_ivb_in']:+.1f} in" if pd.notna(row.get("fb_ivb_in")) else "-"
        hb_sub = f"HB(암사이드) {row['fb_hb_arm_in']:+.1f}in · 익스텐션 {row['avg_ext_ft']:.2f}ft" if pd.notna(row.get("fb_hb_arm_in")) else "-"
        m3.metric("직구 무브먼트 · 익스텐션", ivb_main, hb_sub)
        ip_main = f"{row['ip_per_start']:.2f} 이닝/선발" if pd.notna(row.get("ip_per_start")) else "-"
        pc_sub = (
            f"평균 {row['pitches_per_start']:.0f}구 (최대 {int(row['max_pitches_start'])}구)"
            if pd.notna(row.get("pitches_per_start")) else "-"
        )
        m4.metric("선발 체력 (IP/GS)", ip_main, pc_sub)

        left, right = st.columns([1.15, 1.25], gap="large")
        with left:
            sub_ars = ars_all[ars_all["mlbam_id"] == int(row["mlbam_id"])].sort_values("usage_pct", ascending=False)
            if len(sub_ars) > 0:
                lvl = sub_ars["arsenal_level"].iloc[0]
                tot_tr = int(sub_ars["total_pitches"].iloc[0])
                # 1) 구종 무브먼트 2D 플롯 (HB arm-side vs IVB)
                fig_mv = go.Figure()
                for _, ar in sub_ars.iterrows():
                    if pd.isna(ar.get("hb_arm_in")) or pd.isna(ar.get("ivb_in")):
                        continue
                    pt = str(ar["pitch_type"])
                    col_pt = PITCH_PALETTE.get(pt, "#334155")
                    wh_txt = f"{ar['whiff_pct']:.1f}%" if pd.notna(ar.get("whiff_pct")) else "-"
                    rpm_txt = f"{int(round(ar['avg_spin_rpm'])):,}" if pd.notna(ar.get("avg_spin_rpm")) else "-"
                    fig_mv.add_trace(go.Scatter(
                        x=[ar["hb_arm_in"]], y=[ar["ivb_in"]],
                        mode="markers+text",
                        marker=dict(size=max(14, min(42, float(ar["usage_pct"]) * 0.85 + 10)),
                                    color=col_pt, opacity=0.88, line=dict(width=2, color="#FFFFFF")),
                        text=[f"{ar['pitch_name_ko']}"],
                        textposition="top center",
                        hovertemplate=(
                            f"<b>{ar['pitch_name_ko']} ({pt})</b><br>"
                            f"구사율: {ar['usage_pct']:.1f}% ({int(ar['pitches'])}구)<br>"
                            f"구속: {ar['avg_speed_kmh']:.1f} km/h ({ar['avg_speed_mph']:.1f} mph)<br>"
                            f"회전수: {rpm_txt} RPM<br>"
                            f"IVB: {ar['ivb_in']:+.1f} in ({ar['ivb_cm']:+.1f} cm)<br>"
                            f"HB(암사이드+): {ar['hb_arm_in']:+.1f} in ({ar['hb_arm_cm']:+.1f} cm)<br>"
                            f"헛스윙률: {wh_txt}<extra></extra>"
                        ),
                        showlegend=False,
                    ))
                fig_mv.add_hline(y=0, line_dash="dot", line_color="#94A3B8")
                fig_mv.add_vline(x=0, line_dash="dot", line_color="#94A3B8")
                fig_mv.update_layout(
                    title=f"2025 {lvl} 구종 무브먼트 맵 ({tot_tr:,}구 · 원 크기 = 구사율)",
                    xaxis=dict(title="수평 무브 HB (in · +암사이드 / −글러브사이드)", range=[-22, 22]),
                    yaxis=dict(title="수직 무브 IVB (in · +라이징 / −드롭)", range=[-20, 24]),
                )
                st.plotly_chart(_style_plotly(fig_mv, height=340), width="stretch")

                # 2) 구종별 상세 트래킹 표 (구속 · RPM · IVB · HB · 헛스윙%)
                ars_tbl = sub_ars[[
                    "pitch_name_ko", "usage_pct", "avg_speed_kmh", "avg_spin_rpm",
                    "ivb_in", "hb_arm_in", "whiff_pct",
                ]].rename(columns={
                    "pitch_name_ko": "구종", "usage_pct": "구사율%", "avg_speed_kmh": "구속(km/h)",
                    "avg_spin_rpm": "RPM", "ivb_in": "IVB(in)", "hb_arm_in": "HB(in)", "whiff_pct": "헛스윙%",
                })
                st.dataframe(
                    ars_tbl, hide_index=True, width="stretch",
                    column_config={
                        "구사율%": st.column_config.NumberColumn(format="%.1f%%"),
                        "구속(km/h)": st.column_config.NumberColumn(format="%.1f"),
                        "RPM": st.column_config.NumberColumn(format="%.0f"),
                        "IVB(in)": st.column_config.NumberColumn(format="%+.1f"),
                        "HB(in)": st.column_config.NumberColumn(format="%+.1f"),
                        "헛스윙%": st.column_config.NumberColumn(format="%.1f%%"),
                    },
                )
            else:
                st.info("구종 상세 트래킹 기록이 없습니다.")

        with right:
            # 선발 체력 · 내구성 전용 카드
            lv_txt = (
                f"{row['late_velo_delta_kmh']:+.1f} km/h ({int(row['n_late_starts'])}경기 70구+ 기준)"
                if pd.notna(row.get("late_velo_delta_kmh")) else "70구+ 등판 표본 부족(<4경기)"
            )
            p5_txt = f"{row['pct_5ip_starts']:.0f}%" if pd.notna(row.get("pct_5ip_starts")) else "-"
            p6_txt = f"{row['pct_6ip_starts']:.0f}%" if pd.notna(row.get("pct_6ip_starts")) else "-"
            p85_txt = f"{row['pct_85p_starts']:.0f}%" if pd.notna(row.get("pct_85p_starts")) else "-"
            ip25_s = f"{row['ip_2025']:.1f}" if pd.notna(row.get("ip_2025")) else "-"
            gs25_s = f"{int(row['gs_2025'])}" if pd.notna(row.get("gs_2025")) else "-"
            g25_s = f"{int(row['g_2025'])}" if pd.notna(row.get("g_2025")) else "-"
            gs3y_s = f"{int(row['gs_3y_tot'])}" if pd.notna(row.get("gs_3y_tot")) else "-"
            ip3y_s = f"{row['ip_3y_avg']:.1f}" if pd.notna(row.get("ip_3y_avg")) else "-"
            stamina_items = (
                f"2025 시즌 {ip25_s}이닝 ({gs25_s}선발 / {g25_s}경기) · "
                f"5이닝+ 등판 {p5_txt} · 6이닝+ {p6_txt} · 85구+ {p85_txt} · "
                f"후반(70구+ vs 1~25구) 직구 구속 변화: {lv_txt} · "
                f"최근 3년(2023~25) 누적 {gs3y_s}선발 · 시즌 평균 {ip3y_s}이닝"
            )
            st.markdown(
                _scout_box_html("scout-neu", f"🔋 선발 체력 · 내구성 ({row.get('stamina_grade', '-')})", stamina_items)
                + _scout_box_html("scout-pro", "✅ 강점", row["scouting_pros"])
                + _scout_box_html("scout-con", "⚠️ 단점 · 리스크", row["scouting_cons"])
                + _scout_box_html("scout-tip", "🔧 보완 포인트 (코칭 · KBO 적응)", row["improvement_plan"]),
                unsafe_allow_html=True,
            )
            tx_line = f"{row['last_tx_date']} · {row['last_tx_desc']}" if str(row["last_tx_desc"]).strip() else "최근 이동 기록 없음"
            st.markdown(
                f'<div class="meta-strip">'
                f'<b>미국 환경</b>: PCL {row["pcl_share"]*100:.0f}% · MLB {row["mlb_share"]*100:.0f}% · 원시 ERA {row["pre_era_raw"]:.2f} (미국 FIP- {row["pre_fip_minus"]:.0f})<br/>'
                f'<b>최근 이동</b>: {html.escape(tx_line)}<br/>'
                f'<b>과거 유사 KBO 외인 Top 3</b>: {html.escape(str(row["kbo_comps"]))}'
                f'</div>',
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
        '대신 강하게 검증된 <b>삼진율(r = +0.604) · 볼넷률(r = +0.312) 전환 + PCL 보정 OPS+</b>에 '
        '<b>2025 AAA/MLB 타구 속도(EV·HardHit%·Barrel%) · 타구 방향(Pull/Cent/Oppo%) · 실제 수비 포지션/이닝</b>을 결합해 탐색합니다.'
        '</div>',
        unsafe_allow_html=True,
    )

    avail_tiers_b = [t for t in TIER_ORDER if t in set(dfb["roster_tier"])]
    default_tiers_b = [t for t in DEFAULT_TIERS if t in avail_tiers_b] or avail_tiers_b
    avail_pos_groups = [p for p in POS_GROUP_ORDER if "pos_group" in dfb.columns and p in set(dfb["pos_group"].dropna())]
    all_play_pos = sorted({
        tok.strip()
        for s in dfb["playable_positions"].dropna()
        for tok in str(s).split(",")
        if tok.strip()
    }) if "playable_positions" in dfb.columns else []

    b1, b2, b3, b4 = st.columns([2.0, 1.8, 0.9, 1.2])
    sel_tiers_b = b1.multiselect("로스터·계약 상태", avail_tiers_b, default=default_tiers_b, key="b_tier")
    sel_pos_grp = b2.multiselect("주 수비 포지션", avail_pos_groups, default=avail_pos_groups, key="b_pos") if avail_pos_groups else []
    sel_hand_b = b3.multiselect("타석", sorted(dfb["hand_ko"].dropna().unique()), default=sorted(dfb["hand_ko"].dropna().unique()), key="b_hand")
    b_min_ops = b4.slider("최소 미국 보정 OPS+", 55, 140, 105, 5, key="b_ops")

    with st.expander("⚙️ 세부 조건 필터 (가능 포지션 · 타구속도 EV · 타구방향 · 나이 · K%/BB%)", expanded=False):
        s1, s2, s3 = st.columns(3)
        req_play_pos = s1.multiselect("소화 가능 포지션 포함 (45이닝+)", all_play_pos, default=[], key="b_playpos")
        b_min_ev = s2.slider("최소 평균 타구속도 (km/h)", 125.0, 155.0, 125.0, 1.0, key="b_ev")
        avail_spray = sorted(dfb["spray_type"].dropna().unique()) if "spray_type" in dfb.columns else []
        sel_spray = s3.multiselect("타구 방향 성향", avail_spray, default=avail_spray, key="b_spray") if avail_spray else []
        c1, c2, c3, c4 = st.columns(4)
        b_age = c1.slider("최대 나이", 24, 34, 34, key="b_age")
        b_max_k = c2.slider("최대 예상 KBO K% (%)", 14.0, 32.0, 23.0, 0.5, key="b_k")
        b_min_bb = c3.slider("최소 예상 KBO BB% (%)", 5.0, 14.0, 8.5, 0.5, key="b_bb")
        sel_arch_b = c4.multiselect("타자 유형", sorted(dfb["archetype"].unique()), default=sorted(dfb["archetype"].unique()), key="b_arch")

    bmask = (
        dfb["roster_tier"].isin(sel_tiers_b)
        & dfb["hand_ko"].isin(sel_hand_b)
        & dfb["archetype"].isin(sel_arch_b)
        & (dfb["debut_age"] <= b_age)
        & (dfb["pred_kbo_k_pct"] <= b_max_k)
        & (dfb["pred_kbo_bb_pct"] >= b_min_bb)
        & (dfb["pre_ops_plus"] >= b_min_ops)
    )
    if avail_pos_groups:
        bmask = bmask & dfb["pos_group"].isin(sel_pos_grp)
    if "avg_ev_kmh" in dfb.columns:
        bmask = bmask & (dfb["avg_ev_kmh"].fillna(999.0) >= b_min_ev)
    if avail_spray:
        bmask = bmask & dfb["spray_type"].isin(sel_spray)
    if req_play_pos:
        bmask = bmask & dfb["playable_positions"].fillna("").apply(
            lambda s: any(p in s.split(",") for p in req_play_pos)
        )
    fb = dfb[bmask].copy()

    nb_fa = int((fb["roster_tier"] == "FA·방출·비MLB").sum())
    bk1, bk2, bk3, bk4 = st.columns(4)
    bk1.metric("조건 충족 후보", f"{len(fb)}명", f"전체 {len(dfb)}명 중 · FA/방출 {nb_fa}명")
    bk2.metric("평균 타구속도 (EV)", f"{fb['avg_ev_kmh'].mean():.1f} km/h" if len(fb) and "avg_ev_kmh" in fb.columns else "-", f"HardHit {fb['hard_hit_pct'].mean():.1f}%" if len(fb) and "hard_hit_pct" in fb.columns else "-")
    bk3.metric("평균 당겨치기 (Pull%)", f"{fb['pull_pct'].mean():.1f}%" if len(fb) and "pull_pct" in fb.columns else "-", f"Pull-Air {fb['pull_air_pct'].mean():.1f}%" if len(fb) and "pull_air_pct" in fb.columns else "-")
    bk4.metric("평균 예상 KBO K%", f"{fb['pred_kbo_k_pct'].mean():.1f}%" if len(fb) else "-", "낮을수록 컨택 우수")

    if len(fb) > 0:
        fig_b = px.scatter(
            fb.head(60), x="pred_kbo_k_pct", y="avg_ev_kmh",
            size="pre_ops_plus", color="pos_group",
            hover_name="name_en",
            hover_data=["primary_pos", "hand_ko", "debut_age", "roster_tier", "pre_ops_plus", "hard_hit_pct", "pull_pct", "current_org"],
            labels={
                "pred_kbo_k_pct": "예상 KBO K% (낮을수록 컨택 우수)",
                "avg_ev_kmh": "평균 타구속도 EV (km/h · 높을수록 강한 타구)",
                "pos_group": "주 포지션",
            },
            title="상위 60명 컨택(K%) vs 타구속도(EV) 분포 (색상 = 수비 포지션 · 원 크기 = 미국 보정 OPS+)",
        )
        fig_b.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
        st.plotly_chart(_style_plotly(fig_b, height=410), width="stretch")

        tbl_b = fb.copy()
        tbl_b["spray_str"] = [
            f"{p:.0f}/{c:.0f}/{o:.0f}%" if pd.notna(p) else "-"
            for p, c, o in zip(tbl_b["pull_pct"], tbl_b["cent_pct"], tbl_b["oppo_pct"])
        ]
        show_b = [
            "rank_us_ops_plus", "name_en", "primary_pos", "hand_ko", "debut_age", "roster_tier",
            "pre_ops_plus", "pred_kbo_k_pct", "pred_kbo_bb_pct",
            "avg_ev_kmh", "hard_hit_pct", "barrel_pct", "spray_str", "current_org",
        ]
        st.dataframe(
            tbl_b[show_b].rename(columns={
                "rank_us_ops_plus": "순위", "name_en": "선수", "primary_pos": "포지션",
                "hand_ko": "타석", "debut_age": "나이", "roster_tier": "로스터 상태",
                "pre_ops_plus": "보정OPS+", "pred_kbo_k_pct": "예상 K%", "pred_kbo_bb_pct": "예상 BB%",
                "avg_ev_kmh": "평균EV(km/h)", "hard_hit_pct": "HardHit%", "barrel_pct": "Barrel%",
                "spray_str": "Pull/Cent/Oppo", "current_org": "현 소속",
            }),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "포지션": st.column_config.TextColumn(width="small"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "보정OPS+": st.column_config.NumberColumn(format="%.1f"),
                "예상 K%": st.column_config.NumberColumn(format="%.1f%%"),
                "예상 BB%": st.column_config.NumberColumn(format="%.1f%%"),
                "평균EV(km/h)": st.column_config.NumberColumn(format="%.1f"),
                "HardHit%": st.column_config.NumberColumn(format="%.1f%%"),
                "Barrel%": st.column_config.NumberColumn(format="%.1f%%"),
            },
        )
        st.download_button(
            "📥 필터링된 타자 전체 스카우팅 보드 CSV 다운로드 (EV·타구방향·수비이닝·강점/단점 포함)",
            data=fb.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2026_batters_filtered.csv",
            mime="text/csv",
            key="dl_b",
        )

        st.markdown("### 🔎 타자 상세 스카우팅 리포트 (타구속도 · 타구방향 · 수비 포지션)")
        sel_b = st.selectbox("상세 리포트를 볼 타자 선택", fb["name_en"].tolist(), key="b_sel", label_visibility="collapsed")
        rb = fb[fb["name_en"] == sel_b].iloc[0]
        b_age_str = f"{int(round(rb['debut_age']))}세" if pd.notna(rb["debut_age"]) else "-"
        meta_b = (
            f"{rb['hand_ko']} · {b_age_str} · {rb.get('pos_group', '-')} ({rb.get('pos_summary', '-')}) · "
            f"{rb['archetype']} · 현 소속: {rb['current_org']}"
        )
        st.markdown(_player_header_html(rb["name_en"], meta_b, rb["roster_tier"], rb["kbo_feasibility"]), unsafe_allow_html=True)

        bm1, bm2, bm3, bm4 = st.columns(4)
        bm1.metric("미국 PCL보정 OPS+", f"{rb['pre_ops_plus']:.1f}", f"원시 OPS {rb['pre_ops_raw']:.3f} · PCL {rb['pcl_share']*100:.0f}%")
        bm2.metric("예상 KBO K% · BB%", f"K {rb['pred_kbo_k_pct']:.1f}%", f"BB {rb['pred_kbo_bb_pct']:.1f}% · ISO {rb['pred_kbo_iso']:.3f}")
        ev_main = f"{rb['avg_ev_kmh']:.1f} km/h" if pd.notna(rb.get("avg_ev_kmh")) else "-"
        ev_sub = (
            f"최고 {rb['max_ev_kmh']:.1f}km/h · HardHit {rb['hard_hit_pct']:.1f}% · Barrel {rb['barrel_pct']:.1f}%"
            if pd.notna(rb.get("hard_hit_pct")) else "-"
        )
        bm3.metric("타구 속도 (평균 EV)", ev_main, ev_sub)
        fld_sub = (
            f"2025 수비 {rb['def_innings_2025']:.0f}이닝 · 수비율 {rb['def_fld_pct']:.3f}"
            if pd.notna(rb.get("def_fld_pct")) else f"2025 수비 {rb.get('def_innings_2025', 0):.0f}이닝"
        )
        bm4.metric(f"주 포지션: {rb.get('primary_pos', '-')}", rb.get("pos_group", "-"), fld_sub)

        bc1, bc2 = st.columns([1.05, 1.35], gap="large")
        with bc1:
            if pd.notna(rb.get("pull_pct")):
                fig_sp = go.Figure()
                cats = ["당겨치기 (Pull)", "중견 (Cent)", "밀어치기 (Oppo)", "당겨친 뜬공/LD (Pull-Air)"]
                vals = [rb["pull_pct"], rb["cent_pct"], rb["oppo_pct"], rb["pull_air_pct"]]
                cols_bar = ["#DC2626", "#2563EB", "#16A34A", "#D97706"]
                fig_sp.add_trace(go.Bar(
                    x=vals, y=cats,
                    orientation="h", marker_color=cols_bar,
                    text=[f"{v:.1f}%" for v in vals], textposition="outside",
                ))
                fig_sp.update_layout(
                    title=f"2025 {rb.get('tracking_level', 'AAA')} 타구 방향 분포 ({int(rb['n_bip_tracked'])}타구 · {rb['spray_type']})",
                    xaxis=dict(title="비율 (%)", range=[0, max(vals) * 1.28]),
                    yaxis=dict(autorange="reversed"),
                )
                st.plotly_chart(_style_plotly(fig_sp, height=280), width="stretch")

                bb_info = (
                    f"평균 발사각 {rb['avg_la']:.1f}° · SweetSpot(8~32°) {rb['sweet_spot_pct']:.1f}% · "
                    f"땅볼 {rb['gb_pct_trk']:.1f}% / 라인드라이브 {rb['ld_pct_trk']:.1f}% / 뜬공 {rb['fb_pct_trk']:.1f}% · "
                    f"상위 10% EV(EV90) {rb['ev90_mph']:.1f} mph ({rb['ev90_mph']*1.60934:.1f} km/h)"
                )
                st.markdown(_scout_box_html("scout-neu", "📊 타구 품질 · 발사각 세부", bb_info), unsafe_allow_html=True)

            def_info = (
                f"포지션별 수비 이닝: {rb.get('pos_summary', '-')} · "
                f"소화 가능 포지션(45이닝+): {rb.get('playable_positions', '-')} · "
                f"실책 {int(rb.get('def_errors', 0))}개"
            )
            st.markdown(_scout_box_html("scout-neu", "🧤 수비 포지션 · 활용도", def_info), unsafe_allow_html=True)

        with bc2:
            st.markdown(
                _scout_box_html("scout-pro", "✅ 강점", rb["scouting_pros"])
                + _scout_box_html("scout-con", "⚠️ 단점 · 리스크", rb["scouting_cons"])
                + _scout_box_html("scout-tip", "🔧 보완 포인트 (코칭 · KBO 적응)", rb["improvement_plan"]),
                unsafe_allow_html=True,
            )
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
