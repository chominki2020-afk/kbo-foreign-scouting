"""
KBO 외국인 선수 스카우팅 & 리그 전환 대시보드 (Streamlit)

실행:
  streamlit run app.py
"""
import html
import os
import unicodedata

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

TIER_ORDER = ["FA·방출·비MLB", "마이너 계약(4A)", "마이너 유망주(25세↓)", "MLB 베테랑 FA (고액 예상)", "MLB 40인 로스터"]
DEFAULT_TIERS = ["FA·방출·비MLB", "마이너 계약(4A)"]
TIER_COLORS = {
    "FA·방출·비MLB": "#16a34a",
    "마이너 계약(4A)": "#2563eb",
    "마이너 유망주(25세↓)": "#d97706",
    "MLB 베테랑 FA (고액 예상)": "#7c3aed",
    "MLB 40인 로스터": "#64748b",
}
TIER_BADGE = {
    "FA·방출·비MLB": ("#DCFCE7", "#166534"),
    "마이너 계약(4A)": ("#DBEAFE", "#1E40AF"),
    "마이너 유망주(25세↓)": ("#FEF3C7", "#92400E"),
    "MLB 베테랑 FA (고액 예상)": ("#EDE9FE", "#5B21B6"),
    "MLB 40인 로스터": ("#F1F5F9", "#475569"),
}
STAMINA_ORDER = [
    "이닝이터 (미국 5.0+)",
    "선발 적합 (미국 4.3~5.0)",
    "선발 전환·스윙맨 (미국 4.3↓)",
    "불펜 전환 (26년 0선발 · 과거 선발)",
    "불펜 전환 (25년 0선발 · 과거 선발)",
    "미확인",
]
DEFAULT_STAMINA = STAMINA_ORDER[:]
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
.pct-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.85rem 1.05rem;
    margin: 0.55rem 0 0.85rem 0;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.pct-card-head {
    font-size: 0.88rem;
    font-weight: 800;
    color: #0F172A;
    margin-bottom: 0.65rem;
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.4rem;
}
.pct-card-sub {
    font-size: 0.78rem;
    font-weight: 600;
    color: #64748B;
}
.pct-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
    gap: 0.5rem 1.35rem;
}
.pct-row {
    display: grid;
    grid-template-columns: 128px 72px 1fr 66px;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.83rem;
}
.pct-label {
    color: #334155;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.pct-val {
    color: #0F172A;
    font-weight: 700;
    text-align: right;
    font-variant-numeric: tabular-nums;
}
.pct-track {
    height: 10px;
    background: #E2E8F0;
    border-radius: 999px;
    overflow: hidden;
}
.pct-fill {
    height: 100%;
    border-radius: 999px;
}
.pct-badge {
    text-align: center;
    font-size: 0.75rem;
    font-weight: 800;
    padding: 0.14rem 0.35rem;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}
</style>
"""


DATA_FILES = {
    "cand_p": ("exports", "board_2027_pitchers.csv"),
    "cand_b": ("exports", "board_2027_batters.csv"),
    "ars_p": ("exports", "pitcher_arsenal_2027.csv"),
    "hist_p": ("exports", "historical_foreign_pitchers.csv"),
    "hist_b": ("exports", "historical_foreign_batters.csv"),
    "env_b": ("exports", "league_env_batting.csv"),
    "env_p": ("exports", "league_env_pitching.csv"),
    "val_m": ("results", "val_translation_summary.csv"),
    "val_s": ("results", "val_skill_translation.csv"),
    "val26_p": ("exports", "val_2026_blind_pitchers.csv"),
    "val26_b": ("exports", "val_2026_blind_batters.csv"),
    "park_hr": ("exports", "kbo_park_hr_env.csv"),
    "yoy_stab": ("exports", "val_kbo_yoy_stability.csv"),
    "resign_p": ("exports", "kbo_2027_resign_pitchers.csv"),
    "resign_b": ("exports", "kbo_2027_resign_batters.csv"),
    "trk2426": ("exports", "val_tracking_2426_pitchers.csv"),
    "val_pi90": ("exports", "val_pi90_backtest.csv"),
}


def _data_mtime_key():
    return tuple(
        (k, os.path.getmtime(os.path.join(ROOT, *parts)) if os.path.exists(os.path.join(ROOT, *parts)) else 0.0)
        for k, parts in DATA_FILES.items()
    )


@st.cache_data
def load_data(cache_key):
    out = {}
    for k, parts in DATA_FILES.items():
        p = os.path.join(ROOT, *parts)
        out[k] = pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    return out


def _norm_txt(val):
    s = unicodedata.normalize("NFKD", str(val or ""))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def _match_search_ids(df_sub, query):
    tokens = [_norm_txt(t).strip() for t in str(query or "").split(",") if t.strip()]
    if not tokens or len(df_sub) == 0:
        return set()
    names_norm = df_sub["name_en"].map(_norm_txt)
    hit = pd.Series(False, index=df_sub.index)
    for tok in tokens:
        hit = hit | names_norm.str.contains(tok, regex=False)
    return set(df_sub.loc[hit, "mlbam_id"].astype(int).tolist())


def _style_highlight_table(df_disp, hit_mask):
    if not any(hit_mask):
        return df_disp
    mask_list = list(hit_mask)
    return df_disp.style.apply(
        lambda row: [
            "background-color: #FEF3C7; color: #92400E; font-weight: 700;" if mask_list[row.name] else ""
            for _ in row
        ],
        axis=1,
    )


PIT_PCT_SPECS = [
    ("pred_kbo_fip_minus", False, "예상 KBO FIP-", lambda v: f"{v:.1f}"),
    ("pred_kbo_k_pct", True, "예상 KBO K%", lambda v: f"{v:.1f}%"),
    ("pred_kbo_bb_pct", False, "예상 KBO BB%", lambda v: f"{v:.1f}%"),
    ("fb_velo_kmh", True, "주력 직구 구속", lambda v: f"{v:.1f}km"),
    ("fb_spin_rpm", True, "직구 회전수", lambda v: f"{int(round(v)):,}"),
    ("fb_ivb_in", True, "직구 수직 무브", lambda v: f"{v:+.1f}in"),
    ("avg_ext_ft", True, "익스텐션", lambda v: f"{v:.2f}ft"),
    ("ip_per_start", True, "미국 IP/GS", lambda v: f"{v:.2f}이닝"),
    ("best_sec_whiff_pct", True, "변화구 헛스윙%", lambda v: f"{v:.1f}%"),
]
BAT_PCT_SPECS = [
    ("pre_ops_plus", True, "미국 보정 OPS+", lambda v: f"{v:.1f}"),
    ("pred_kbo_k_pct", False, "예상 KBO K%(컨택)", lambda v: f"{v:.1f}%"),
    ("pred_kbo_bb_pct", True, "예상 KBO BB%(선구안)", lambda v: f"{v:.1f}%"),
    ("pred_kbo_iso", True, "예상 KBO ISO(장타)", lambda v: f"{v:.3f}"),
    ("avg_ev_kmh", True, "평균 타구속도", lambda v: f"{v:.1f}km"),
    ("max_ev_kmh", True, "최고 타구속도", lambda v: f"{v:.1f}km"),
    ("hard_hit_pct", True, "강한 타구(HardHit)", lambda v: f"{v:.1f}%"),
    ("barrel_pct", True, "정타 배럴(Barrel)", lambda v: f"{v:.1f}%"),
]


def _add_top_pct_cols(df_in, specs, group_ivb_by_fb=False):
    out = df_in.copy()
    for col, higher_better, _, _ in specs:
        if col not in out.columns:
            continue
        s = pd.to_numeric(out[col], errors="coerce")
        if group_ivb_by_fb and col == "fb_ivb_in" and "primary_fb_type" in out.columns:
            # 포심은 높을수록(라이징), 싱커/투심은 낮을수록(가라앉는 무브) 우수하도록 동일 구종 그룹 내 계산
            pct_s = pd.Series(pd.NA, index=out.index, dtype="Float64")
            for fb_t, idx in out.groupby("primary_fb_type").groups.items():
                sub = s.loc[idx]
                nv = int(sub.notna().sum())
                if nv == 0:
                    continue
                hb = False if fb_t in ("싱커", "투심") else True
                br = sub.rank(ascending=not hb, method="min")
                pct_s.loc[idx] = (br / nv * 100.0).clip(lower=1.0, upper=100.0).round(0)
            out[f"{col}__top_pct"] = pct_s
            continue
        n_valid = int(s.notna().sum())
        if n_valid == 0:
            out[f"{col}__top_pct"] = pd.NA
            continue
        best_rank = s.rank(ascending=not higher_better, method="min")
        out[f"{col}__top_pct"] = (best_rank / n_valid * 100.0).clip(lower=1.0, upper=100.0).round(0)
    return out


def _fmt_top_pct(val):
    return f"상위 {int(round(float(val)))}%" if pd.notna(val) else "-"


def _pct_card_html(row, specs, pool_label, pool_n):
    rows_html = []
    fb_t = str(row.get("primary_fb_type") or "직구")
    for col, _, label, fmt_fn in specs:
        val = row.get(col)
        tp = row.get(f"{col}__top_pct")
        disp_lbl = f"직구 수직무브({fb_t}내)" if col == "fb_ivb_in" else label
        val_txt = fmt_fn(float(val)) if pd.notna(val) else "-"
        if pd.notna(tp):
            p = int(round(float(tp)))
            bar_w = max(4, min(100, 101 - p))
            if p <= 15:
                bar_col, bg, fg = "#DC2626", "#FEE2E2", "#991B1B"
            elif p <= 35:
                bar_col, bg, fg = "#EA580C", "#FFEDD5", "#9A3412"
            elif p <= 65:
                bar_col, bg, fg = "#64748B", "#F1F5F9", "#334155"
            else:
                bar_col, bg, fg = "#2563EB", "#DBEAFE", "#1E40AF"
            badge_txt = f"상위 {p}%"
        else:
            bar_w, bar_col, bg, fg, badge_txt = 0, "#CBD5E1", "#F1F5F9", "#94A3B8", "-"
        rows_html.append(
            f'<div class="pct-row">'
            f'<span class="pct-label">{html.escape(disp_lbl)}</span>'
            f'<span class="pct-val">{html.escape(val_txt)}</span>'
            f'<div class="pct-track"><div class="pct-fill" style="width:{bar_w}%;background:{bar_col};"></div></div>'
            f'<span class="pct-badge" style="background:{bg};color:{fg};">{badge_txt}</span>'
            f'</div>'
        )
    sub_hint = "빨강 상위 15%↑ · 주황 상위 35%↑ · 회색 중위 · 파랑 하위" + (
        " (싱커 IVB는 낮을수록 상위)" if pool_label == "투수" else ""
    )
    return (
        f'<div class="pct-card">'
        f'<div class="pct-card-head">'
        f'<span>📊 전체 {html.escape(pool_label)} 후보 {pool_n}명 중 지표별 상위 %</span>'
        f'<span class="pct-card-sub">{sub_hint}</span>'
        f'</div>'
        f'<div class="pct-grid">{"".join(rows_html)}</div>'
        f'</div>'
    )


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
D = load_data(_data_mtime_key())

st.markdown(
    """
    <div class="hero-banner">
      <h1>⚾ KBO Foreign Scouting — 2027 외국인 영입 보드 (MLB/AAA → KBO)</h1>
      <p>KBO 공식 기록실(2015~2026) · MLB Stats API(2012~2026 MLB·AAA·AA, 실시간 40인 로스터 · 수비 포지션) · Baseball Savant 2026 AAA/MLB 트래킹(RPM·무브먼트·선발 체력·타구속도/방향)을 SQL과 경험적 베이즈로 통합했습니다.</p>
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
    "🎯 2027 투수 영입 보드",
    "🏏 2027 타자 영입 보드",
    "📊 PCL·IL & KBO 리그 환경",
    "🔬 검증 & 현역 대조 (2026 블라인드)",
])

