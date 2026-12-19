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


@st.cache_data
def load_data():
    return {
        "cand_p": pd.read_csv(os.path.join(ROOT, "exports", "board_2026_pitchers.csv")),
        "cand_b": pd.read_csv(os.path.join(ROOT, "exports", "board_2026_batters.csv")),
        "hist_p": pd.read_csv(os.path.join(ROOT, "exports", "historical_foreign_pitchers.csv")),
        "hist_b": pd.read_csv(os.path.join(ROOT, "exports", "historical_foreign_batters.csv")),
        "env_b": pd.read_csv(os.path.join(ROOT, "exports", "league_env_batting.csv")),
        "env_p": pd.read_csv(os.path.join(ROOT, "exports", "league_env_pitching.csv")),
        "val_m": pd.read_csv(os.path.join(ROOT, "results", "val_translation_summary.csv")),
        "val_s": pd.read_csv(os.path.join(ROOT, "results", "val_skill_translation.csv")),
    }


D = load_data()

st.title("⚾ MLB/AAA → KBO 외국인 선수 스카우팅 보드")
st.caption(
    "KBO 공식 기록실(2015~2025) · MLB Stats API(MLB·AAA·AA, PCL/IL 분리) · Baseball Savant 데이터 기반. "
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
    st.subheader("2026 KBO 외국인 투수 후보 (2025 AAA 선발 8경기+ · 4A 경계선)")
    st.caption(
        "순위 기준 = **2단계 스킬 분해 KBO 예상 FIP-** (미국→KBO K%·BB% 전환 후 KBO 전체 투수 식으로 FIP- 재조립, "
        "2023~2025 홀드아웃 RMSE 17.2로 원시 ERA 18.1·직접 회귀 19.2를 앞섬). 낮을수록 우수(100 = KBO 리그 평균)."
    )
    c1, c2, c3, c4 = st.columns(4)
    max_age = c1.slider("최대 나이", 24, 34, 32, key="p_age")
    min_k = c2.slider("최소 예상 KBO K% (%)", 14.0, 28.0, 20.0, 0.5, key="p_k")
    max_bb = c3.slider("최대 예상 KBO BB% (%)", 6.0, 12.0, 9.5, 0.5, key="p_bb")
    arch_p = c4.multiselect("투수 유형", sorted(df["archetype"].unique()), default=sorted(df["archetype"].unique()), key="p_arch")

    f = df[(df["debut_age"] <= max_age) & (df["pred_kbo_k_pct"] >= min_k) &
           (df["pred_kbo_bb_pct"] <= max_bb) & (df["archetype"].isin(arch_p))].copy()
    st.write(f"조건 충족 후보 **{len(f)}명** / 전체 {len(df)}명")

    if len(f) > 0:
        top = f.head(15)
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=top["pred_kbo_fip_minus"], y=top["name_en"],
            mode="markers", marker=dict(size=9, color="#1d4ed8"),
            error_x=dict(
                type="data", symmetric=False,
                array=top["fip_minus_hi90"] - top["pred_kbo_fip_minus"],
                arrayminus=top["pred_kbo_fip_minus"] - top["fip_minus_lo90"],
                color="#93c5fd", thickness=2,
            ),
            name="예상 KBO FIP- [90% 구간]",
        ))
        fig.add_vline(x=100, line_dash="dash", line_color="#64748b", annotation_text="KBO 평균(100)")
        fig.update_layout(height=420, yaxis=dict(autorange="reversed"), xaxis_title="예상 KBO FIP- (낮을수록 우수, 90% 구간)",
                          margin=dict(l=10, r=20, t=20, b=30))
        st.plotly_chart(fig, width="stretch")

        show_cols = ["rank", "name_en", "debut_age", "pred_kbo_fip_minus", "fip_minus_lo90", "fip_minus_hi90",
                     "pred_kbo_fip_2025eq", "pred_kbo_k_pct", "pred_kbo_bb_pct", "pre_era_raw", "pre_fip_minus",
                     "pcl_share", "mlb_share", "archetype", "kbo_comps"]
        st.dataframe(f[show_cols].rename(columns={
            "rank": "순위", "name_en": "선수", "debut_age": "나이",
            "pred_kbo_fip_minus": "예상 FIP-", "fip_minus_lo90": "하한(90%)", "fip_minus_hi90": "상한(90%)",
            "pred_kbo_fip_2025eq": "2025환산FIP", "pred_kbo_k_pct": "예상 K%", "pred_kbo_bb_pct": "예상 BB%",
            "pre_era_raw": "미국원시ERA", "pre_fip_minus": "미국FIP-", "pcl_share": "PCL비중",
            "mlb_share": "MLB비중", "archetype": "유형", "kbo_comps": "과거 유사 KBO 외인 Top 3",
        }), hide_index=True, width="stretch")

        sel_p = st.selectbox("선수 상세 카드 보기", f["name_en"].tolist(), key="p_sel")
        row = f[f["name_en"] == sel_p].iloc[0]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("예상 KBO FIP-", f"{row['pred_kbo_fip_minus']:.1f}", f"90% [{row['fip_minus_lo90']:.0f}~{row['fip_minus_hi90']:.0f}]")
        m2.metric("예상 KBO K%", f"{row['pred_kbo_k_pct']:.1f}%", f"90% [{row['k_pct_lo90']:.1f}~{row['k_pct_hi90']:.1f}%]")
        m3.metric("예상 KBO BB%", f"{row['pred_kbo_bb_pct']:.1f}%", f"90% [{row['bb_pct_lo90']:.1f}~{row['bb_pct_hi90']:.1f}%]")
        m4.metric("미국 PCL / MLB 비중", f"{row['pcl_share']*100:.0f}% / {row['mlb_share']*100:.0f}%", f"미국 원시 ERA {row['pre_era_raw']:.2f}")
        st.info(f"**과거 유사 KBO 외국인 투수 (입단 전 프로파일 기준)**: {row['kbo_comps']}")
    else:
        st.info("조건을 만족하는 투수 후보가 없습니다. 필터 범위를 넓혀 보세요.")

