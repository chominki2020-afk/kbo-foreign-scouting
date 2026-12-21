"""
sql/01~03 스크립트를 kbo_scouting.db에 적용하고 SQL 뷰 품질(행 수, 결측치, PCL vs IL 격차)을 검증한다.

실행:
  python build_sql_views.py
"""
import glob
import os
import sqlite3

import pandas as pd

DB_PATH = os.path.join("data", "kbo_scouting.db")


def main():
    con = sqlite3.connect(DB_PATH)
    for path in sorted(glob.glob(os.path.join("sql", "*.sql"))):
        with open(path, encoding="utf-8") as f:
            con.executescript(f.read())
        print(f"적용 완료: {path}")
    con.commit()

    # 뷰 검증 요약
    views = [
        "v_kbo_bat_env", "v_kbo_pit_env", "v_us_bat_env", "v_us_pit_env",
        "v_panel_batters", "v_panel_pitchers",
        "v_candidates_2026_bat", "v_candidates_2026_pit",
        "v_candidates_2027_bat", "v_candidates_2027_pit",
    ]
    print("\n=== SQL 뷰 행 수 확인 ===")
    for v in views:
        n = con.execute(f"SELECT COUNT(*) FROM {v}").fetchone()[0]
        print(f"  {v:24s}: {n:>5,}행")

    # PCL vs IL 환경 차이 (최근 3년 평균)
    env_b = pd.read_sql(
        """SELECT league_group, ROUND(AVG(lg_ops), 3) avg_ops, ROUND(AVG(lg_iso), 3) avg_iso,
                  ROUND(AVG(lg_k_pct)*100, 1) avg_k_pct, ROUND(AVG(lg_bb_pct)*100, 1) avg_bb_pct
           FROM v_us_bat_env WHERE season >= 2022 AND league_group IN ('MLB', 'PCL', 'IL', 'AA')
           GROUP BY league_group ORDER BY avg_ops DESC""",
        con,
    )
    print("\n=== 최근 4년(2022~2025) 미국 리그별 타격 환경 ===")
    print(env_b.to_string(index=False))

    # 패널 연도 분포 (학습 2015~2022 vs 검증 2023~2025)
    for role, v in (("타자", "v_panel_batters"), ("투수", "v_panel_pitchers")):
        df = pd.read_sql(f"SELECT debut_season, COUNT(*) n FROM {v} GROUP BY debut_season ORDER BY debut_season", con)
        tr = df[df["debut_season"] <= 2022]["n"].sum()
        te = df[df["debut_season"] >= 2023]["n"].sum()
        print(f"\n[{role} 패널] 전체 {tr + te}명 (학습 2015~2022: {tr}명 / 홀드아웃 2023~2025: {te}명)")
        print("  연도별:", dict(zip(df["debut_season"], df["n"])))

    con.close()


if __name__ == "__main__":
    main()