# ------------------------------------------------------------------ Tab 1: 투수 보드
with tab1:
    df = _add_top_pct_cols(D["cand_p"], PIT_PCT_SPECS, group_ivb_by_fb=True)
    ars_all = D["ars_p"]

    st.markdown(
        f'<div class="section-note">'
        f'<b>2027 확장 후보 풀 {len(df)}명</b> (2024~2026 미국 성적 · 선발 · 스윙맨 · 2026 불펜 전환 과거 선발 포함) 중 기본값으로 '
        f'<b>신규 외인 연봉 상한(100만$)권인 FA·방출·비MLB 및 마이너 4A 계약</b> 선수를 표시합니다(MLB 40인 로스터 · 고액 MLB 베테랑 FA는 상단 필터에서 원클릭 추가). '
        f'즉시 투입 가능한 검증 선발만 추리려면 <b>선발 체력·역할</b> 필터에서 <code>이닝이터</code>·<code>선발 적합</code>만 남겨 보세요.'
        f'</div>',
        unsafe_allow_html=True,
    )

    avail_tiers_p = [t for t in TIER_ORDER if t in set(df["roster_tier"])]
    default_tiers_p = [t for t in DEFAULT_TIERS if t in avail_tiers_p] or avail_tiers_p
    avail_stamina = [s for s in STAMINA_ORDER if "stamina_grade" in df.columns and s in set(df["stamina_grade"].dropna())]
    default_stamina = [s for s in DEFAULT_STAMINA if s in avail_stamina] or avail_stamina
    all_pitch_tags = sorted({
        tok.strip()
        for s in df["pitch_types"].dropna()
        for tok in str(s).split(",")
        if tok.strip()
    })

    # 핵심 필터 4개 전면 배치 (로스터 · 선발 체력/역할 · 투구 손 · 직구 구속)
    f1, f2, f3, f4 = st.columns([2.0, 2.2, 0.85, 1.15])
    sel_tiers_p = f1.multiselect("로스터·계약 상태 (영입 현실성)", avail_tiers_p, default=default_tiers_p, key="p_tier")
    sel_stamina = (
        f2.multiselect(
            "선발 체력·역할 (미국 IP/GS 기준)",
            avail_stamina,
            default=default_stamina,
            key="p_stam",
            help="미국 4.3~5.0이닝 순수 선발은 KBO 5.5~6이닝급(페디·하트·반즈 구간). 검증 선발만 보려면 '선발 전환·스윙맨'과 '불펜 전환'을 해제하세요.",
        )
        if avail_stamina else []
    )
    sel_hand_p = f3.multiselect("투구 손", sorted(df["hand_ko"].dropna().unique()), default=sorted(df["hand_ko"].dropna().unique()), key="p_hand")
    min_velo = f4.slider("최소 직구 구속 (km/h)", 135.0, 156.0, 135.0, 0.5, key="p_velo")

    q_p = st.text_input(
        "🔎 투수 검색 (예상 KBO FIP- 차트 · 순위표 하이라이트)",
        placeholder="예: Richardson, Davis Daniel, Velasquez (쉼표로 여러 명 동시 비교 가능)",
        key="p_search",
    ).strip()

    avail_pi90_p = sorted(df["pi90_signal"].dropna().unique()) if "pi90_signal" in df.columns else []
    with st.expander("⚙️ 세부 조건 필터 (90% 구간 확률·이탈 신호 · 미국 IP/GS · 직구 RPM · 나이 · K%/BB% · 보유 구종)", expanded=False):
        s1, s2, s3 = st.columns(3)
        min_ip_gs = s1.slider("최소 미국 선발당 이닝 (IP/GS)", 0.0, 6.0, 0.0, 0.1, key="p_ipgs")
        min_rpm = s2.slider("최소 주력 직구 RPM", 1800, 2500, 1800, 50, key="p_rpm")
        max_age = s3.slider("최대 나이", 23, 39, 39, key="p_age")
        c1, c2, c3 = st.columns(3)
        min_k = c1.slider("최소 예상 KBO K% (%)", 14.0, 28.0, 14.0, 0.5, key="p_k")
        max_bb = c2.slider("최대 예상 KBO BB% (%)", 6.0, 14.0, 14.0, 0.5, key="p_bb")
        min_prob_avg = c3.slider("최소 KBO 평균 이상(FIP-≤100) 확률 (%)", 0, 90, 0, 5, key="p_prob")
        c4, c5, c6 = st.columns(3)
        sel_pi90_p = c4.multiselect("90% 구간 이탈 신호", avail_pi90_p, default=avail_pi90_p, key="p_pi90") if avail_pi90_p else []
        req_pitches = c5.multiselect("보유 구종 포함 (5%↑)", all_pitch_tags, default=[], key="p_pitch")
        arch_p = c6.multiselect("투수 유형", sorted(df["archetype"].unique()), default=sorted(df["archetype"].unique()), key="p_arch")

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
    if avail_pi90_p:
        mask = mask & df["pi90_signal"].isin(sel_pi90_p)
    if "prob_kbo_above_avg" in df.columns:
        mask = mask & (df["prob_kbo_above_avg"].fillna(0.0) >= min_prob_avg)
    if "ip_per_start" in df.columns:
        mask = mask & (df["ip_per_start"].fillna(99.0) >= min_ip_gs)
    if "fb_spin_rpm" in df.columns:
        mask = mask & (df["fb_spin_rpm"].fillna(9999.0) >= min_rpm)
    if req_pitches:
        mask = mask & df["pitch_types"].fillna("").apply(lambda s: all(p in s for p in req_pitches))
    f = df[mask].copy()

    n_fa = int((f["roster_tier"] == "FA·방출·비MLB").sum())
    n_ie = int((f["stamina_grade"] == "이닝이터 (미국 5.0+)").sum()) if "stamina_grade" in f.columns else 0
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("조건 충족 후보", f"{len(f)}명", f"전체 {len(df)}명 중 · FA/방출 {n_fa}명")
    k2.metric(
        "이닝이터 (미국 5.0+)",
        f"{n_ie}명",
        f"평균 미국 IP/GS {f['ip_per_start'].mean():.2f}" if len(f) and "ip_per_start" in f.columns and f["ip_per_start"].notna().any() else "26년 0선발 (불펜 전환)",
    )
    k3.metric(
        "평균 직구 구속 · RPM",
        f"{f['fb_velo_kmh'].mean():.1f} km/h" if len(f) and f["fb_velo_kmh"].notna().any() else "-",
        f"{f['fb_spin_rpm'].mean():.0f} RPM" if len(f) and "fb_spin_rpm" in f.columns and f["fb_spin_rpm"].notna().any() else "-",
    )
    k4.metric("평균 예상 KBO FIP-", f"{f['pred_kbo_fip_minus'].mean():.1f}" if len(f) else "-", "낮을수록 우수 (100=평균)")

    hit_ids_p = _match_search_ids(f, q_p)
    if q_p:
        all_hit_p = _match_search_ids(df, q_p)
        if hit_ids_p:
            matched_p = f[f["mlbam_id"].isin(hit_ids_p)]
            preview = ", ".join(f"{r['name_en']}(#{int(r['rank'])}, FIP- {r['pred_kbo_fip_minus']:.1f})" for _, r in matched_p.head(5).iterrows())
            extra_out = len(all_hit_p - hit_ids_p)
            extra_txt = f" · 현재 필터 밖 {extra_out}명 별도 존재" if extra_out > 0 else ""
            st.success(f"⭐ 검색 하이라이트 {len(hit_ids_p)}명: {preview}{extra_txt} — 차트와 순위표 최상단에 강조 표시했습니다.")
        elif all_hit_p:
            out_df = df[df["mlbam_id"].isin(all_hit_p)]
            out_txt = ", ".join(f"{r['name_en']}({r['roster_tier']} · {r.get('stamina_grade', '-')})" for _, r in out_df.head(5).iterrows())
            st.warning(f"현재 필터 조건에서는 '{q_p}' 검색 결과가 없지만, 전체 풀({len(df)}명)에 {len(all_hit_p)}명이 있습니다: {out_txt} (상단 로스터·체력 필터를 넓히면 표시됩니다.)")
        else:
            st.info(f"'{q_p}'에 해당하는 투수가 전체 {len(df)}명 후보 풀에 없습니다.")

    if len(f) > 0:
        top = f.head(15).copy()
        if hit_ids_p:
            hits_chart = f[f["mlbam_id"].isin(hit_ids_p)].head(10)
            top = (
                pd.concat([top, hits_chart], ignore_index=True)
                .drop_duplicates(subset=["mlbam_id"], keep="first")
                .sort_values("pred_kbo_fip_minus", ascending=True)
                .reset_index(drop=True)
            )
        top["_hit"] = top["mlbam_id"].isin(hit_ids_p)
        top["fb_hover"] = [
            f"{v:.1f} km/h({_fmt_top_pct(vp)})"
            + (f" · {r:.0f} RPM({_fmt_top_pct(rp)})" if pd.notna(r) else "")
            + (f" · IVB {iv:+.1f}in({_fmt_top_pct(ip_iv)})" if pd.notna(iv) else "")
            if pd.notna(v) else "-"
            for v, vp, r, rp, iv, ip_iv in zip(
                top["fb_velo_kmh"], top["fb_velo_kmh__top_pct"],
                top["fb_spin_rpm"], top["fb_spin_rpm__top_pct"],
                top["fb_ivb_in"], top["fb_ivb_in__top_pct"],
            )
        ]
        top["ip_hover"] = [
            f"평균 {ip:.2f}이닝/선발 ({_fmt_top_pct(ipp)})" if pd.notna(ip) else str(sg)
            for ip, ipp, sg in zip(top["ip_per_start"], top["ip_per_start__top_pct"], top["stamina_grade"])
        ]
        top["fip_pct_hover"] = [_fmt_top_pct(p) for p in top["pred_kbo_fip_minus__top_pct"]]
        cat_y_p = top["name_en"].tolist()[::-1]
        fig = go.Figure()
        dim_alpha = 0.38 if hit_ids_p else 1.0
        for tier_name in TIER_ORDER:
            sub = top[(top["roster_tier"] == tier_name) & (~top["_hit"])]
            if len(sub) == 0:
                continue
            fig.add_trace(go.Scatter(
                x=sub["pred_kbo_fip_minus"], y=sub["name_en"],
                mode="markers",
                opacity=dim_alpha,
                marker=dict(size=10, color=TIER_COLORS.get(tier_name, "#1d4ed8"), line=dict(width=1.5, color="#FFFFFF")),
                error_x=dict(
                    type="data", symmetric=False,
                    array=sub["fip_minus_hi90"] - sub["pred_kbo_fip_minus"],
                    arrayminus=sub["pred_kbo_fip_minus"] - sub["fip_minus_lo90"],
                    color="rgba(148,163,184,0.45)" if hit_ids_p else "rgba(148,163,184,0.65)",
                    thickness=2,
                ),
                customdata=sub[["hand_ko", "fb_hover", "ip_hover", "current_org", "prob_kbo_above_avg", "pi90_signal", "fip_pct_hover"]].to_numpy(),
                hovertemplate=(
                    "<b>%{y}</b> (%{customdata[0]})<br>"
                    "예상 KBO FIP-: %{x:.1f} (후보 %{customdata[6]} · 평균 이상 확률 %{customdata[4]:.0f}%)<br>"
                    "90% 구간 신호: %{customdata[5]}<br>"
                    "직구: %{customdata[1]}<br>"
                    "미국 선발 체력: %{customdata[2]}<br>"
                    "소속: %{customdata[3]}<extra>" + tier_name + "</extra>"
                ),
                name=tier_name,
            ))
        sub_hit = top[top["_hit"]]
        if len(sub_hit) > 0:
            for nm in sub_hit["name_en"]:
                idx_y = cat_y_p.index(nm)
                fig.add_hrect(
                    y0=idx_y - 0.44, y1=idx_y + 0.44,
                    fillcolor="rgba(254, 243, 199, 0.65)", line_color="rgba(217, 119, 6, 0.35)",
                    line_width=1, layer="below",
                )
            fig.add_trace(go.Scatter(
                x=sub_hit["pred_kbo_fip_minus"], y=sub_hit["name_en"],
                mode="markers+text",
                text=[f"  ★ #{int(rk)} ({fp:.1f} · {tp})" for rk, fp, tp in zip(sub_hit["rank"], sub_hit["pred_kbo_fip_minus"], sub_hit["fip_pct_hover"])],
                textposition="top center",
                textfont=dict(size=11, color="#92400E"),
                marker=dict(symbol="star", size=16, color="#F59E0B", line=dict(width=2, color="#92400E")),
                error_x=dict(
                    type="data", symmetric=False,
                    array=sub_hit["fip_minus_hi90"] - sub_hit["pred_kbo_fip_minus"],
                    arrayminus=sub_hit["pred_kbo_fip_minus"] - sub_hit["fip_minus_lo90"],
                    color="#D97706", thickness=3.5,
                ),
                customdata=sub_hit[["hand_ko", "fb_hover", "ip_hover", "current_org", "prob_kbo_above_avg", "pi90_signal", "roster_tier", "fip_pct_hover"]].to_numpy(),
                hovertemplate=(
                    "<b>⭐ %{y}</b> (%{customdata[0]})<br>"
                    "예상 KBO FIP-: %{x:.1f} (후보 %{customdata[7]} · 평균 이상 확률 %{customdata[4]:.0f}%)<br>"
                    "90% 구간 신호: %{customdata[5]}<br>"
                    "직구: %{customdata[1]}<br>"
                    "미국 선발 체력: %{customdata[2]}<br>"
                    "소속: %{customdata[3]}<extra>⭐ 검색 · %{customdata[6]}</extra>"
                ),
                name="⭐ 검색 하이라이트",
            ))
        fig.add_vline(x=100, line_dash="dash", line_color="#64748b", annotation_text="KBO 평균(100)")
        fig.update_layout(
            title="상위 15명 + 검색 하이라이트 예상 KBO FIP- [90% 구간]" if len(sub_hit) > 0 else "상위 15명 예상 KBO FIP- [90% 구간]",
            yaxis=dict(categoryorder="array", categoryarray=cat_y_p),
            xaxis_title="예상 KBO FIP- (낮을수록 우수)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        chart_h = max(430, 27 * len(top) + 85) if len(sub_hit) > 0 else 430
        st.plotly_chart(_style_plotly(fig, height=chart_h), width="stretch")

        tbl_p = f.copy()
        tbl_p["_hit"] = tbl_p["mlbam_id"].isin(hit_ids_p)
        if hit_ids_p:
            tbl_p = tbl_p.sort_values(["_hit", "rank"], ascending=[False, True]).reset_index(drop=True)
            tbl_p["name_disp"] = [f"⭐ {nm}" if h else nm for nm, h in zip(tbl_p["name_en"], tbl_p["_hit"])]
        else:
            tbl_p = tbl_p.reset_index(drop=True)
            tbl_p["name_disp"] = tbl_p["name_en"]
        tbl_p["fip_range"] = [
            f"{p:.1f}  [{lo:.0f}~{hi:.0f}]"
            for p, lo, hi in zip(tbl_p["pred_kbo_fip_minus"], tbl_p["fip_minus_lo90"], tbl_p["fip_minus_hi90"])
        ]
        show_cols = [
            "rank", "pred_kbo_fip_minus__top_pct", "name_disp", "hand_ko", "debut_age", "roster_tier",
            "fip_range", "prob_kbo_above_avg", "pi90_signal",
            "fb_velo_kmh", "fb_spin_rpm", "fb_ivb_in",
            "ip_per_start", "stamina_grade", "current_org",
        ]
        disp_p = tbl_p[show_cols].rename(columns={
            "rank": "순위", "pred_kbo_fip_minus__top_pct": "상위%", "name_disp": "선수", "hand_ko": "투구", "debut_age": "나이",
            "roster_tier": "로스터 상태", "fip_range": "예상 FIP- [90%]",
            "prob_kbo_above_avg": "평균↑ 확률", "pi90_signal": "90% 구간 신호",
            "fb_velo_kmh": "직구(km/h)", "fb_spin_rpm": "직구 RPM", "fb_ivb_in": "직구 IVB(in)",
            "ip_per_start": "미국 IP/GS", "stamina_grade": "선발 체력·역할", "current_org": "현 소속",
        })
        st.dataframe(
            _style_highlight_table(disp_p, tbl_p["_hit"]),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "상위%": st.column_config.NumberColumn(width="small", format="상위 %d%%"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "평균↑ 확률": st.column_config.NumberColumn(format="%.0f%%"),
                "직구(km/h)": st.column_config.NumberColumn(format="%.1f"),
                "직구 RPM": st.column_config.NumberColumn(format="%.0f"),
                "직구 IVB(in)": st.column_config.NumberColumn(format="%+.1f"),
                "미국 IP/GS": st.column_config.NumberColumn(format="%.2f"),
            },
        )
        st.download_button(
            "📥 필터링된 투수 전체 스카우팅 보드 CSV 다운로드 (RPM·무브·체력·강점/단점 포함)",
            data=f.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2027_pitchers_filtered.csv",
            mime="text/csv",
            key="dl_p",
        )

        st.markdown("### 🔎 투수 상세 스카우팅 리포트 (구위 · 무브먼트 · 선발 체력)")
        p_opts = tbl_p["name_en"].tolist()
        if st.session_state.get("_prev_p_search") != q_p:
            st.session_state["_prev_p_search"] = q_p
            if hit_ids_p and p_opts:
                st.session_state["p_sel"] = p_opts[0]
        sel_p = st.selectbox("상세 리포트를 볼 투수 선택", p_opts, key="p_sel", label_visibility="collapsed")
        row = f[f["name_en"] == sel_p].iloc[0]
        age_str = f"{int(round(row['debut_age']))}세" if pd.notna(row["debut_age"]) else "-"
        meta_p = f"{row['hand_ko']} · {age_str} · {row['archetype']} · {row.get('stamina_grade', '-')} · 현 소속: {row['current_org']}"
        st.markdown(_player_header_html(row["name_en"], meta_p, row["roster_tier"], row["kbo_feasibility"]), unsafe_allow_html=True)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric(
            f"예상 KBO FIP- ({_fmt_top_pct(row.get('pred_kbo_fip_minus__top_pct'))})",
            f"{row['pred_kbo_fip_minus']:.1f}",
            f"[{row['fip_minus_lo90']:.0f}~{row['fip_minus_hi90']:.0f}] · 평균↑ {row['prob_kbo_above_avg']:.0f}% · 에이스 {row['prob_kbo_ace']:.0f}%",
        )
        velo_main = f"{row['fb_velo_kmh']:.1f} km/h" if pd.notna(row["fb_velo_kmh"]) else "-"
        rpm_sub = (
            f"{row['primary_fb_type']}({_fmt_top_pct(row.get('fb_velo_kmh__top_pct'))}) · {int(round(row['fb_spin_rpm'])):,} RPM({_fmt_top_pct(row.get('fb_spin_rpm__top_pct'))})"
            if pd.notna(row.get("fb_spin_rpm")) else "-"
        )
        m2.metric("주력 직구 구속 · 회전", velo_main, rpm_sub)
        ivb_main = f"IVB {row['fb_ivb_in']:+.1f} in" if pd.notna(row.get("fb_ivb_in")) else "-"
        hb_sub = (
            f"{_fmt_top_pct(row.get('fb_ivb_in__top_pct'))} · HB {row['fb_hb_arm_in']:+.1f}in · Ext {row['avg_ext_ft']:.2f}ft({_fmt_top_pct(row.get('avg_ext_ft__top_pct'))})"
            if pd.notna(row.get("fb_hb_arm_in")) else "-"
        )
        m3.metric("직구 무브먼트 · 익스텐션", ivb_main, hb_sub)
        gs_cur = row.get("gs_latest") if pd.notna(row.get("gs_latest")) else row.get("gs_2025")
        ip_cur = row.get("ip_latest") if pd.notna(row.get("ip_latest")) else row.get("ip_2025")
        g_cur = row.get("g_latest") if pd.notna(row.get("g_latest")) else row.get("g_2025")
        ip_main = (
            f"{row['ip_per_start']:.2f} 이닝/선발" if pd.notna(row.get("ip_per_start"))
            else ("0선발 (불펜 전환)" if pd.notna(gs_cur) and int(gs_cur) == 0 else "-")
        )
        pc_sub = (
            f"{_fmt_top_pct(row.get('ip_per_start__top_pct'))} · 평균 {row['pitches_per_start']:.0f}구 (최대 {int(row['max_pitches_start'])}구)"
            if pd.notna(row.get("pitches_per_start"))
            else (
                f"2026 {float(ip_cur):.1f}IP · 3년 {int(row['gs_3y_tot'])}선발"
                if pd.notna(ip_cur) and pd.notna(row.get("gs_3y_tot")) else "-"
            )
        )
        m4.metric("미국 선발 체력 (IP/GS)", ip_main, pc_sub)
        st.markdown(_pct_card_html(row, PIT_PCT_SPECS, "투수", len(df)), unsafe_allow_html=True)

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
                    title=f"2026 {lvl} 구종 무브먼트 맵 ({tot_tr:,}구 · 원 크기 = 구사율)",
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
            ip_cur_s = f"{float(ip_cur):.1f}" if pd.notna(ip_cur) else "-"
            gs_cur_s = f"{int(gs_cur)}" if pd.notna(gs_cur) else "-"
            g_cur_s = f"{int(g_cur)}" if pd.notna(g_cur) else "-"
            gs3y_s = f"{int(row['gs_3y_tot'])}" if pd.notna(row.get("gs_3y_tot")) else "-"
            ip3y_s = f"{row['ip_3y_avg']:.1f}" if pd.notna(row.get("ip_3y_avg")) else "-"
            stamina_items = (
                f"2026 시즌 {ip_cur_s}이닝 ({gs_cur_s}선발 / {g_cur_s}경기) · "
                f"5이닝+ 등판 {p5_txt} · 6이닝+ {p6_txt} · 85구+ {p85_txt} · "
                f"후반(70구+ vs 1~25구) 직구 구속 변화: {lv_txt} · "
                f"최근 3년(2024~26) 누적 {gs3y_s}선발 · 시즌 평균 {ip3y_s}이닝"
            )
            pi90_box = (
                _scout_box_html("scout-neu", f"📐 90% 예측 구간 · 이탈 신호 ({row.get('pi90_signal', '-')})", row["pi90_detail"])
                if pd.notna(row.get("pi90_detail")) else ""
            )
            st.markdown(
                pi90_box
                + _scout_box_html("scout-neu", f"🔋 선발 체력 · 내구성 ({row.get('stamina_grade', '-')})", stamina_items)
                + _scout_box_html("scout-pro", "✅ 강점", row["scouting_pros"])
                + _scout_box_html("scout-con", "⚠️ 단점 · 리스크", row["scouting_cons"])
                + _scout_box_html("scout-tip", "🔧 보완 포인트 (코칭 · KBO 적응)", row["improvement_plan"]),
                unsafe_allow_html=True,
            )
            tx_line = f"{row['last_tx_date']} · {row['last_tx_desc']}" if str(row["last_tx_desc"]).strip() else "최근 이동 기록 없음"
            pcl_p_pct = (row["pcl_share"] if pd.notna(row.get("pcl_share")) else 0.0) * 100
            st.markdown(
                f'<div class="meta-strip">'
                f'<b>미국 환경</b>: PCL {pcl_p_pct:.0f}% · MLB {row["mlb_share"]*100:.0f}% · 원시 ERA {row["pre_era_raw"]:.2f} (미국 FIP- {row["pre_fip_minus"]:.0f})<br/>'
                f'<b>최근 이동</b>: {html.escape(tx_line)}<br/>'
                f'<b>과거 유사 KBO 외인 Top 3</b>: {html.escape(str(row["kbo_comps"]))}'
                f'</div>',
                unsafe_allow_html=True,
            )
    else:
        st.info("조건을 만족하는 투수 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 2: 타자 보드
with tab2:
    dfb = _add_top_pct_cols(D["cand_b"], BAT_PCT_SPECS)
    st.markdown(
        '<div class="warn-note">'
        '<b>검증 원칙에 따른 표시 기준</b>: 외국인 타자는 구단 선발 편향(range restriction) 때문에 종합 <code>OPS+</code> 예측이 기준선(RMSE 28.5)을 넘지 못했습니다. '
        '대신 강하게 검증된 <b>삼진율(r = +0.604) · 볼넷률(r = +0.312) 전환 + PCL 보정 OPS+</b>에 '
        '<b>2026 AAA/MLB 타구 속도(EV·HardHit%·Barrel%) · 타구 방향(Pull/Cent/Oppo%) · 실제 수비 포지션/이닝</b>을 결합해 탐색합니다.'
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
    b_min_ops = b4.slider("최소 미국 보정 OPS+", 55, 140, 100, 5, key="b_ops")

    q_b = st.text_input(
        "🔎 타자 검색 (컨택/타구속도 차트 · 순위표 하이라이트)",
        placeholder="예: Hilliard, Severino, Castro (쉼표로 여러 명 동시 비교 가능)",
        key="b_search",
    ).strip()

    avail_pi90_b = sorted(dfb["pi90_signal"].dropna().unique()) if "pi90_signal" in dfb.columns else []
    with st.expander("⚙️ 세부 조건 필터 (90% 구간 신호 · 가능 포지션 · 타구속도 EV · 타구방향 · 나이 · K%/BB%)", expanded=False):
        s1, s2, s3 = st.columns(3)
        req_play_pos = s1.multiselect("소화 가능 포지션 포함 (45이닝+)", all_play_pos, default=[], key="b_playpos")
        b_min_ev = s2.slider("최소 평균 타구속도 (km/h)", 125.0, 155.0, 125.0, 1.0, key="b_ev")
        avail_spray = sorted(dfb["spray_type"].dropna().unique()) if "spray_type" in dfb.columns else []
        sel_spray = s3.multiselect("타구 방향 성향", avail_spray, default=avail_spray, key="b_spray") if avail_spray else []
        c1, c2, c3, c4 = st.columns(4)
        b_age = c1.slider("최대 나이", 23, 37, 37, key="b_age")
        b_max_k = c2.slider("최대 예상 KBO K% (%)", 14.0, 35.0, 35.0, 0.5, key="b_k")
        b_min_bb = c3.slider("최소 예상 KBO BB% (%)", 3.0, 14.0, 3.0, 0.5, key="b_bb")
        sel_arch_b = c4.multiselect("타자 유형", sorted(dfb["archetype"].unique()), default=sorted(dfb["archetype"].unique()), key="b_arch")
        sel_pi90_b = st.multiselect("90% 구간 이탈 신호", avail_pi90_b, default=avail_pi90_b, key="b_pi90") if avail_pi90_b else []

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
    if avail_pi90_b:
        bmask = bmask & dfb["pi90_signal"].isin(sel_pi90_b)
    if "avg_ev_kmh" in dfb.columns:
        bmask = bmask & (dfb["avg_ev_kmh"].fillna(999.0) >= b_min_ev)
    if avail_spray and len(sel_spray) < len(avail_spray):
        bmask = bmask & dfb["spray_type"].isin(sel_spray)
    if req_play_pos:
        bmask = bmask & dfb["playable_positions"].fillna("").apply(
            lambda s: any(p in s.split(",") for p in req_play_pos)
        )
    fb = dfb[bmask].copy()

    nb_fa = int((fb["roster_tier"] == "FA·방출·비MLB").sum())
    bk1, bk2, bk3, bk4 = st.columns(4)
    bk1.metric("조건 충족 후보", f"{len(fb)}명", f"전체 {len(dfb)}명 중 · FA/방출 {nb_fa}명")
    bk2.metric(
        "평균 타구속도 (EV)",
        f"{fb['avg_ev_kmh'].mean():.1f} km/h" if len(fb) and "avg_ev_kmh" in fb.columns and fb["avg_ev_kmh"].notna().any() else "-",
        f"HardHit {fb['hard_hit_pct'].mean():.1f}%" if len(fb) and "hard_hit_pct" in fb.columns and fb["hard_hit_pct"].notna().any() else "-",
    )
    bk3.metric(
        "평균 당겨치기 (Pull%)",
        f"{fb['pull_pct'].mean():.1f}%" if len(fb) and "pull_pct" in fb.columns and fb["pull_pct"].notna().any() else "-",
        f"Pull-Air {fb['pull_air_pct'].mean():.1f}%" if len(fb) and "pull_air_pct" in fb.columns and fb["pull_air_pct"].notna().any() else "-",
    )
    bk4.metric("평균 예상 KBO K%", f"{fb['pred_kbo_k_pct'].mean():.1f}%" if len(fb) else "-", "낮을수록 컨택 우수")

    hit_ids_b = _match_search_ids(fb, q_b)
    if q_b:
        all_hit_b = _match_search_ids(dfb, q_b)
        if hit_ids_b:
            matched_b = fb[fb["mlbam_id"].isin(hit_ids_b)]
            preview_b = ", ".join(f"{r['name_en']}(#{int(r['rank_us_ops_plus'])}, K% {r['pred_kbo_k_pct']:.1f}%)" for _, r in matched_b.head(5).iterrows())
            extra_out_b = len(all_hit_b - hit_ids_b)
            extra_txt_b = f" · 현재 필터 밖 {extra_out_b}명 별도 존재" if extra_out_b > 0 else ""
            st.success(f"⭐ 검색 하이라이트 {len(hit_ids_b)}명: {preview_b}{extra_txt_b} — 차트와 순위표 최상단에 강조 표시했습니다.")
        elif all_hit_b:
            out_dfb = dfb[dfb["mlbam_id"].isin(all_hit_b)]
            out_txt_b = ", ".join(f"{r['name_en']}({r['roster_tier']} · OPS+ {r['pre_ops_plus']:.0f})" for _, r in out_dfb.head(5).iterrows())
            st.warning(f"현재 필터 조건에서는 '{q_b}' 검색 결과가 없지만, 전체 풀({len(dfb)}명)에 {len(all_hit_b)}명이 있습니다: {out_txt_b} (상단 로스터·OPS+ 필터를 넓히면 표시됩니다.)")
        else:
            st.info(f"'{q_b}'에 해당하는 타자가 전체 {len(dfb)}명 후보 풀에 없습니다.")

    if len(fb) > 0:
        plot_b = fb.head(60).copy()
        if hit_ids_b:
            hits_b_chart = fb[fb["mlbam_id"].isin(hit_ids_b)].head(15)
            plot_b = pd.concat([plot_b, hits_b_chart], ignore_index=True).drop_duplicates(subset=["mlbam_id"], keep="first")
        plot_b["ops_top_lbl"] = [_fmt_top_pct(v) for v in plot_b["pre_ops_plus__top_pct"]]
        plot_b["k_top_lbl"] = [_fmt_top_pct(v) for v in plot_b["pred_kbo_k_pct__top_pct"]]
        plot_b["ev_top_lbl"] = [_fmt_top_pct(v) for v in plot_b["avg_ev_kmh__top_pct"]]
        base_b = plot_b[~plot_b["mlbam_id"].isin(hit_ids_b)] if hit_ids_b else plot_b
        fig_b = px.scatter(
            base_b if len(base_b) > 0 else plot_b, x="pred_kbo_k_pct", y="avg_ev_kmh",
            size="pre_ops_plus", color="pos_group",
            hover_name="name_en",
            hover_data=["primary_pos", "hand_ko", "debut_age", "roster_tier", "pre_ops_plus", "ops_top_lbl", "k_top_lbl", "ev_top_lbl", "prob_k_under22", "pi90_signal", "hard_hit_pct", "pull_pct", "current_org"],
            labels={
                "pred_kbo_k_pct": "예상 KBO K% (낮을수록 컨택 우수)",
                "avg_ev_kmh": "평균 타구속도 EV (km/h · 높을수록 강한 타구)",
                "pos_group": "주 포지션",
                "ops_top_lbl": "보정OPS+ 위치",
                "k_top_lbl": "컨택(K%) 위치",
                "ev_top_lbl": "타구속도 위치",
                "prob_k_under22": "K%≤22% 확률(%)",
                "pi90_signal": "90% 구간 신호",
            },
            title=(
                "상위 60명 + 검색 하이라이트 컨택(K%) vs 타구속도(EV) 분포"
                if hit_ids_b else
                "상위 60명 컨택(K%) vs 타구속도(EV) 분포 (색상 = 수비 포지션 · 원 크기 = 미국 보정 OPS+)"
            ),
        )
        if hit_ids_b:
            fig_b.update_traces(opacity=0.30)
            sub_hb = plot_b[plot_b["mlbam_id"].isin(hit_ids_b)]
            fig_b.add_trace(go.Scatter(
                x=sub_hb["pred_kbo_k_pct"], y=sub_hb["avg_ev_kmh"],
                mode="markers+text",
                text=[f"★ {nm} (#{int(rk)} · {op})" for nm, rk, op in zip(sub_hb["name_en"], sub_hb["rank_us_ops_plus"], sub_hb["ops_top_lbl"])],
                textposition="top center",
                textfont=dict(size=11, color="#92400E"),
                marker=dict(symbol="star", size=18, color="#F59E0B", line=dict(width=2, color="#92400E")),
                customdata=sub_hb[["primary_pos", "pre_ops_plus", "prob_k_under22", "pi90_signal", "current_org", "ops_top_lbl", "k_top_lbl", "ev_top_lbl"]].to_numpy(),
                hovertemplate=(
                    "<b>⭐ %{text}</b><br>"
                    "예상 KBO K%: %{x:.1f}% (후보 %{customdata[6]} · K≤22% 확률 %{customdata[2]:.0f}%)<br>"
                    "평균 EV: %{y:.1f} km/h (%{customdata[7]}) · 보정 OPS+ %{customdata[1]:.1f} (%{customdata[5]})<br>"
                    "90% 구간 신호: %{customdata[3]}<br>"
                    "포지션: %{customdata[0]} · 소속: %{customdata[4]}<extra>⭐ 검색 하이라이트</extra>"
                ),
                name="⭐ 검색 하이라이트",
            ))
        fig_b.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
        st.plotly_chart(_style_plotly(fig_b, height=410), width="stretch")

        tbl_b = fb.copy()
        tbl_b["_hit"] = tbl_b["mlbam_id"].isin(hit_ids_b)
        if hit_ids_b:
            tbl_b = tbl_b.sort_values(["_hit", "rank_us_ops_plus"], ascending=[False, True]).reset_index(drop=True)
            tbl_b["name_disp"] = [f"⭐ {nm}" if h else nm for nm, h in zip(tbl_b["name_en"], tbl_b["_hit"])]
        else:
            tbl_b = tbl_b.reset_index(drop=True)
            tbl_b["name_disp"] = tbl_b["name_en"]
        tbl_b["k_range"] = [
            f"{k:.1f}% [{lo:.0f}~{hi:.0f}]"
            for k, lo, hi in zip(tbl_b["pred_kbo_k_pct"], tbl_b["k_pct_lo90"], tbl_b["k_pct_hi90"])
        ]
        tbl_b["bb_range"] = [
            f"{b:.1f}% [{lo:.0f}~{hi:.0f}]"
            for b, lo, hi in zip(tbl_b["pred_kbo_bb_pct"], tbl_b["bb_pct_lo90"], tbl_b["bb_pct_hi90"])
        ]
        tbl_b["spray_str"] = [
            f"{p:.0f}/{c:.0f}/{o:.0f}%" if pd.notna(p) else "-"
            for p, c, o in zip(tbl_b["pull_pct"], tbl_b["cent_pct"], tbl_b["oppo_pct"])
        ]
        show_b = [
            "rank_us_ops_plus", "pre_ops_plus__top_pct", "name_disp", "primary_pos", "hand_ko", "debut_age", "roster_tier",
            "pre_ops_plus", "k_range", "bb_range", "prob_k_under22", "pi90_signal",
            "avg_ev_kmh", "hard_hit_pct", "spray_str", "current_org",
        ]
        disp_b = tbl_b[show_b].rename(columns={
            "rank_us_ops_plus": "순위", "pre_ops_plus__top_pct": "상위%", "name_disp": "선수", "primary_pos": "포지션",
            "hand_ko": "타석", "debut_age": "나이", "roster_tier": "로스터 상태",
            "pre_ops_plus": "보정OPS+", "k_range": "예상 K% [90%]", "bb_range": "예상 BB% [90%]",
            "prob_k_under22": "K≤22% 확률", "pi90_signal": "90% 구간 신호",
            "avg_ev_kmh": "평균EV(km/h)", "hard_hit_pct": "HardHit%",
            "spray_str": "Pull/Cent/Oppo", "current_org": "현 소속",
        })
        st.dataframe(
            _style_highlight_table(disp_b, tbl_b["_hit"]),
            hide_index=True,
            width="stretch",
            column_config={
                "순위": st.column_config.NumberColumn(width="small", format="%d"),
                "상위%": st.column_config.NumberColumn(width="small", format="상위 %d%%"),
                "포지션": st.column_config.TextColumn(width="small"),
                "나이": st.column_config.NumberColumn(width="small", format="%d"),
                "보정OPS+": st.column_config.NumberColumn(format="%.1f"),
                "K≤22% 확률": st.column_config.NumberColumn(format="%.0f%%"),
                "평균EV(km/h)": st.column_config.NumberColumn(format="%.1f"),
                "HardHit%": st.column_config.NumberColumn(format="%.1f%%"),
            },
        )
        st.download_button(
            "📥 필터링된 타자 전체 스카우팅 보드 CSV 다운로드 (EV·타구방향·수비이닝·강점/단점 포함)",
            data=fb.to_csv(index=False).encode("utf-8-sig"),
            file_name="kbo_2027_batters_filtered.csv",
            mime="text/csv",
            key="dl_b",
        )

        st.markdown("### 🔎 타자 상세 스카우팅 리포트 (타구속도 · 타구방향 · 수비 포지션)")
        b_opts = tbl_b["name_en"].tolist()
        if st.session_state.get("_prev_b_search") != q_b:
            st.session_state["_prev_b_search"] = q_b
            if hit_ids_b and b_opts:
                st.session_state["b_sel"] = b_opts[0]
        sel_b = st.selectbox("상세 리포트를 볼 타자 선택", b_opts, key="b_sel", label_visibility="collapsed")
        rb = fb[fb["name_en"] == sel_b].iloc[0]
        b_age_str = f"{int(round(rb['debut_age']))}세" if pd.notna(rb["debut_age"]) else "-"
        meta_b = (
            f"{rb['hand_ko']} · {b_age_str} · {rb.get('pos_group', '-')} ({rb.get('pos_summary', '-')}) · "
            f"{rb['archetype']} · 현 소속: {rb['current_org']}"
        )
        st.markdown(_player_header_html(rb["name_en"], meta_b, rb["roster_tier"], rb["kbo_feasibility"]), unsafe_allow_html=True)

        bm1, bm2, bm3, bm4 = st.columns(4)
        pcl_b_pct = (rb["pcl_share"] if pd.notna(rb.get("pcl_share")) else 0.0) * 100
        bm1.metric(
            f"미국 PCL보정 OPS+ ({_fmt_top_pct(rb.get('pre_ops_plus__top_pct'))})",
            f"{rb['pre_ops_plus']:.1f}",
            f"원시 OPS {rb['pre_ops_raw']:.3f} · PCL {pcl_b_pct:.0f}%",
        )
        bm2.metric(
            f"예상 KBO K% ({_fmt_top_pct(rb.get('pred_kbo_k_pct__top_pct'))})",
            f"{rb['pred_kbo_k_pct']:.1f}%",
            f"[{rb['k_pct_lo90']:.0f}~{rb['k_pct_hi90']:.0f}%] · BB {rb['pred_kbo_bb_pct']:.1f}%({_fmt_top_pct(rb.get('pred_kbo_bb_pct__top_pct'))})",
        )
        ev_main = f"{rb['avg_ev_kmh']:.1f} km/h" if pd.notna(rb.get("avg_ev_kmh")) else "-"
        ev_sub = (
            f"EV {_fmt_top_pct(rb.get('avg_ev_kmh__top_pct'))} · HardHit {rb['hard_hit_pct']:.1f}%({_fmt_top_pct(rb.get('hard_hit_pct__top_pct'))}) · Barrel {rb['barrel_pct']:.1f}%"
            if pd.notna(rb.get("hard_hit_pct")) else "-"
        )
        bm3.metric("타구 속도 (평균 EV)", ev_main, ev_sub)
        def_inn_cur = rb.get("def_innings_latest") if pd.notna(rb.get("def_innings_latest")) else rb.get("def_innings_2025", 0)
        fld_sub = (
            f"2026 수비 {float(def_inn_cur):.0f}이닝 · 수비율 {rb['def_fld_pct']:.3f}"
            if pd.notna(rb.get("def_fld_pct")) else f"2026 수비 {float(def_inn_cur):.0f}이닝"
        )
        bm4.metric(f"주 포지션: {rb.get('primary_pos', '-')}", rb.get("pos_group", "-"), fld_sub)
        st.markdown(_pct_card_html(rb, BAT_PCT_SPECS, "타자", len(dfb)), unsafe_allow_html=True)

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
                    title=f"2026 {rb.get('tracking_level', 'AAA')} 타구 방향 분포 ({int(rb['n_bip_tracked'])}타구 · {rb['spray_type']})",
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
            b_pi90_box = (
                _scout_box_html("scout-neu", f"📐 90% 예측 구간 · 이탈 신호 ({rb.get('pi90_signal', '-')})", rb["pi90_detail"])
                if pd.notna(rb.get("pi90_detail")) else ""
            )
            st.markdown(
                b_pi90_box
                + _scout_box_html("scout-pro", "✅ 강점", rb["scouting_pros"])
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
        '<b>왜 원시 성적을 그대로 비교하면 안 되나?</b> 최근 4년(2023~2026) 평균 OPS는 <b>PCL 0.803 vs IL 0.767 (+36포인트)</b> vs MLB 0.721입니다. '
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

    if len(D["park_hr"]) > 0:
        st.markdown("#### 🏟️ KBO 구단별 투수 피홈런(`HR/9`) 환경 (2019~2026 전체 투수)")
        pk = D["park_hr"].copy()
        fig_pk = px.bar(
            pk, x="team_name", y="hr9", text=pk["hr9"].map(lambda v: f"{v:.2f}"),
            color="hr_idx", color_continuous_scale=["#2563EB", "#94A3B8", "#DC2626"],
            title="구단별 평균 피홈런(HR/9) — 라팍(0.96)·문학(0.95) vs 잠실(0.70), +36% 격차",
            labels={"team_name": "구단", "hr9": "9이닝당 피홈런 (HR/9)", "hr_idx": "리그=100"},
        )
        fig_pk.update_traces(textposition="outside")
        fig_pk.update_coloraxes(showscale=False)
        fig_pk.update_yaxes(range=[0, max(float(pk["hr9"].max()) * 1.18, 1.1)])
        st.plotly_chart(_style_plotly(fig_pk, height=330), width="stretch")
        st.caption("참고: 미국 HR/9(r=−0.111)·GB%(r=+0.031)는 KBO HR/9로 전환되지 않아 3단계 FIP- 모델은 기각했습니다. 구장 HR 환경은 투수 영입 후 기대치 해석 맥락으로만 활용합니다.")

# ------------------------------------------------------------------ Tab 4: 검증 & 현역 대조
with tab4:
    val_view = st.segmented_control(
        "검증 보기",
        ["🆕 2026 KBO 완전 블라인드", "🔄 2027 재계약 진단 & 심화 검증", "🔎 2019~2025 역대·현역 대조", "📐 모델 비교 & 기각 가설"],
        default="🆕 2026 KBO 완전 블라인드",
        key="val_view",
        label_visibility="collapsed",
    ) or "🆕 2026 KBO 완전 블라인드"

    if val_view == "🆕 2026 KBO 완전 블라인드":
        vp26 = D["val26_p"].copy()
        vb26 = D["val26_b"].copy()
        if len(vp26) == 0 or len(vb26) == 0:
            st.info("2026 블라인드 검증 데이터가 없습니다. `python validate_kbo_2026.py`를 실행해 주세요.")
        else:
            st.markdown(
                '<div class="section-note">'
                '<b>Zero-Leakage 완전 블라인드 검증</b>: <b>2015~2025 데이터만으로 동결한 모델</b>과 2026 영입 보드 예측을 '
                '실제 <b>2026 KBO 정규시즌 신규 외국인(미국·MiLB 경력자)</b> 성적과 정면 채점했습니다. '
                '(미국 기록이 없는 일본·대만 아시아쿼터 및 NPB 직행 선수는 제외했습니다.)'
                '</div>',
                unsafe_allow_html=True,
            )
            vp_q = vp26[vp26["ip"] >= 40.0]
            vb_q = vb26[vb26["pa"] >= 100]
            p_rmse = float(((vp_q["fip_minus"] - vp_q["pred_kbo_fip_minus"]) ** 2).mean() ** 0.5)
            p_r = float(vp_q["fip_minus"].corr(vp_q["pred_kbo_fip_minus"]))
            p_bb_r = float(vp_q["act_bb_pct"].corr(vp_q["pred_kbo_bb_pct"]))
            b_k_r = float(vb_q["act_k_pct"].corr(vb_q["pred_kbo_k_pct"]))
            b_bb_r = float(vb_q["act_bb_pct"].corr(vb_q["pred_kbo_bb_pct"]))
            b_ops_rho = float(vb_q["ops_plus"].corr(vb_q["pre_ops_plus"], method="spearman"))

            vk1, vk2, vk3, vk4 = st.columns(4)
            vk1.metric(f"2026 투수 2단계 FIP- (n={len(vp_q)})", f"RMSE {p_rmse:.1f}", f"기준선 20.3 · r = {p_r:+.3f} · 구간 {vp_q['fip_in90'].mean()*100:.0f}%")
            vk2.metric("2026 투수 BB% 적중", f"r = {p_bb_r:+.3f}", f"MAE {(vp_q['act_bb_pct']-vp_q['pred_kbo_bb_pct']).abs().mean():.1f}%p · 구간 {vp_q['bb_in90'].mean()*100:.0f}%")
            vk3.metric(f"2026 타자 K% · BB% (n={len(vb_q)})", f"K% r = {b_k_r:+.3f}", f"BB% r = {b_bb_r:+.3f} · BB% 구간 {vb_q['bb_in90'].mean()*100:.0f}%")
            vk4.metric("2026 타자 보정 OPS+ 순위", f"ρ = {b_ops_rho:+.3f}", "보드 #23 힐리어드 .967 · #36 카스트로 .928")

            inc_small = st.checkbox("소표본(투수 40이닝 미만 · 타자 100타석 미만) 포함해서 보기", value=False, key="v26_small")
            vp_show = vp26 if inc_small else vp_q.copy()
            vb_show = vb26 if inc_small else vb_q.copy()

            c_l, c_r = st.columns(2, gap="large")
            with c_l:
                fig_p26 = go.Figure()
                for ok, col, lbl in [(True, "#2563EB", "90% 구간 내 적중"), (False, "#DC2626", "90% 구간 이탈")]:
                    sub = vp_show[vp_show["fip_in90"] == ok]
                    if len(sub) == 0:
                        continue
                    fig_p26.add_trace(go.Scatter(
                        x=sub["pred_kbo_fip_minus"], y=sub["fip_minus"],
                        mode="markers+text", text=sub["player_name_ko"], textposition="top center",
                        marker=dict(size=10, color=col, line=dict(width=1.3, color="#FFFFFF")),
                        customdata=sub[["name_en", "team_name", "ip", "era", "fip_lo90", "fip_hi90", "player_group"]].to_numpy(),
                        hovertemplate=(
                            "<b>%{text}</b> (%{customdata[0]}, %{customdata[1]})<br>"
                            "예상 FIP-: %{x:.1f} [%{customdata[4]:.0f}~%{customdata[5]:.0f}]<br>"
                            "실제 2026 FIP-: %{y:.1f} (ERA %{customdata[3]:.2f}, %{customdata[2]:.1f}IP)<br>"
                            "%{customdata[6]}<extra></extra>"
                        ),
                        name=lbl,
                    ))
                lo_v = min(float(vp_show["pred_kbo_fip_minus"].min()), float(vp_show["fip_minus"].min())) - 5
                hi_v = max(float(vp_show["pred_kbo_fip_minus"].max()), float(vp_show["fip_minus"].max())) + 5
                fig_p26.add_trace(go.Scatter(x=[lo_v, hi_v], y=[lo_v, hi_v], mode="lines",
                                             line=dict(dash="dash", color="#94A3B8"), name="완벽 일치선(y=x)", showlegend=False))
                fig_p26.update_layout(
                    title="2026 신규 투수: 입단 전 예상 FIP- vs 실제 2026 FIP-",
                    xaxis_title="예상 KBO FIP- (2015~2025 동결 모델 · 낮을수록 우수)",
                    yaxis_title="실제 2026 KBO FIP-",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(_style_plotly(fig_p26, height=390), width="stretch")

            with c_r:
                fig_b26 = go.Figure()
                fig_b26.add_trace(go.Scatter(
                    x=vb_show["pre_ops_plus"], y=vb_show["ops_plus"],
                    mode="markers+text", text=vb_show["player_name_ko"], textposition="top center",
                    marker=dict(size=11, color="#16A34A", line=dict(width=1.4, color="#FFFFFF")),
                    customdata=vb_show[["name_en", "team_name", "pa", "ops", "pred_kbo_k_pct", "act_k_pct", "player_group"]].to_numpy(),
                    hovertemplate=(
                        "<b>%{text}</b> (%{customdata[0]}, %{customdata[1]})<br>"
                        "입단 전 미국 보정 OPS+: %{x:.1f} → 실제 2026 KBO OPS+: %{y:.1f}<br>"
                        "실제 OPS %{customdata[3]:.3f} (%{customdata[2]:.0f}PA) · K% %{customdata[4]:.1f}%→%{customdata[5]:.1f}%<br>"
                        "%{customdata[6]}<extra></extra>"
                    ),
                    name="2026 신규 타자",
                ))
                fig_b26.add_hline(y=100, line_dash="dash", line_color="#94A3B8", annotation_text="KBO 평균(100)")
                fig_b26.update_layout(
                    title="2026 신규 타자: PCL 보정 미국 OPS+ vs 실제 2026 KBO OPS+",
                    xaxis_title="입단 전 PCL 보정 미국 OPS+ (높을수록 우수)",
                    yaxis_title="실제 2026 KBO OPS+",
                )
                st.plotly_chart(_style_plotly(fig_b26, height=390), width="stretch")

            st.markdown("#### ⚾ 2026 신규 외국인 투수 블라인드 채점표")
            tp26 = vp_show.copy()
            tp26["예상 FIP- [90%]"] = [f"{p:.1f} [{lo:.0f}~{hi:.0f}]" for p, lo, hi in zip(tp26["pred_kbo_fip_minus"], tp26["fip_lo90"], tp26["fip_hi90"])]
            tp26["K% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(tp26["pred_kbo_k_pct"], tp26["act_k_pct"])]
            tp26["BB% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(tp26["pred_kbo_bb_pct"], tp26["act_bb_pct"])]
            tp26["90% 적중"] = tp26["fip_in90"].map({True: "✅ 적중", False: "❌ 이탈"})
            st.dataframe(
                tp26[["player_name_ko", "name_en", "team_name", "player_group", "ip", "era", "예상 FIP- [90%]", "fip_minus", "90% 적중", "K% (예상→실제)", "BB% (예상→실제)"]].rename(columns={
                    "player_name_ko": "선수", "name_en": "영문명", "team_name": "팀", "player_group": "구분",
                    "ip": "26 IP", "era": "26 ERA", "fip_minus": "실제 FIP-",
                }),
                hide_index=True, width="stretch",
                column_config={
                    "26 IP": st.column_config.NumberColumn(format="%.1f"),
                    "26 ERA": st.column_config.NumberColumn(format="%.2f"),
                    "실제 FIP-": st.column_config.NumberColumn(format="%.1f"),
                },
            )

            st.markdown("#### 🏏 2026 신규 외국인 타자 블라인드 채점표")
            tb26 = vb_show.copy()
            tb26["K% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(tb26["pred_kbo_k_pct"], tb26["act_k_pct"])]
            tb26["BB% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(tb26["pred_kbo_bb_pct"], tb26["act_bb_pct"])]
            tb26["K%/BB% 적중"] = [
                f"K {'✅' if k else '❌'} · BB {'✅' if b else '❌'}"
                for k, b in zip(tb26["k_in90"], tb26["bb_in90"])
            ]
            st.dataframe(
                tb26[["player_name_ko", "name_en", "team_name", "player_group", "pa", "ops", "pre_ops_plus", "ops_plus", "K% (예상→실제)", "BB% (예상→실제)", "K%/BB% 적중"]].rename(columns={
                    "player_name_ko": "선수", "name_en": "영문명", "team_name": "팀", "player_group": "구분",
                    "pa": "26 PA", "ops": "26 OPS", "pre_ops_plus": "미국 보정 OPS+", "ops_plus": "실제 KBO OPS+",
                }),
                hide_index=True, width="stretch",
                column_config={
                    "26 PA": st.column_config.NumberColumn(format="%d"),
                    "26 OPS": st.column_config.NumberColumn(format="%.3f"),
                    "미국 보정 OPS+": st.column_config.NumberColumn(format="%.1f"),
                    "실제 KBO OPS+": st.column_config.NumberColumn(format="%.1f"),
                },
            )

    elif val_view == "🔄 2027 재계약 진단 & 심화 검증":
        st.markdown(
            '<div class="section-note">'
            '<b>KBO 외국인 재계약 vs 교체 실증 분석 (2015~2026, 투수 94쌍 · 타자 47쌍)</b>: '
            '투수는 올해 <code>ERA-</code> 유지력이 <b>r = +0.065</b>에 불과한 반면 <b>BB%(+0.437)·K%(+0.421)·FIP-(+0.240)</b>가 유지되며, '
            '<code>(ERA − FIP)</code> 행운 격차가 클수록 내년 ERA가 악화됩니다(<b>r = −0.389 [−0.55, −0.18]</b>, 행운 그룹 평균 <b>+0.44</b> 악화 vs 불운 그룹 <b>−0.91</b> 반등). '
            '타자는 <b>K%(+0.888)·BB%(+0.629)·ISO(+0.571)</b>가 강하게 유지되고 <code>BABIP(+0.239)</code>은 회귀합니다.'
            '</div>',
            unsafe_allow_html=True,
        )
        ys = D["yoy_stab"].copy()
        trk24 = D["trk2426"].copy()
        dc1, dc2 = st.columns(2, gap="large")
        with dc1:
            if len(ys) > 0:
                ys["label"] = ys["role"] + " " + ys["metric"]
                fig_ys = px.bar(
                    ys, x="r", y="label", orientation="h", color="role",
                    error_x=ys["r_hi"] - ys["r"], error_x_minus=ys["r"] - ys["r_lo"],
                    color_discrete_map={"투수": "#0F172A", "타자": "#2563EB"},
                    title="KBO 외국인 1년차 → 2년차 지표별 유지력 (95% CI)",
                    labels={"r": "연도 간 상관계수 (r)", "label": "", "role": "구분"},
                )
                fig_ys.add_vline(x=0, line_color="#64748b")
                fig_ys.update_yaxes(autorange="reversed")
                st.plotly_chart(_style_plotly(fig_ys, height=390), width="stretch")
        with dc2:
            if len(trk24) > 0:
                tff = trk24.dropna(subset=["ff_ivb_in"]).copy()
                r_ivb = float(tff["ff_ivb_in"].corr(tff["act_k_pct"]))
                fig_ivb = go.Figure()
                fig_ivb.add_trace(go.Scatter(
                    x=tff["ff_ivb_in"], y=tff["act_k_pct"],
                    mode="markers+text", text=tff["player_name_ko"], textposition="top center",
                    marker=dict(size=9.5, color="#2563EB", line=dict(width=1.2, color="#FFFFFF")),
                    customdata=tff[["debut_season", "kbo_team", "fb_velo_kmh", "k_surge", "act_fip_minus"]].to_numpy(),
                    hovertemplate=(
                        "<b>%{text}</b> (%{customdata[0]} %{customdata[1]})<br>"
                        "미국 포심 IVB: %{x:+.1f} in · 직구 %{customdata[2]:.1f} km/h<br>"
                        "실제 KBO K%: %{y:.1f}% (예측 대비 %{customdata[3]:+.1f}%p) · FIP- %{customdata[4]:.1f}<extra></extra>"
                    ),
                ))
                fig_ivb.add_vline(x=16.0, line_dash="dash", line_color="#94A3B8", annotation_text="하이 IVB(16in)")
                fig_ivb.update_layout(
                    title=f"2024~2026 신규 투수: 포심 IVB vs 실제 KBO K% (n={len(tff)}, r={r_ivb:+.3f})",
                    xaxis_title="미국 입단 전 포심 수직 무브먼트 IVB (인치)",
                    yaxis_title="실제 KBO 데뷔 K% (%)",
                )
                st.plotly_chart(_style_plotly(fig_ivb, height=390), width="stretch")

        rp27 = D["resign_p"].copy()
        rb27 = D["resign_b"].copy()
        if len(rp27) > 0:
            st.markdown(f"#### ⚾ 2026 현역 외국인 투수 → 2027 재계약 · 회귀 진단표 ({len(rp27)}명, 50IP+)")
            st.dataframe(
                rp27[["player_name_ko", "team_name", "ip", "era", "fip", "era_minus_fip", "fip_minus", "k_pct_100", "bb_pct_100", "hr9", "resign_note"]].rename(columns={
                    "player_name_ko": "선수", "team_name": "팀", "ip": "26 IP", "era": "ERA", "fip": "FIP",
                    "era_minus_fip": "ERA−FIP", "fip_minus": "FIP-", "k_pct_100": "K%", "bb_pct_100": "BB%",
                    "hr9": "HR/9", "resign_note": "2027 재계약 · 회귀 진단",
                }),
                hide_index=True, width="stretch",
                column_config={
                    "26 IP": st.column_config.NumberColumn(format="%.1f"),
                    "ERA": st.column_config.NumberColumn(format="%.2f"),
                    "FIP": st.column_config.NumberColumn(format="%.2f"),
                    "ERA−FIP": st.column_config.NumberColumn(format="%+.2f"),
                    "FIP-": st.column_config.NumberColumn(format="%.1f"),
                    "K%": st.column_config.NumberColumn(format="%.1f%%"),
                    "BB%": st.column_config.NumberColumn(format="%.1f%%"),
                    "HR/9": st.column_config.NumberColumn(format="%.2f"),
                },
            )
        if len(rb27) > 0:
            st.markdown(f"#### 🏏 2026 현역 외국인 타자 → 2027 재계약 · 회귀 진단표 ({len(rb27)}명, 150PA+)")
            st.dataframe(
                rb27[["player_name_ko", "team_name", "pa", "ops", "ops_plus", "iso", "babip", "k_pct_100", "bb_pct_100", "resign_note"]].rename(columns={
                    "player_name_ko": "선수", "team_name": "팀", "pa": "26 PA", "ops": "OPS", "ops_plus": "OPS+",
                    "iso": "ISO", "babip": "BABIP", "k_pct_100": "K%", "bb_pct_100": "BB%",
                    "resign_note": "2027 재계약 · 회귀 진단",
                }),
                hide_index=True, width="stretch",
                column_config={
                    "26 PA": st.column_config.NumberColumn(format="%d"),
                    "OPS": st.column_config.NumberColumn(format="%.3f"),
                    "OPS+": st.column_config.NumberColumn(format="%.1f"),
                    "ISO": st.column_config.NumberColumn(format="%.3f"),
                    "BABIP": st.column_config.NumberColumn(format="%.3f"),
                    "K%": st.column_config.NumberColumn(format="%.1f%%"),
                    "BB%": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )
        bt90 = D["val_pi90"].copy()
        if len(bt90) > 0:
            st.markdown("#### 📐 신규 후보 90% 이탈 신호(`pi90_signal`) 2019~2026 외표본 백테스트")
            st.dataframe(
                bt90.rename(columns={
                    "role": "구분", "signal_rule": "이탈 신호 후보 규칙", "sample_period": "검증 표본",
                    "n_flag": "해당(명)", "n_rest": "비해당(명)", "flag_outcome": "해당 그룹 실제 KBO 성적",
                    "rest_outcome": "비해당 그룹 실제 KBO 성적", "p_value": "p값", "verdict": "검증 판정",
                }),
                hide_index=True, width="stretch",
                column_config={"p값": st.column_config.NumberColumn(format="%.3f")},
            )
        st.markdown(
            _scout_box_html(
                "scout-con",
                "심화 검증 · 90% 이탈 신호 백테스트에서 기각한 가설 (과적합·오탐 차단)",
                "3단계 HR/9·GB% 추가(주제 1): 미국 HR/9→KBO HR/9 r=−0.111 · GB% r=+0.031로 전환력 0, 기존 2단계 유지 · "
                "최근 1년 급락 모델 피처 투입(주제 2): ΔFIP- vs 잔차 r=+0.145 비유의 → 모델 미포함(참고 주의로만 표기) · "
                "이탈 신호 오탐 3종 제거(주제 5): 투수 미국 HR/9≥1.35(p=0.749) · 타자 MLB 콜업 고삼진(p=0.935) · 타자 직전연도 하락(평균회귀 반등 OPS+ 124.4 vs 114.2, K% 잔차 −3.6%p) 기각 후 검증된 포심 하이IVB와 경계 주의 AA·소표본만 보드에 유지",
            ),
            unsafe_allow_html=True,
        )

    elif val_view == "🔎 2019~2025 역대·현역 대조":
        st.markdown(
            '<div class="section-note">'
            '<b>확장 윈도우 외표본 대조 (2019~2025)</b>: 매 시즌 <code>t</code>마다 <code>t</code> 미만 시즌만 학습한 모델로 '
            '그해 데뷔한 KBO 외국인 선수(치리노스·잭로그·라일리·하트·네일·페디·케이브·위즈덤·레이예스·데이비슨 등)를 블라인드 예측한 결과입니다.'
            '</div>',
            unsafe_allow_html=True,
        )
        hf1, hf2, hf3 = st.columns([1.2, 1.4, 1.6])
        h_role = hf1.radio("구분", ["투수 (IP ≥ 40)", "타자 (PA ≥ 100)"], horizontal=True, key="hist_role")
        yr_rng = hf2.slider("데뷔 시즌 범위", 2019, 2025, (2023, 2025), key="hist_yr")
        h_q = hf3.text_input("선수명 · 영문명 · 팀 검색", placeholder="예: 치리노스, 하트, 페디, 케이브, LG", key="hist_q").strip().lower()

        if h_role.startswith("투수"):
            hp = D["hist_p"].copy()
            hp = hp[(hp["debut_season"].between(yr_rng[0], yr_rng[1])) & (hp["kbo_ip"] >= 40) & hp["oof_pred_fip_minus"].notna()].copy()
            if h_q:
                hp = hp[
                    hp["player_name_ko"].fillna("").str.lower().str.contains(h_q, regex=False)
                    | hp["name_en"].fillna("").str.lower().str.contains(h_q, regex=False)
                    | hp["kbo_team"].fillna("").str.lower().str.contains(h_q, regex=False)
                ]
            if len(hp) > 0:
                hp["in90"] = (hp["kbo_fip_minus"] >= hp["oof_lo90"]) & (hp["kbo_fip_minus"] <= hp["oof_hi90"])
                hp = hp.sort_values(["debut_season", "kbo_ip"], ascending=[False, False])
                hm1, hm2, hm3 = st.columns(3)
                hm1.metric("조회 선수 수", f"{len(hp)}명", f"{yr_rng[0]}~{yr_rng[1]} 데뷔")
                hm2.metric("FIP- 평균 오차 (MAE)", f"{(hp['kbo_fip_minus']-hp['oof_pred_fip_minus']).abs().mean():.1f}", f"RMSE {(((hp['kbo_fip_minus']-hp['oof_pred_fip_minus'])**2).mean()**0.5):.1f}")
                hm3.metric("90% 구간 적중률", f"{hp['in90'].mean()*100:.0f}%", f"{int(hp['in90'].sum())}/{len(hp)}명")

                fig_hp = go.Figure()
                for ok, col, lbl in [(True, "#2563EB", "90% 구간 적중"), (False, "#DC2626", "구간 이탈")]:
                    sub = hp[hp["in90"] == ok]
                    if len(sub) == 0:
                        continue
                    fig_hp.add_trace(go.Scatter(
                        x=sub["oof_pred_fip_minus"], y=sub["kbo_fip_minus"],
                        mode="markers+text" if len(hp) <= 35 else "markers",
                        text=sub["player_name_ko"], textposition="top center",
                        marker=dict(size=9, color=col, line=dict(width=1.2, color="#FFFFFF")),
                        customdata=sub[["debut_season", "kbo_team", "kbo_ip", "kbo_era", "oof_lo90", "oof_hi90"]].to_numpy(),
                        hovertemplate=(
                            "<b>%{text}</b> (%{customdata[0]} %{customdata[1]})<br>"
                            "예상 FIP-: %{x:.1f} [%{customdata[4]:.0f}~%{customdata[5]:.0f}]<br>"
                            "실제 FIP-: %{y:.1f} (ERA %{customdata[3]:.2f}, %{customdata[2]:.1f}IP)<extra></extra>"
                        ),
                        name=lbl,
                    ))
                lo_h = min(float(hp["oof_pred_fip_minus"].min()), float(hp["kbo_fip_minus"].min())) - 4
                hi_h = max(float(hp["oof_pred_fip_minus"].max()), float(hp["kbo_fip_minus"].max())) + 4
                fig_hp.add_trace(go.Scatter(x=[lo_h, hi_h], y=[lo_h, hi_h], mode="lines",
                                            line=dict(dash="dash", color="#94A3B8"), showlegend=False))
                fig_hp.update_layout(
                    title=f"역대·현역 KBO 외국인 투수 ({yr_rng[0]}~{yr_rng[1]}): 입단 전 블라인드 예상 vs 실제 FIP-",
                    xaxis_title="입단 전 예상 FIP- (2단계 모델)", yaxis_title="실제 KBO 데뷔 FIP-",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(_style_plotly(fig_hp, height=390), width="stretch")

                hp_tbl = hp.copy()
                hp_tbl["예상 FIP- [90%]"] = [f"{p:.1f} [{lo:.0f}~{hi:.0f}]" for p, lo, hi in zip(hp_tbl["oof_pred_fip_minus"], hp_tbl["oof_lo90"], hp_tbl["oof_hi90"])]
                hp_tbl["90% 적중"] = hp_tbl["in90"].map({True: "✅ 적중", False: "❌ 이탈"})
                if "oof_pred_k_pct" in hp_tbl.columns:
                    hp_tbl["K% (예상→실제)"] = [f"{p:.1f}% → {a*100:.1f}%" if pd.notna(p) else "-" for p, a in zip(hp_tbl["oof_pred_k_pct"], hp_tbl["kbo_k_pct"])]
                    hp_tbl["BB% (예상→실제)"] = [f"{p:.1f}% → {a*100:.1f}%" if pd.notna(p) else "-" for p, a in zip(hp_tbl["oof_pred_bb_pct"], hp_tbl["kbo_bb_pct"])]
                    show_c = ["debut_season", "player_name_ko", "name_en", "kbo_team", "kbo_ip", "kbo_era", "예상 FIP- [90%]", "kbo_fip_minus", "90% 적중", "K% (예상→실제)", "BB% (예상→실제)"]
                else:
                    show_c = ["debut_season", "player_name_ko", "name_en", "kbo_team", "kbo_ip", "kbo_era", "예상 FIP- [90%]", "kbo_fip_minus", "90% 적중"]
                st.dataframe(
                    hp_tbl[show_c].rename(columns={
                        "debut_season": "데뷔", "player_name_ko": "선수", "name_en": "영문명",
                        "kbo_team": "팀", "kbo_ip": "IP", "kbo_era": "ERA", "kbo_fip_minus": "실제 FIP-",
                    }),
                    hide_index=True, width="stretch",
                    column_config={"IP": st.column_config.NumberColumn(format="%.1f"), "ERA": st.column_config.NumberColumn(format="%.2f"), "실제 FIP-": st.column_config.NumberColumn(format="%.1f")},
                )
            else:
                st.info("검색 조건에 해당하는 투수가 없습니다.")
        else:
            hb = D["hist_b"].copy()
            hb = hb[(hb["debut_season"].between(yr_rng[0], yr_rng[1])) & (hb["kbo_pa"] >= 100)].copy()
            if "oof_pred_k_pct" in hb.columns:
                hb = hb[hb["oof_pred_k_pct"].notna()].copy()
            if h_q:
                hb = hb[
                    hb["player_name_ko"].fillna("").str.lower().str.contains(h_q, regex=False)
                    | hb["name_en"].fillna("").str.lower().str.contains(h_q, regex=False)
                    | hb["kbo_team"].fillna("").str.lower().str.contains(h_q, regex=False)
                ]
            if len(hb) > 0 and "oof_pred_k_pct" in hb.columns:
                hb["act_k"] = (hb["kbo_k_pct"] * 100).round(1)
                hb["act_bb"] = (hb["kbo_bb_pct"] * 100).round(1)
                hb["k_in90"] = (hb["act_k"] >= hb["oof_k_pct_lo90"]) & (hb["act_k"] <= hb["oof_k_pct_hi90"])
                hb["bb_in90"] = (hb["act_bb"] >= hb["oof_bb_pct_lo90"]) & (hb["act_bb"] <= hb["oof_bb_pct_hi90"])
                hb = hb.sort_values(["debut_season", "kbo_pa"], ascending=[False, False])
                bm1, bm2, bm3 = st.columns(3)
                bm1.metric("조회 타자 수", f"{len(hb)}명", f"{yr_rng[0]}~{yr_rng[1]} 데뷔")
                k_corr = hb["act_k"].corr(hb["oof_pred_k_pct"]) if len(hb) >= 3 else float("nan")
                bm2.metric("삼진율(K%) 예측 상관 · MAE", f"r = {k_corr:+.3f}" if pd.notna(k_corr) else "-", f"MAE {(hb['act_k']-hb['oof_pred_k_pct']).abs().mean():.1f}%p · 구간 {hb['k_in90'].mean()*100:.0f}%")
                bm3.metric("볼넷률(BB%) MAE · 구간", f"{(hb['act_bb']-hb['oof_pred_bb_pct']).abs().mean():.1f}%p", f"90% 구간 적중 {hb['bb_in90'].mean()*100:.0f}%")

                fig_hb = go.Figure()
                for ok, col, lbl in [(True, "#16A34A", "K% 90% 구간 적중"), (False, "#DC2626", "구간 이탈")]:
                    sub = hb[hb["k_in90"] == ok]
                    if len(sub) == 0:
                        continue
                    fig_hb.add_trace(go.Scatter(
                        x=sub["oof_pred_k_pct"], y=sub["act_k"],
                        mode="markers+text" if len(hb) <= 30 else "markers",
                        text=sub["player_name_ko"], textposition="top center",
                        marker=dict(size=9, color=col, line=dict(width=1.2, color="#FFFFFF")),
                        customdata=sub[["debut_season", "kbo_team", "kbo_pa", "kbo_ops", "oof_pred_bb_pct", "act_bb"]].to_numpy(),
                        hovertemplate=(
                            "<b>%{text}</b> (%{customdata[0]} %{customdata[1]})<br>"
                            "예상 K%: %{x:.1f}% → 실제 K%: %{y:.1f}%<br>"
                            "BB%: %{customdata[4]:.1f}%→%{customdata[5]:.1f}% · OPS %{customdata[3]:.3f} (%{customdata[2]:.0f}PA)<extra></extra>"
                        ),
                        name=lbl,
                    ))
                lo_b = min(float(hb["oof_pred_k_pct"].min()), float(hb["act_k"].min())) - 2
                hi_b = max(float(hb["oof_pred_k_pct"].max()), float(hb["act_k"].max())) + 2
                fig_hb.add_trace(go.Scatter(x=[lo_b, hi_b], y=[lo_b, hi_b], mode="lines",
                                            line=dict(dash="dash", color="#94A3B8"), showlegend=False))
                fig_hb.update_layout(
                    title=f"역대·현역 KBO 외국인 타자 ({yr_rng[0]}~{yr_rng[1]}): 입단 전 블라인드 예상 vs 실제 K%",
                    xaxis_title="입단 전 예상 KBO K% (%)", yaxis_title="실제 KBO 데뷔 K% (%)",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(_style_plotly(fig_hb, height=390), width="stretch")

                hb_tbl = hb.copy()
                hb_tbl["K% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(hb_tbl["oof_pred_k_pct"], hb_tbl["act_k"])]
                hb_tbl["BB% (예상→실제)"] = [f"{p:.1f}% → {a:.1f}%" for p, a in zip(hb_tbl["oof_pred_bb_pct"], hb_tbl["act_bb"])]
                hb_tbl["90% 적중"] = [f"K {'✅' if k else '❌'} · BB {'✅' if b else '❌'}" for k, b in zip(hb_tbl["k_in90"], hb_tbl["bb_in90"])]
                st.dataframe(
                    hb_tbl[["debut_season", "player_name_ko", "name_en", "kbo_team", "kbo_pa", "kbo_ops", "kbo_ops_plus", "K% (예상→실제)", "BB% (예상→실제)", "90% 적중"]].rename(columns={
                        "debut_season": "데뷔", "player_name_ko": "선수", "name_en": "영문명",
                        "kbo_team": "팀", "kbo_pa": "PA", "kbo_ops": "OPS", "kbo_ops_plus": "KBO OPS+",
                    }),
                    hide_index=True, width="stretch",
                    column_config={"OPS": st.column_config.NumberColumn(format="%.3f"), "KBO OPS+": st.column_config.NumberColumn(format="%.1f")},
                )
            else:
                st.info("검색 조건에 해당하는 타자가 없습니다.")

    else:
        st.markdown(
            '<div class="section-note">'
            '모든 모델은 <b>2019~2025 확장 윈도우</b>(매 시즌 t마다 t 미만 시즌만 학습), '
            '<b>2023~2025 블라인드 홀드아웃</b>, 그리고 <b>2026 신규 외국인 완전 블라인드</b>로 검증했습니다.'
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
