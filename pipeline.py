"""
전체 파이프라인을 순서대로 실행 (데이터 수집 → SQLite DB → SQL 분석 뷰 → 전환 모델·검증 → 2027 스카우팅 보드·Tableau 마트)

실행:
  python pipeline.py --list
  python pipeline.py
  python pipeline.py --from sql
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))

STEPS = [
    ("kbo", "KBO 공식 기록실(2015~2025) + 위키백과 한·영 외국인 명단 수집", ["fetch_kbo.py"]),
    ("mlb", "MLB Stats API(2012~2026 MLB·AAA·AA) + Baseball Savant Statcast 수집", ["fetch_mlb_milb.py"]),
    ("db", "SQLite DB 구축 및 외국인 선수 3자 ID 매칭", ["build_db.py"]),
    ("sql", "SQL 리그 환경 보정·정규화·외국인 패널·2026/2027 후보 뷰 생성", ["build_sql_views.py"]),
    ("model", "경험적 베이즈·2단계 스킬 분해 전환 모델 학습 및 시간 순서 검증", ["build_translation.py"]),
    ("roster", "2027 후보 40인 로스터·FA/계약 상태 및 2026 AAA 투수 구종·구속 수집", ["fetch_roster_arsenal.py", "--target", "2027"]),
    ("tracking", "2026 AAA·MLB 트래킹(RPM·무브·선발체력·타구속도/방향) 및 수비 포지션 수집", ["fetch_tracking_fielding.py", "--target", "2027"]),
    ("board", "2027 영입 후보 스카우팅 보드 및 Tableau 연계 CSV 내보내기", ["scouting_board.py", "--target", "2027"]),
]


if __name__ == "__main__":
    names = [s[0] for s in STEPS]
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--from", dest="start", choices=names)
    ap.add_argument("--only", choices=names)
    a = ap.parse_args()
    if a.list:
        for i, (n, desc, _) in enumerate(STEPS, 1):
            print(f"{i}. {n:<8} {desc}")
        raise SystemExit(0)

    todo = STEPS
    if a.only:
        todo = [s for s in STEPS if s[0] == a.only]
    elif a.start:
        todo = STEPS[names.index(a.start):]

    for n, desc, cmd in todo:
        t0 = time.time()
        print(f"\n=== [{n}] {desc}")
        subprocess.run([sys.executable, *cmd], cwd=ROOT, check=True)
        print(f"    완료 ({time.time() - t0:.1f}초)")
