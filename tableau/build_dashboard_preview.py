"""실제 2027 Tableau BI 마트(kbo_scouting_tableau.xlsx)에서
Tableau Public 대시보드 3종 레이아웃 미리보기(tableau/dashboard_preview.html)를 생성한다.
외부 CDN/네트워크 요청 없이 단독 HTML + 인라인 SVG로 동작한다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT / "tableau" / "kbo_scouting_tableau.xlsx"
OUT_HTML = ROOT / "tableau" / "dashboard_preview.html"


def collect_data() -> dict:
    pit = pd.read_excel(XLSX, sheet_name="Pitchers_2027")
    ars = pd.read_excel(XLSX, sheet_name="Arsenal_2027")
    bat = pd.read_excel(XLSX, sheet_name="Batters_2027")
    env = pd.read_excel(XLSX, sheet_name="League_Env")
    vp26 = pd.read_excel(XLSX, sheet_name="Val_2026_Pitchers")
    vb26 = pd.read_excel(XLSX, sheet_name="Val_2026_Batters")
    pi90 = pd.read_excel(XLSX, sheet_name="PI90_Backtest")

    real_pit = pit[pit["candidate_group"] == "현실적 후보 (FA·4A)"].sort_values("realistic_rank").head(18)
    real_bat = bat[bat["candidate_group"] == "현실적 후보 (FA·4A)"].sort_values("realistic_rank").head(30)
    ars_sub = ars[ars["mlbam_id"].isin(set(real_pit["mlbam_id"]))]

    def _clean(df: pd.DataFrame, cols: list[str]) -> list[dict]:
        rows = []
        for _, r in df[cols].iterrows():
            d = {}
            for c in cols:
                v = r[c]
                if pd.isna(v):
                    d[c] = None
                elif isinstance(v, (int, float, bool)):
                    d[c] = round(float(v), 4) if isinstance(v, float) else v
                else:
                    d[c] = str(v)
            rows.append(d)
        return rows

    return {
        "counts": {
            "pit_total": int(len(pit)),
            "pit_real": int((pit["candidate_group"] == "현실적 후보 (FA·4A)").sum()),
            "pit_fa": int((pit["roster_tier"] == "FA·방출·비MLB").sum()),
            "bat_total": int(len(bat)),
            "bat_real": int((bat["candidate_group"] == "현실적 후보 (FA·4A)").sum()),
            "bat_fa": int((bat["roster_tier"] == "FA·방출·비MLB").sum()),
            "ars_rows": int(len(ars)),
        },
        "pitchers": _clean(
            real_pit,
            [
                "realistic_rank", "rank", "mlbam_id", "name_en", "hand_ko", "debut_age",
                "roster_tier", "current_org", "pred_kbo_fip_minus", "fip_minus_lo90", "fip_minus_hi90",
                "prob_kbo_above_avg", "prob_kbo_ace", "pred_kbo_k_pct", "pred_kbo_bb_pct",
                "fb_velo_kmh", "ff_ivb_in", "fb_spin_rpm", "ip_per_start", "stamina_grade",
                "pi90_signal", "kbo_signed_group", "arsenal_summary", "kbo_comps",
                "scouting_pros", "scouting_cons",
            ],
        ),
        "arsenal": _clean(
            ars_sub,
            [
                "mlbam_id", "name_en", "pitch_type", "pitch_name_ko", "usage_pct",
                "avg_speed_kmh", "ivb_in", "hb_arm_in", "avg_spin_rpm", "whiff_pct",
            ],
        ),
        "batters": _clean(
            real_bat,
            [
                "realistic_rank", "mlbam_id", "name_en", "hand_ko", "debut_age",
                "primary_pos", "pos_group", "roster_tier", "current_org",
                "pre_ops_plus", "pred_kbo_k_pct", "pred_kbo_bb_pct", "prob_k_under22",
                "avg_ev_kmh", "hard_hit_pct", "barrel_pct", "pull_pct", "cent_pct", "oppo_pct",
                "spray_type", "pi90_signal", "kbo_signed_group",
            ],
        ),
        "env": _clean(
            env[(env["season"] >= 2019) & (env["league_group"].isin(["PCL", "IL", "MLB", "KBO"]))].sort_values(["league_group", "season"]),
            ["season", "league_group", "lg_ops", "lg_era"],
        ),
        "val26_pit": _clean(
            vp26[vp26["ip"] >= 40],
            ["player_name_ko", "name_en", "team_name", "ip", "pred_kbo_fip_minus", "fip_minus", "fip_lo90", "fip_hi90", "fip_in90", "pcl_share"],
        ),
        "val26_bat": _clean(
            vb26[vb26["pa"] >= 100],
            ["player_name_ko", "name_en", "team_name", "pa", "ops", "ops_plus", "pre_ops_plus", "pred_kbo_k_pct", "act_k_pct", "k_in90"],
        ),
        "pi90": _clean(
            pi90,
            ["role", "signal_rule", "sample_period", "n_flag", "flag_outcome", "rest_outcome", "p_value", "verdict"],
        ),
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>KBO 2027 Foreign Scouting — Tableau Public 대시보드 3종 미리보기</title>
<style>
  :root {
    --bg: #f6f8fb;
    --surface: #ffffff;
    --surface-2: #f0f4f8;
    --ink: #10243e;
    --ink-muted: #52627a;
    --border: #d8e1ec;
    --accent: #1d4ed8;
    --accent-soft: #e8f0fe;
    --emerald: #0f766e;
    --amber: #b45309;
    --crimson: #b91c1c;
    --radius: 8px;
    --gap: 14px;
    --pad: 16px;
    --font: "Malgun Gothic", "Apple SD Gothic Neo", "Segoe UI", system-ui, -apple-system, sans-serif;
  }
  [data-density="compact"] { --gap: 10px; --pad: 12px; }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font);
    font-size: 13px;
    line-height: 1.45;
  }
  .shell {
    max-width: 1360px;
    margin: 0 auto;
    padding: 16px 18px 28px;
  }
  header.topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 14px;
  }
  .title-wrap h1 {
    margin: 0;
    font-size: 18px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink);
  }
  .title-wrap p {
    margin: 3px 0 0;
    color: var(--ink-muted);
    font-size: 12px;
  }
  .controls-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 14px;
  }
  .tab-btn {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--ink-muted);
    padding: 8px 14px;
    min-height: 36px;
    border-radius: var(--radius);
    font-family: inherit;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }
  .tab-btn:hover { background: var(--surface-2); color: var(--ink); }
  .tab-btn[aria-selected="true"] {
    background: var(--accent);
    color: #ffffff;
    border-color: var(--accent);
  }
  .tab-btn:focus-visible, select:focus-visible, button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .tweak-group {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--ink-muted);
  }
  .tweak-group select {
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--ink);
    border-radius: 6px;
    padding: 5px 8px;
    font-family: inherit;
    font-size: 12px;
  }
  .panel { display: none; }
  .panel.active { display: block; }
  .filter-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 10px 14px;
    margin-bottom: var(--gap);
  }
  .filter-item {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--ink-muted);
    max-width: 100%;
  }
  .filter-item select {
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 8px;
    font-family: inherit;
    font-size: 12px;
    background: var(--bg);
    color: var(--ink);
    max-width: 100%;
  }
  .kpi-strip {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: var(--gap);
    margin-bottom: var(--gap);
  }
  .kpi {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 10px 14px;
    min-width: 0;
  }
  .kpi .k-label { font-size: 11px; color: var(--ink-muted); }
  .kpi .k-val {
    font-size: 20px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    margin-top: 2px;
  }
  .kpi .k-sub { font-size: 11px; color: var(--ink-muted); margin-top: 2px; }
  .grid-2 {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
    gap: var(--gap);
    align-items: start;
  }
  .grid-2-eq {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: var(--gap);
    align-items: start;
  }
  .stack { display: flex; flex-direction: column; gap: var(--gap); min-width: 0; }
  .card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--pad);
    overflow: hidden;
    min-width: 0;
    max-width: 100%;
  }
  .card-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: baseline;
    gap: 4px 8px;
    margin-bottom: 10px;
  }
  .card-head h2 {
    margin: 0;
    font-size: 14px;
    font-weight: 700;
    word-break: keep-all;
  }
  .card-head .caption {
    font-size: 11px;
    color: var(--ink-muted);
  }
  .svg-wrap { width: 100%; overflow: hidden; }
  svg { display: block; width: 100%; height: auto; }
  .tbl-wrap { width: 100%; overflow-x: auto; }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
  th, td {
    text-align: left;
    padding: 6px 8px;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
  }
  th {
    background: var(--surface-2);
    color: var(--ink-muted);
    font-weight: 600;
    font-size: 11px;
  }
  td.num, th.num { text-align: right; }
  tr.clickable { cursor: pointer; }
  tr.clickable:hover { background: var(--accent-soft); }
  tr.clickable.selected { background: var(--accent-soft); font-weight: 600; }
  .pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
  }
  .pill-fa { background: #dcfce7; color: #166534; }
  .pill-4a { background: #dbeafe; color: #1e40af; }
  .pill-up { background: #fef3c7; color: #92400e; }
  .pill-ok { background: #e2e8f0; color: #334155; }
  .pill-rej { background: #fee2e2; color: #991b1b; }
  .detail-box {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--border);
    font-size: 12px;
  }
  .detail-box .full { grid-column: 1 / -1; white-space: normal; }
  .detail-box strong { color: var(--ink-muted); font-size: 11px; display: block; }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    font-size: 11px;
    color: var(--ink-muted);
    margin-bottom: 6px;
  }
  .legend span { display: inline-flex; align-items: center; gap: 4px; }
  .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
  @media (max-width: 900px) {
    .grid-2, .grid-2-eq { grid-template-columns: 1fr; }
    .kpi-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 480px) {
    .shell { padding: 12px; }
    .kpi-strip { grid-template-columns: 1fr 1fr; }
    .detail-box { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <div class="title-wrap">
      <h1>KBO 2027 Foreign Scouting — Tableau Public 대시보드 3종 미리보기</h1>
      <p>실제 마트(<code>kbo_scouting_tableau.xlsx</code>) 기반 · 선수 클릭 시 Tableau 필터 액션과 동일하게 구종·상세 연동</p>
    </div>
    <div class="controls-bar">
      <label class="tweak-group">강조색
        <select id="accentSelect" aria-label="강조색 선택">
          <option value="#1d4ed8">코발트 블루</option>
          <option value="#0f766e">에메랄드</option>
          <option value="#b45309">앰버</option>
        </select>
      </label>
      <label class="tweak-group">밀도
        <select id="densitySelect" aria-label="레이아웃 밀도">
          <option value="normal">표준</option>
          <option value="compact">조밀</option>
        </select>
      </label>
    </div>
  </header>

  <nav class="tabs" role="tablist" aria-label="대시보드 탭">
    <button class="tab-btn" role="tab" id="tab-d1" aria-selected="true" data-panel="d1">1. 2027 투수 보드 &amp; 무브먼트 맵</button>
    <button class="tab-btn" role="tab" id="tab-d2" aria-selected="false" data-panel="d2">2. 2027 타자 보드 &amp; 타구 프로파일</button>
    <button class="tab-btn" role="tab" id="tab-d3" aria-selected="false" data-panel="d3">3. PCL·IL 환경 &amp; 2026 블라인드 검증</button>
  </nav>

  <!-- DASHBOARD 1 -->
  <section id="d1" class="panel active" role="tabpanel" aria-labelledby="tab-d1">
    <div class="filter-strip">
      <label class="filter-item">로스터 티어
        <select id="pTierFilter">
          <option value="ALL">현실적 후보 전체 (FA·4A)</option>
          <option value="FA·방출·비MLB">FA·방출·비MLB</option>
          <option value="마이너 계약(4A)">마이너 계약(4A)</option>
        </select>
      </label>
      <label class="filter-item">투구손
        <select id="pHandFilter">
          <option value="ALL">전체</option>
          <option value="우완">우완</option>
          <option value="좌완">좌완</option>
        </select>
      </label>
      <label class="filter-item">90% 이탈 신호
        <select id="pSigFilter">
          <option value="ALL">전체</option>
          <option value="상방 잠재">상방 잠재 (포심 IVB≥16in)</option>
          <option value="구간 안정">구간 안정</option>
        </select>
      </label>
    </div>
    <div class="kpi-strip" id="pKpis"></div>
    <div class="grid-2">
      <div class="card">
        <div class="card-head">
          <h2>P2. 2027 투수 현실적 후보 Top 18 — 예상 FIP- [90% 구간]</h2>
          <span class="caption">행 클릭 → 우측 구종 맵·상세 연동 (Filter Action)</span>
        </div>
        <div class="legend">
          <span><i class="dot" style="background:#0f766e"></i>FA·방출·비MLB</span>
          <span><i class="dot" style="background:#1d4ed8"></i>마이너 계약(4A)</span>
          <span><i class="dot" style="background:#b45309"></i>선택 선수</span>
        </div>
        <div class="svg-wrap" id="pRankingSvg"></div>
      </div>
      <div class="stack">
        <div class="card">
          <div class="card-head">
            <h2 id="arsTitle">P3. 구종 무브먼트 맵 (HB vs IVB, 인치)</h2>
            <span class="caption">주황 점선 = 포심 IVB 16in 검증 상방선</span>
          </div>
          <div class="svg-wrap" id="pArsenalSvg"></div>
        </div>
        <div class="card">
          <div class="card-head">
            <h2>P4. 선택 투수 스카우팅 &amp; 구종 상세</h2>
            <span class="caption" id="pDetailBadge"></span>
          </div>
          <div class="tbl-wrap" id="pArsenalTbl"></div>
          <div class="detail-box" id="pDetailMeta"></div>
        </div>
      </div>
    </div>
  </section>

  <!-- DASHBOARD 2 -->
  <section id="d2" class="panel" role="tabpanel" aria-labelledby="tab-d2">
    <div class="filter-strip">
      <label class="filter-item">로스터 티어
        <select id="bTierFilter">
          <option value="ALL">현실적 후보 전체 (FA·4A)</option>
          <option value="FA·방출·비MLB">FA·방출·비MLB</option>
          <option value="마이너 계약(4A)">마이너 계약(4A)</option>
        </select>
      </label>
      <label class="filter-item">수비 포지션
        <select id="bPosFilter">
          <option value="ALL">전체 포지션</option>
          <option value="1루수 (1B)">1루수 (1B)</option>
          <option value="코너 외야 (LF/RF)">코너 외야 (LF/RF)</option>
          <option value="중견수 (CF)">중견수 (CF)</option>
          <option value="내야 (2B/3B/SS)">내야 (2B/3B/SS)</option>
        </select>
      </label>
    </div>
    <div class="kpi-strip" id="bKpis"></div>
    <div class="grid-2-eq">
      <div class="card">
        <div class="card-head">
          <h2>B1. 예상 KBO K%(반전) × BB% 사분면</h2>
          <span class="caption">우상단 = 저삼진·고볼넷 핵심 타깃 (점 크기 = 보정 OPS+)</span>
        </div>
        <div class="svg-wrap" id="bQuadSvg"></div>
      </div>
      <div class="card">
        <div class="card-head">
          <h2>B2. 평균 타구속도(km/h) × HardHit%</h2>
          <span class="caption">2026 AAA·MLB 실제 트래킹 (색상 = 타구 방향 유형)</span>
        </div>
        <div class="svg-wrap" id="bEvSvg"></div>
      </div>
    </div>
    <div class="card" style="margin-top: var(--gap);">
      <div class="card-head">
        <h2>B3. 2027 타자 현실적 후보 상위 목록</h2>
        <span class="caption">보정 OPS+ 기준 정렬 · 0~1 비율 정규화 적용</span>
      </div>
      <div class="tbl-wrap" id="bTable"></div>
    </div>
  </section>

  <!-- DASHBOARD 3 -->
  <section id="d3" class="panel" role="tabpanel" aria-labelledby="tab-d3">
    <div class="kpi-strip">
      <div class="kpi"><div class="k-label">PCL vs IL 최근 OPS 격차</div><div class="k-val">+36 pt</div><div class="k-sub">2023~2026 평균 0.803 vs 0.767</div></div>
      <div class="kpi"><div class="k-label">2026 투수 블라인드 r / RMSE</div><div class="k-val">+0.483 / 18.7</div><div class="k-sub">기준선 20.3 대비 개선 (40IP+)</div></div>
      <div class="kpi"><div class="k-label">2026 타자 보정 OPS+ 순위 ρ</div><div class="k-val">+0.690</div><div class="k-sub">BB% 90% 구간 적중 100%</div></div>
      <div class="kpi"><div class="k-label">90% 이탈 신호 백테스트</div><div class="k-val">1 채택 · 3 기각</div><div class="k-sub">포심 IVB≥16in (p=0.033)만 채택</div></div>
    </div>
    <div class="grid-2-eq">
      <div class="card">
        <div class="card-head">
          <h2>V1. 2019~2026 리그별 평균 OPS 환경 추이</h2>
          <span class="caption">PCL 고지대 거품 → SQL 리그 보정 근거</span>
        </div>
        <div class="svg-wrap" id="vEnvSvg"></div>
      </div>
      <div class="card">
        <div class="card-head">
          <h2>V2. 2026 투수 완전 블라인드 검증 (예측 vs 실제 FIP-)</h2>
          <span class="caption">점선 = 완전 일치(y=x) · 40IP+ 13명</span>
        </div>
        <div class="svg-wrap" id="vValSvg"></div>
      </div>
    </div>
    <div class="card" style="margin-top: var(--gap);">
      <div class="card-head">
        <h2>V3. 2019~2026 외표본 90% 이탈 신호 백테스트 채택·기각표</h2>
        <span class="caption">통계적으로 유의하지 않은 오탐 3종은 보드에서 제거</span>
      </div>
      <div class="tbl-wrap" id="vPi90Tbl"></div>
    </div>
  </section>
</div>

<script>
const DATA = __DATA_JSON__;

const PITCH_COLORS = {
  "포심": "#b91c1c", "싱커": "#d97706", "커터": "#9333ea",
  "슬라이더": "#1d4ed8", "스위퍼": "#0284c7", "커브": "#0f766e",
  "체인지업": "#15803d", "스플리터": "#4d7c0f", "너클커브": "#0d9488"
};
const LEAGUE_COLORS = { "PCL": "#d97706", "IL": "#1d4ed8", "KBO": "#0f766e", "MLB": "#64748b" };

let selectedPitcherId = DATA.pitchers[0]?.mlbam_id ?? null;

function pct(v) { return v == null ? "-" : (v * 100).toFixed(1) + "%"; }
function num(v, d=1) { return v == null ? "-" : Number(v).toFixed(d); }
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, m => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[m])); }

function filteredPitchers() {
  const tier = document.getElementById("pTierFilter").value;
  const hand = document.getElementById("pHandFilter").value;
  const sig = document.getElementById("pSigFilter").value;
  return DATA.pitchers.filter(p => {
    if (tier !== "ALL" && p.roster_tier !== tier) return false;
    if (hand !== "ALL" && p.hand_ko !== hand) return false;
    if (sig !== "ALL" && !(p.pi90_signal || "").includes(sig)) return false;
    return true;
  });
}

function renderD1() {
  const list = filteredPitchers();
  if (list.length && !list.some(p => p.mlbam_id === selectedPitcherId)) {
    selectedPitcherId = list[0].mlbam_id;
  }
  const avgFip = list.length ? list.reduce((a,b) => a + b.pred_kbo_fip_minus, 0) / list.length : 0;
  const avgVelo = list.length ? list.reduce((a,b) => a + (b.fb_velo_kmh || 0), 0) / list.length : 0;
  const upCnt = list.filter(p => (p.pi90_signal || "").includes("상방 잠재")).length;
  document.getElementById("pKpis").innerHTML = `
    <div class="kpi"><div class="k-label">현실적 투수 후보 (FA·4A)</div><div class="k-val">${DATA.counts.pit_real}명</div><div class="k-sub">전체 435명 중 · FA/방출 ${DATA.counts.pit_fa}명</div></div>
    <div class="kpi"><div class="k-label">필터 Top 목록 평균 FIP-</div><div class="k-val">${list.length ? avgFip.toFixed(1) : "-"}</div><div class="k-sub">표시 ${list.length}명 (낮을수록 우수)</div></div>
    <div class="kpi"><div class="k-label">평균 직구 구속</div><div class="k-val">${list.length ? avgVelo.toFixed(1) + " km/h" : "-"}</div><div class="k-sub">2026 AAA·MLB 트래킹</div></div>
    <div class="kpi"><div class="k-label">포심 하이IVB 상방 신호</div><div class="k-val">${upCnt}명</div><div class="k-sub">IVB ≥ 16in 검증 그룹</div></div>
  `;

  // P2 Ranking Dumbbell Chart SVG
  const rowH = 26, topM = 24, botM = 28, leftM = 192, rightM = 86;
  const W = 710, H = Math.max(160, topM + botM + list.length * rowH);
  const xMin = 40, xMax = 120;
  const sx = v => leftM + ((v - xMin) / (xMax - xMin)) * (W - leftM - rightM);

  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="2027 투수 예상 FIP- 90% 구간 차트">`;
  [50, 70, 85, 100, 115].forEach(t => {
    const x = sx(t);
    const dash = t === 85 ? 'stroke="#0f766e" stroke-dasharray="4 3"' : t === 100 ? 'stroke="#64748b" stroke-dasharray="4 3"' : 'stroke="#e5ecf4"';
    svg += `<line x1="${x}" y1="${topM - 6}" x2="${x}" y2="${H - botM}" ${dash} stroke-width="1" />`;
    svg += `<text x="${x}" y="${H - 10}" text-anchor="middle" font-size="10" fill="#52627a">${t}${t===85?'(에이스)':t===100?'(평균)':''}</text>`;
  });
  list.forEach((p, idx) => {
    const y = topM + idx * rowH + rowH / 2;
    const isSel = p.mlbam_id === selectedPitcherId;
    const col = isSel ? "#b45309" : (p.roster_tier === "FA·방출·비MLB" ? "#0f766e" : "#1d4ed8");
    const bg = isSel ? "#fef3c7" : (idx % 2 === 0 ? "#ffffff" : "#f8fafc");
    svg += `<g class="p-row" data-id="${p.mlbam_id}" style="cursor:pointer">`;
    svg += `<rect x="0" y="${y - rowH/2}" width="${W}" height="${rowH}" fill="${bg}" />`;
    svg += `<text x="${leftM - 8}" y="${y + 4}" text-anchor="end" font-size="11.5" font-weight="${isSel?700:500}" fill="#10243e">#${Math.round(p.realistic_rank)} ${esc(p.name_en)}</text>`;
    svg += `<line x1="${sx(p.fip_minus_lo90)}" y1="${y}" x2="${sx(p.fip_minus_hi90)}" y2="${y}" stroke="${col}" stroke-width="${isSel?3.5:2.2}" stroke-opacity="0.55" />`;
    svg += `<circle cx="${sx(p.pred_kbo_fip_minus)}" cy="${y}" r="${isSel?6:4.5}" fill="${col}" />`;
    svg += `<text x="${sx(p.fip_minus_hi90) + 6}" y="${y + 4}" font-size="10.5" fill="#334155">${p.pred_kbo_fip_minus.toFixed(1)} (${pct(p.prob_kbo_above_avg)})</text>`;
    svg += `</g>`;
  });
  svg += `</svg>`;
  const rWrap = document.getElementById("pRankingSvg");
  rWrap.innerHTML = svg;
  rWrap.querySelectorAll(".p-row").forEach(el => {
    el.addEventListener("click", () => {
      selectedPitcherId = Number(el.dataset.id);
      renderD1();
    });
  });

  renderPitcherDetail(list.find(p => p.mlbam_id === selectedPitcherId) || list[0]);
}

function renderPitcherDetail(p) {
  if (!p) {
    document.getElementById("pArsenalSvg").innerHTML = `<p style="color:#52627a">조건에 맞는 투수가 없습니다.</p>`;
    document.getElementById("pArsenalTbl").innerHTML = "";
    document.getElementById("pDetailMeta").innerHTML = "";
    return;
  }
  const pitches = DATA.arsenal.filter(a => a.mlbam_id === p.mlbam_id).sort((a,b) => b.usage_pct - a.usage_pct);
  document.getElementById("arsTitle").textContent = `P3. ${p.name_en} 구종 무브먼트 맵 (HB vs IVB)`;
  document.getElementById("pDetailBadge").textContent = `${p.hand_ko} · ${Math.round(p.debut_age)}세 · ${p.roster_tier}`;

  const W = 480, H = 260, padL = 44, padR = 20, padT = 18, padB = 34;
  const sx = v => padL + ((v + 22) / 44) * (W - padL - padR);
  const sy = v => padT + ((24 - v) / 42) * (H - padT - padB);

  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(p.name_en)} 구종 무브먼트 맵">`;
  svg += `<rect x="${padL}" y="${padT}" width="${W - padL - padR}" height="${H - padT - padB}" fill="#fafcff" stroke="#d8e1ec" />`;
  svg += `<line x1="${sx(0)}" y1="${padT}" x2="${sx(0)}" y2="${H-padB}" stroke="#94a3b8" stroke-dasharray="3 3" />`;
  svg += `<line x1="${padL}" y1="${sy(0)}" x2="${W-padR}" y2="${sy(0)}" stroke="#94a3b8" stroke-dasharray="3 3" />`;
  svg += `<line x1="${padL}" y1="${sy(16)}" x2="${W-padR}" y2="${sy(16)}" stroke="#d97706" stroke-dasharray="4 3" stroke-width="1.3" />`;
  svg += `<text x="${W-padR-4}" y="${sy(16)-4}" text-anchor="end" font-size="9.5" fill="#b45309">포심 IVB 16in</text>`;
  [-20,-10,0,10,20].forEach(x => svg += `<text x="${sx(x)}" y="${H-16}" text-anchor="middle" font-size="9.5" fill="#52627a">${x}</text>`);
  [-15,-5,5,15,24].forEach(y => svg += `<text x="${padL-6}" y="${sy(y)+3}" text-anchor="end" font-size="9.5" fill="#52627a">${y}</text>`);
  svg += `<text x="${(padL+W-padR)/2}" y="${H-3}" text-anchor="middle" font-size="10" fill="#52627a">수평 무브먼트 HB (in, 팔쪽 +)</text>`;

  const placedLabels = [];
  pitches.forEach(pt => {
    const cx = sx(Math.max(-21, Math.min(21, pt.hb_arm_in)));
    const cy = sy(Math.max(-17, Math.min(23, pt.ivb_in)));
    const r = Math.max(5, Math.min(18, 4 + pt.usage_pct * 26));
    const col = PITCH_COLORS[pt.pitch_name_ko] || "#334155";
    svg += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.78" stroke="#ffffff" stroke-width="1.5" />`;
    if (pt.usage_pct >= 0.03) {
      let lx = cx, ly = cy - r - 4;
      let anchor = "middle";
      if (lx > W - padR - 44) { anchor = "end"; lx = Math.min(W - padR - 4, cx + r); }
      if (lx < padL + 44) { anchor = "start"; lx = Math.max(padL + 4, cx - r); }
      for (const prev of placedLabels) {
        if (Math.abs(lx - prev.x) < 72 && Math.abs(ly - prev.y) < 14) {
          ly = cy + r + 12;
        }
      }
      placedLabels.push({x: lx, y: ly});
      svg += `<text x="${lx}" y="${ly}" text-anchor="${anchor}" font-size="10" font-weight="600" fill="#10243e">${esc(pt.pitch_name_ko)} ${num(pt.avg_speed_kmh,0)}km</text>`;
    }
  });
  svg += `</svg>`;
  document.getElementById("pArsenalSvg").innerHTML = svg;

  document.getElementById("pArsenalTbl").innerHTML = `
    <table>
      <thead><tr><th>구종</th><th class="num">구사율</th><th class="num">구속(km/h)</th><th class="num">RPM</th><th class="num">IVB</th><th class="num">HB</th><th class="num">Whiff%</th></tr></thead>
      <tbody>${pitches.map(pt => `
        <tr>
          <td>${esc(pt.pitch_name_ko)}</td>
          <td class="num">${pct(pt.usage_pct)}</td>
          <td class="num">${num(pt.avg_speed_kmh,1)}</td>
          <td class="num">${pt.avg_spin_rpm ? Math.round(pt.avg_spin_rpm) : "-"}</td>
          <td class="num">${num(pt.ivb_in,1)}</td>
          <td class="num">${num(pt.hb_arm_in,1)}</td>
          <td class="num">${pct(pt.whiff_pct)}</td>
        </tr>`).join("")}
      </tbody>
    </table>`;
  document.getElementById("pDetailMeta").innerHTML = `
    <div><strong>예상 FIP- [90% 구간]</strong>${num(p.pred_kbo_fip_minus,1)} [${num(p.fip_minus_lo90,0)}~${num(p.fip_minus_hi90,0)}]</div>
    <div><strong>90% 이탈 신호</strong>${esc(p.pi90_signal)}</div>
    <div class="full"><strong>강점</strong>${esc(p.scouting_pros)}</div>
    <div class="full"><strong>유사 KBO 외인</strong>${esc(p.kbo_comps)}</div>`;
}

function renderD2() {
  const tier = document.getElementById("bTierFilter").value;
  const pos = document.getElementById("bPosFilter").value;
  const list = DATA.batters.filter(b => {
    if (tier !== "ALL" && b.roster_tier !== tier) return false;
    if (pos !== "ALL" && b.pos_group !== pos) return false;
    return true;
  });
  const avgK = list.length ? list.reduce((a,b) => a + b.pred_kbo_k_pct, 0) / list.length : 0;
  const avgEv = list.length ? list.reduce((a,b) => a + (b.avg_ev_kmh || 0), 0) / list.length : 0;
  const avgOps = list.length ? list.reduce((a,b) => a + b.pre_ops_plus, 0) / list.length : 0;
  document.getElementById("bKpis").innerHTML = `
    <div class="kpi"><div class="k-label">현실적 타자 후보 (FA·4A)</div><div class="k-val">${DATA.counts.bat_real}명</div><div class="k-sub">전체 642명 중 · FA/방출 ${DATA.counts.bat_fa}명</div></div>
    <div class="kpi"><div class="k-label">필터 상위 평균 보정 OPS+</div><div class="k-val">${list.length ? avgOps.toFixed(1) : "-"}</div><div class="k-sub">표시 ${list.length}명</div></div>
    <div class="kpi"><div class="k-label">평균 예상 KBO K%</div><div class="k-val">${list.length ? pct(avgK) : "-"}</div><div class="k-sub">낮을수록 안정 컨택</div></div>
    <div class="kpi"><div class="k-label">평균 타구속도</div><div class="k-val">${list.length ? avgEv.toFixed(1) + " km/h" : "-"}</div><div class="k-sub">2026 AAA·MLB 트래킹</div></div>`;

  // B1 Quadrant SVG (Reversed X = K%, Y = BB%)
  const W = 540, H = 280, pL = 46, pR = 20, pT = 18, pB = 36;
  const sx = k => pL + ((0.30 - k) / 0.20) * (W - pL - pR);
  const sy = bb => pT + ((0.16 - bb) / 0.12) * (H - pT - pB);
  const posCol = {"1루수 (1B)":"#1d4ed8","코너 외야 (LF/RF)":"#0f766e","중견수 (CF)":"#d97706","내야 (2B/3B/SS)":"#7c3aed"};

  let svg1 = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="타자 K% vs BB% 사분면">`;
  svg1 += `<rect x="${pL}" y="${pT}" width="${W-pL-pR}" height="${H-pT-pB}" fill="#fafcff" stroke="#d8e1ec"/>`;
  svg1 += `<rect x="${sx(0.22)}" y="${pT}" width="${W-pR-sx(0.22)}" height="${sy(0.09)-pT}" fill="#dcfce7" fill-opacity="0.35"/>`;
  svg1 += `<line x1="${sx(0.22)}" y1="${pT}" x2="${sx(0.22)}" y2="${H-pB}" stroke="#64748b" stroke-dasharray="4 3"/>`;
  svg1 += `<line x1="${pL}" y1="${sy(0.09)}" x2="${W-pR}" y2="${sy(0.09)}" stroke="#64748b" stroke-dasharray="4 3"/>`;
  svg1 += `<text x="${W-pR-6}" y="${pT+14}" text-anchor="end" font-size="10" font-weight="600" fill="#166534">핵심 타깃 (K≤22% · BB≥9%)</text>`;
  [0.28,0.24,0.20,0.16,0.12].forEach(k => svg1 += `<text x="${sx(k)}" y="${H-16}" text-anchor="middle" font-size="9.5" fill="#52627a">${Math.round(k*100)}%</text>`);
  [0.06,0.09,0.12,0.15].forEach(bb => svg1 += `<text x="${pL-6}" y="${sy(bb)+3}" text-anchor="end" font-size="9.5" fill="#52627a">${Math.round(bb*100)}%</text>`);
  svg1 += `<text x="${(pL+W-pR)/2}" y="${H-3}" text-anchor="middle" font-size="10" fill="#52627a">예상 KBO K% (오른쪽일수록 저삼진)</text>`;
  const b1Placed = [];
  list.forEach((b, i) => {
    const cx = sx(Math.max(0.11, Math.min(0.29, b.pred_kbo_k_pct)));
    const cy = sy(Math.max(0.045, Math.min(0.155, b.pred_kbo_bb_pct)));
    const r = Math.max(4.5, Math.min(10, (b.pre_ops_plus - 105) / 4));
    const col = posCol[b.pos_group] || "#475569";
    svg1 += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.78" stroke="#fff" stroke-width="1"/>`;
    if (i < 8) {
      let lx = cx + r + 4, ly = cy + 3;
      if (!b1Placed.some(p => Math.abs(p.x - lx) < 64 && Math.abs(p.y - ly) < 13)) {
        b1Placed.push({x: lx, y: ly});
        svg1 += `<text x="${lx}" y="${ly}" font-size="9.5" fill="#10243e">${esc(b.name_en)}</text>`;
      }
    }
  });
  svg1 += `</svg>`;
  document.getElementById("bQuadSvg").innerHTML = svg1;

  // B2 EV vs HardHit%
  const sx2 = ev => pL + ((ev - 132) / 22) * (W - pL - pR);
  const sy2 = hh => pT + ((0.62 - hh) / 0.36) * (H - pT - pB);
  const spCol = {"당겨치기형 (Pull)":"#b91c1c","전방향 스프레이형 (Balanced)":"#1d4ed8","밀어치기·스프레이형 (Oppo)":"#0f766e"};
  let svg2 = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="타자 평균 타구속도 vs HardHit%">`;
  svg2 += `<rect x="${pL}" y="${pT}" width="${W-pL-pR}" height="${H-pT-pB}" fill="#fafcff" stroke="#d8e1ec"/>`;
  [135,140,145,150].forEach(ev => svg2 += `<text x="${sx2(ev)}" y="${H-16}" text-anchor="middle" font-size="9.5" fill="#52627a">${ev}</text>`);
  [0.30,0.40,0.50,0.60].forEach(hh => svg2 += `<text x="${pL-6}" y="${sy2(hh)+3}" text-anchor="end" font-size="9.5" fill="#52627a">${Math.round(hh*100)}%</text>`);
  svg2 += `<text x="${(pL+W-pR)/2}" y="${H-3}" text-anchor="middle" font-size="10" fill="#52627a">평균 타구속도 EV (km/h)</text>`;
  const b2Placed = [];
  list.forEach((b, i) => {
    if (!b.avg_ev_kmh || !b.hard_hit_pct) return;
    const cx = sx2(Math.max(133, Math.min(153, b.avg_ev_kmh)));
    const cy = sy2(Math.max(0.27, Math.min(0.61, b.hard_hit_pct)));
    const r = 4.5 + (b.barrel_pct || 0) * 22;
    const col = spCol[b.spray_type] || "#475569";
    svg2 += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.75" stroke="#fff" stroke-width="1"/>`;
    if (i < 8) {
      let lx = cx + r + 4, ly = cy + 3;
      if (!b2Placed.some(p => Math.abs(p.x - lx) < 68 && Math.abs(p.y - ly) < 13)) {
        b2Placed.push({x: lx, y: ly});
        svg2 += `<text x="${lx}" y="${ly}" font-size="9.5" fill="#10243e">${esc(b.name_en)}</text>`;
      }
    }
  });
  svg2 += `</svg>`;
  document.getElementById("bEvSvg").innerHTML = svg2;

  document.getElementById("bTable").innerHTML = `
    <table>
      <thead><tr><th class="num">#</th><th>선수</th><th>포지션</th><th>로스터</th><th class="num">보정OPS+</th><th class="num">예상K%</th><th class="num">예상BB%</th><th class="num">평균EV</th><th class="num">HardHit%</th><th class="num">Pull%</th><th>90% 신호</th></tr></thead>
      <tbody>${list.slice(0, 12).map(b => `
        <tr>
          <td class="num">${Math.round(b.realistic_rank)}</td>
          <td><strong>${esc(b.name_en)}</strong> (${esc(b.hand_ko)})</td>
          <td>${esc(b.primary_pos)}</td>
          <td><span class="pill ${b.roster_tier==='FA·방출·비MLB'?'pill-fa':'pill-4a'}">${esc(b.roster_tier)}</span></td>
          <td class="num">${num(b.pre_ops_plus,1)}</td>
          <td class="num">${pct(b.pred_kbo_k_pct)}</td>
          <td class="num">${pct(b.pred_kbo_bb_pct)}</td>
          <td class="num">${num(b.avg_ev_kmh,1)}</td>
          <td class="num">${pct(b.hard_hit_pct)}</td>
          <td class="num">${pct(b.pull_pct)}</td>
          <td>${esc(b.pi90_signal)}</td>
        </tr>`).join("")}
      </tbody>
    </table>`;
}

function renderD3() {
  // V1 League Env OPS Trend
  const W = 540, H = 260, pL = 46, pR = 54, pT = 18, pB = 34;
  const sx = yr => pL + ((yr - 2019) / 7) * (W - pL - pR);
  const sy = ops => pT + ((0.88 - ops) / 0.19) * (H - pT - pB);
  let svg1 = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="2019-2026 리그별 평균 OPS 추이">`;
  svg1 += `<rect x="${pL}" y="${pT}" width="${W-pL-pR}" height="${H-pT-pB}" fill="#fafcff" stroke="#d8e1ec"/>`;
  [0.70,0.75,0.80,0.85].forEach(o => {
    svg1 += `<line x1="${pL}" y1="${sy(o)}" x2="${W-pR}" y2="${sy(o)}" stroke="#edf2f7"/>`;
    svg1 += `<text x="${pL-6}" y="${sy(o)+3}" text-anchor="end" font-size="9.5" fill="#52627a">${o.toFixed(2)}</text>`;
  });
  for (let yr=2019; yr<=2026; yr++) svg1 += `<text x="${sx(yr)}" y="${H-14}" text-anchor="middle" font-size="9.5" fill="#52627a">${yr}</text>`;

  ["PCL","IL","KBO","MLB"].forEach(lg => {
    const pts = DATA.env.filter(e => e.league_group === lg && e.lg_ops > 0).sort((a,b)=>a.season-b.season);
    if (!pts.length) return;
    const col = LEAGUE_COLORS[lg];
    const d = pts.map((p,i) => `${i===0?'M':'L'}${sx(p.season)},${sy(p.lg_ops)}`).join(" ");
    svg1 += `<path d="${d}" fill="none" stroke="${col}" stroke-width="${lg==='PCL'?2.8:2}"/>`;
    pts.forEach(p => svg1 += `<circle cx="${sx(p.season)}" cy="${sy(p.lg_ops)}" r="3" fill="${col}"/>`);
    const last = pts[pts.length-1];
    svg1 += `<text x="${sx(last.season)+6}" y="${sy(last.lg_ops)+3}" font-size="10" font-weight="700" fill="${col}">${lg}</text>`;
  });
  svg1 += `</svg>`;
  document.getElementById("vEnvSvg").innerHTML = svg1;

  // V2 2026 Blind Validation Predicted vs Actual FIP-
  const sx2 = v => pL + ((v - 50) / 80) * (W - pL - pR);
  const sy2 = v => pT + ((130 - v) / 80) * (H - pT - pB);
  let svg2 = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="2026 투수 블라인드 예측 vs 실제 FIP-">`;
  svg2 += `<rect x="${pL}" y="${pT}" width="${W-pL-pR}" height="${H-pT-pB}" fill="#fafcff" stroke="#d8e1ec"/>`;
  svg2 += `<line x1="${sx2(50)}" y1="${sy2(50)}" x2="${sx2(130)}" y2="${sy2(130)}" stroke="#94a3b8" stroke-dasharray="4 3"/>`;
  [60,80,100,120].forEach(v => {
    svg2 += `<text x="${sx2(v)}" y="${H-16}" text-anchor="middle" font-size="9.5" fill="#52627a">${v}</text>`;
    svg2 += `<text x="${pL-6}" y="${sy2(v)+3}" text-anchor="end" font-size="9.5" fill="#52627a">${v}</text>`;
  });
  svg2 += `<text x="${(pL+W-pR)/2}" y="${H-3}" text-anchor="middle" font-size="10" fill="#52627a">예측 KBO FIP- (2025 동결 모델)</text>`;
  const v2Placed = [];
  DATA.val26_pit.forEach(v => {
    const cx = sx2(v.pred_kbo_fip_minus), cy = sy2(v.fip_minus);
    const col = v.fip_in90 ? "#0f766e" : "#b91c1c";
    const r = 4 + Math.sqrt(v.ip) / 3;
    svg2 += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}" fill-opacity="0.78" stroke="#fff"/>`;
    let lx = cx + r + 3, ly = cy + 3, anchor = "start";
    if (v2Placed.some(p => Math.abs(p.x - lx) < 42 && Math.abs(p.y - ly) < 12)) {
      lx = cx - r - 3;
      anchor = "end";
    }
    if (v2Placed.some(p => Math.abs(p.x - lx) < 42 && Math.abs(p.y - ly) < 12)) {
      ly = cy - r - 4;
      anchor = "middle";
      lx = cx;
    }
    v2Placed.push({x: lx, y: ly});
    svg2 += `<text x="${lx}" y="${ly}" text-anchor="${anchor}" font-size="9.5" fill="#10243e">${esc(v.player_name_ko)}</text>`;
  });
  svg2 += `</svg>`;
  document.getElementById("vValSvg").innerHTML = svg2;

  document.getElementById("vPi90Tbl").innerHTML = `
    <table>
      <thead><tr><th>구분</th><th>이탈 신호 규칙</th><th>검증 기간</th><th class="num">p-value</th><th>판정</th><th>신호 그룹 실적</th></tr></thead>
      <tbody>${DATA.pi90.map(r => {
        const cls = r.verdict.includes("채택") ? "pill-fa" : r.verdict.includes("기각") ? "pill-rej" : "pill-up";
        return `<tr>
          <td>${esc(r.role)}</td>
          <td>${esc(r.signal_rule)}</td>
          <td>${esc(r.sample_period)}</td>
          <td class="num">${num(r.p_value,3)}</td>
          <td><span class="pill ${cls}">${esc(r.verdict)}</span></td>
          <td>${esc(r.flag_outcome)}</td>
        </tr>`;
      }).join("")}</tbody>
    </table>`;
}

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.setAttribute("aria-selected", "false"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.setAttribute("aria-selected", "true");
    document.getElementById(btn.dataset.panel).classList.add("active");
  });
});
["pTierFilter","pHandFilter","pSigFilter"].forEach(id => document.getElementById(id).addEventListener("change", renderD1));
["bTierFilter","bPosFilter"].forEach(id => document.getElementById(id).addEventListener("change", renderD2));
document.getElementById("accentSelect").addEventListener("change", e => document.documentElement.style.setProperty("--accent", e.target.value));
document.getElementById("densitySelect").addEventListener("change", e => document.documentElement.dataset.density = e.target.value);

renderD1();
renderD2();
renderD3();
</script>
</body>
</html>
"""


def main() -> None:
    data = collect_data()
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data, ensure_ascii=False))
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"PREVIEW_HTML_OK {OUT_HTML} ({OUT_HTML.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
