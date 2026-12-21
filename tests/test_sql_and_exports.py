"""SQLite 뷰 무결성, 모델 산출물 스키마, Tableau 내보내기 CSV 품질 검증"""
import os
import sqlite3

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def test_db_and_views():
    con = sqlite3.connect(os.path.join("data", "kbo_scouting.db"))
    for v, min_rows in [
        ("v_kbo_bat_env", 11),
        ("v_kbo_pit_env", 11),
        ("v_us_bat_env", 50),
        ("v_us_pit_env", 50),
        ("v_panel_batters", 70),
        ("v_panel_pitchers", 140),
        ("v_candidates_2026_bat", 200),
        ("v_candidates_2026_pit", 100),
        ("v_candidates_2027_bat", 600),
        ("v_candidates_2027_pit", 400),
    ]:
        n = con.execute(f"SELECT COUNT(*) FROM {v}").fetchone()[0]
        assert n >= min_rows, f"{v}: expected >= {min_rows}, got {n}"
    # PCL 평균 OPS가 IL보다 높은지 확인 (2022~2026)
    pcl = con.execute("SELECT AVG(lg_ops) FROM v_us_bat_env WHERE season >= 2022 AND league_group = 'PCL'").fetchone()[0]
    il = con.execute("SELECT AVG(lg_ops) FROM v_us_bat_env WHERE season >= 2022 AND league_group = 'IL'").fetchone()[0]
    assert pcl > il + 0.02, f"Expected PCL OPS ({pcl:.3f}) > IL ({il:.3f}) + 0.02"
    max_us_yr = con.execute("SELECT MAX(season) FROM v_us_pit_env").fetchone()[0]
    assert max_us_yr >= 2026, f"Expected US env up to 2026, got {max_us_yr}"
    con.close()