# ------------------------------------------------------------------ Tab 2: 타자 보드
with tab2:
    dfb = D["cand_b"].copy()
    st.subheader("2026 KBO 외국인 타자 후보 (2025 AAA 180타석+ · 4A 경계선)")
    st.warning(
        "**검증 결과에 따른 표시 원칙**: 외국인 타자는 KBO 구단이 이미 상위 타자만 선별해 영입하는 **선발 편향(range restriction)** 때문에 "
        "종합 `OPS+` 자체는 기준선을 넘지 못했습니다(확장 RMSE 28.5). 반면 **삼진율(`r = +0.604`)과 볼넷률(`r = +0.312`)**은 강하게 이어지므로, "
        "단일 OPS+ 순위 대신 **검증된 선구안·컨택 전환 + PCL 보정 미국 OPS+** 중심으로 후보를 탐색합니다."
    )
    c1, c2, c3, c4 = st.columns(4)
    b_age = c1.slider("최대 나이", 24, 34, 32, key="b_age")
    b_max_k = c2.slider("최대 예상 KBO K% (%)", 14.0, 32.0, 23.0, 0.5, key="b_k")
    b_min_bb = c3.slider("최소 예상 KBO BB% (%)", 5.0, 14.0, 8.5, 0.5, key="b_bb")
    b_min_ops = c4.slider("최소 미국 PCL보정 OPS+", 55, 140, 105, 5, key="b_ops")

    fb = dfb[(dfb["debut_age"] <= b_age) & (dfb["pred_kbo_k_pct"] <= b_max_k) &
             (dfb["pred_kbo_bb_pct"] >= b_min_bb) & (dfb["pre_ops_plus"] >= b_min_ops)].copy()
    st.write(f"조건 충족 후보 **{len(fb)}명** / 전체 {len(dfb)}명")

    if len(fb) > 0:
        fig_b = px.scatter(
            fb.head(60), x="pred_kbo_k_pct", y="pred_kbo_bb_pct",
            size="pre_ops_plus", color="archetype", hover_name="name_en",
            hover_data=["debut_age", "pre_ops_raw", "pre_ops_plus", "pcl_share", "mlb_share", "kbo_comps"],
            labels={"pred_kbo_k_pct": "예상 KBO K% (낮을수록 컨택 우수)", "pred_kbo_bb_pct": "예상 KBO BB% (높을수록 출루 우수)"},
        )
        fig_b.update_layout(height=400, margin=dict(l=10, r=20, t=20, b=30))
        st.plotly_chart(fig_b, width="stretch")

        show_b = ["rank_us_ops_plus", "name_en", "debut_age", "pre_ops_plus", "pre_ops_raw", "pcl_share",
                  "pred_kbo_k_pct", "k_pct_lo90", "k_pct_hi90", "pred_kbo_bb_pct", "pred_kbo_iso",
                  "mlb_share", "archetype", "kbo_comps"]
        st.dataframe(fb[show_b].rename(columns={
            "rank_us_ops_plus": "미국OPS+순", "name_en": "선수", "debut_age": "나이",
            "pre_ops_plus": "미국보정OPS+", "pre_ops_raw": "미국원시OPS", "pcl_share": "PCL비중",
            "pred_kbo_k_pct": "예상 K%", "k_pct_lo90": "K%하한", "k_pct_hi90": "K%상한",
            "pred_kbo_bb_pct": "예상 BB%", "pred_kbo_iso": "예상 ISO", "mlb_share": "MLB비중",
            "archetype": "유형", "kbo_comps": "과거 유사 KBO 외인 Top 3",
        }), hide_index=True, width="stretch")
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
