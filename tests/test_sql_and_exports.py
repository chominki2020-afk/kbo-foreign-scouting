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
    ]:
        n = con.execute(f"SELECT COUNT(*) FROM {v}").fetchone()[0]
        assert n >= min_rows, f"{v}: expected >= {min_rows}, got {n}"
    # PCL 평균 OPS가 IL보다 높은지 확인 (2022~2025)
    pcl = con.execute("SELECT AVG(lg_ops) FROM v_us_bat_env WHERE season >= 2022 AND league_group = 'PCL'").fetchone()[0]
    il = con.execute("SELECT AVG(lg_ops) FROM v_us_bat_env WHERE season >= 2022 AND league_group = 'IL'").fetchone()[0]
    assert pcl > il + 0.02, f"Expected PCL OPS ({pcl:.3f}) > IL ({il:.3f}) + 0.02"
    con.close()


def test_exports_and_results():
    bp = pd.read_csv(os.path.join("exports", "board_2026_pitchers.csv"))
    bb = pd.read_csv(os.path.join("exports", "board_2026_batters.csv"))
    assert len(bp) >= 100 and (bp["fip_minus_lo90"] < bp["pred_kbo_fip_minus"]).all()
    assert (bp["pred_kbo_fip_minus"] < bp["fip_minus_hi90"]).all()
    assert bp["kbo_comps"].notna().all()
    assert len(bb) >= 200 and (bb["k_pct_lo90"] < bb["pred_kbo_k_pct"]).all()
    assert bb["kbo_comps"].notna().all()

    vm = pd.read_csv(os.path.join("results", "val_translation_summary.csv"))
    vs = pd.read_csv(os.path.join("results", "val_skill_translation.csv"))
    assert len(vm) >= 20 and len(vs) == 6
    # 타자 K% 전환 상관 > 0.5 확인
    bk_r = float(vs[(vs["role"] == "B") & (vs["target"] == "kbo_k_pct")]["r"].iloc[0])
    assert bk_r > 0.5, f"Unexpected batter K% correlation: {bk_r}"


if __name__ == "__main__":
    test_db_and_views()
    test_exports_and_results()
    print("SQL_AND_EXPORTS_OK")