def test_exports_and_results():
    bp = pd.read_csv(os.path.join("exports", "board_2027_pitchers.csv"))
    bb = pd.read_csv(os.path.join("exports", "board_2027_batters.csv"))
    ap = pd.read_csv(os.path.join("exports", "pitcher_arsenal_2027.csv"))
    assert os.path.exists(os.path.join("exports", "board_2026_pitchers.csv"))
    assert os.path.exists(os.path.join("exports", "board_2026_batters.csv"))
    assert len(bp) >= 400 and (bp["fip_minus_lo90"] < bp["pred_kbo_fip_minus"]).all()
    assert (bp["pred_kbo_fip_minus"] < bp["fip_minus_hi90"]).all()
    assert bp["kbo_comps"].notna().all()
    assert "Lyon Richardson" in set(bp["name_en"]), "Expected 2027 KBO signing Lyon Richardson in expanded pool"
    # 2026 기입단 vs 2027 신규 입단 상태·악센트 매칭 정합성 확인
    assert "KBO 2026 입단" in str(bp.loc[bp["name_en"] == "Davis Daniel", "kbo_signed_status"].iloc[0])
    assert "KBO 2027 입단" in str(bp.loc[bp["name_en"] == "Lyon Richardson", "kbo_signed_status"].iloc[0])
    assert "KBO 2027 입단" in str(bp.loc[bp["name_en"] == "José Suarez", "kbo_signed_status"].iloc[0])
    # 로스터 상태·구종·강점·단점·보완 포인트 무결성 확인
    for col in ("roster_tier", "current_org", "arsenal_summary", "scouting_pros", "scouting_cons", "improvement_plan"):
        assert bp[col].notna().all() and bp[col].astype(str).str.len().gt(0).all(), f"Missing pitcher {col}"
    assert (bp["is_40man"] == 1).sum() > 0 and (bp["roster_tier"] == "FA·방출·비MLB").sum() > 0
    assert (bp["roster_tier"] == "MLB 베테랑 FA (고액 예상)").sum() > 0, "Expected MLB veteran FA tier separation"
    assert bp.loc[bp["name_en"] == "Lyon Richardson", "roster_tier"].iloc[0] == "FA·방출·비MLB"
    assert len(ap) >= 1500 and ap["mlbam_id"].nunique() == len(bp)
    # 투수 RPM·무브먼트·포심IVB·선발 체력·90% 구간 확률/이탈 신호 무결성 확인 (0선발 불펜 전환은 ip_per_start 결측 허용)
    for col in ("fb_spin_rpm", "fb_ivb_in", "stamina_grade", "prob_kbo_above_avg", "prob_kbo_ace", "pi90_signal", "pi90_detail"):
        assert bp[col].notna().all(), f"Missing pitcher tracking/stamina/pi90 {col}"
    assert "ff_ivb_in" in bp.columns and bp["ff_ivb_in"].notna().sum() >= 300
    assert bp[bp["gs_latest"] >= 8]["ip_per_start"].notna().all(), "Missing ip_per_start on 8+ GS starters"
    assert bp["prob_kbo_above_avg"].between(0, 100).all() and bp["prob_kbo_ace"].between(0, 100).all()
    assert ap["avg_spin_rpm"].notna().mean() >= 0.99 and ap["ivb_in"].notna().all()

    assert len(bb) >= 600 and (bb["k_pct_lo90"] < bb["pred_kbo_k_pct"]).all()
    assert {"Edouard Julien", "Rece Hinds"}.issubset(set(bb["name_en"])), "Expected 2027 KBO signings in expanded batter pool"
    # 타자 CSV에 투수 전용 빈 컬럼이 혼입되지 않았는지 확인
    for pit_only in ("primary_fb_type", "fb_velo_mph", "fb_velo_kmh", "arsenal_summary", "pitch_types"):
        assert pit_only not in bb.columns, f"Unexpected pitcher column {pit_only} in batter board"
    assert bb["kbo_comps"].notna().all()
    for col in ("roster_tier", "current_org", "scouting_pros", "scouting_cons", "improvement_plan"):
        assert bb[col].notna().all() and bb[col].astype(str).str.len().gt(0).all(), f"Missing batter {col}"
    assert (bb["is_40man"] == 1).sum() > 0 and (bb["roster_tier"] == "FA·방출·비MLB").sum() > 0
    # 타자 타구속도·타구방향·수비 포지션·90% 구간 확률/이탈 신호 무결성 확인
    for col in ("avg_ev_kmh", "hard_hit_pct", "pull_pct", "cent_pct", "oppo_pct", "primary_pos", "pos_group", "pos_summary", "prob_k_under22", "prob_bb_over9", "pi90_signal", "pi90_detail"):
        assert bb[col].notna().all(), f"Missing batter tracking/fielding/pi90 {col}"
    assert bb["prob_k_under22"].between(0, 100).all() and bb["prob_bb_over9"].between(0, 100).all()

    vm = pd.read_csv(os.path.join("results", "val_translation_summary.csv"))
    vs = pd.read_csv(os.path.join("results", "val_skill_translation.csv"))
    assert len(vm) >= 20 and len(vs) == 6
    # 타자 K% 전환 상관 > 0.5 확인
    bk_r = float(vs[(vs["role"] == "B") & (vs["target"] == "kbo_k_pct")]["r"].iloc[0])
    assert bk_r > 0.5, f"Unexpected batter K% correlation: {bk_r}"
    # 2026 완전 블라인드 검증 산출물 및 2019~2025 OOF 스킬 컬럼 확인
    vp26 = pd.read_csv(os.path.join("exports", "val_2026_blind_pitchers.csv"))
    vb26 = pd.read_csv(os.path.join("exports", "val_2026_blind_batters.csv"))
    assert len(vp26[vp26["ip"] >= 40]) >= 10 and len(vb26[vb26["pa"] >= 100]) >= 7
    hp = pd.read_csv(os.path.join("exports", "historical_foreign_pitchers.csv"))
    hb = pd.read_csv(os.path.join("exports", "historical_foreign_batters.csv"))
    assert hp["oof_pred_k_pct"].notna().sum() >= 50 and hb["oof_pred_k_pct"].notna().sum() >= 30
    # 심화 검증 4건 및 2027 재계약 진단 산출물 무결성 확인
    pk = pd.read_csv(os.path.join("exports", "kbo_park_hr_env.csv"))
    ys = pd.read_csv(os.path.join("exports", "val_kbo_yoy_stability.csv"))
    rp27 = pd.read_csv(os.path.join("exports", "kbo_2027_resign_pitchers.csv"))
    rb27 = pd.read_csv(os.path.join("exports", "kbo_2027_resign_batters.csv"))
    trk = pd.read_csv(os.path.join("exports", "val_tracking_2426_pitchers.csv"))
    bt90 = pd.read_csv(os.path.join("exports", "val_pi90_backtest.csv"))
    assert len(pk) == 10 and len(ys) == 12
    assert len(rp27) >= 15 and len(rb27) >= 8 and len(trk) >= 30 and len(bt90) >= 6


if __name__ == "__main__":
    test_db_and_views()
    test_exports_and_results()
    print("SQL_AND_EXPORTS_OK")
