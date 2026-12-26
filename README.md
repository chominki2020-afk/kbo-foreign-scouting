**Language:** **한국어** | [English](README_EN.md)

# ⚾ KBO Foreign Scouting: SQL · 경험적 베이즈 기반 MLB/AAA → KBO 외국인 선수 성적 전환 시스템

> KBO 공식 기록실(2015~2026) · 공식 MLB Stats API(2012~2026 MLB·AAA·AA) · Baseball Savant Statcast를 SQLite 관계형 DB로 통합해 만든 외국인 선수 리그 전환 모델과 **2027 영입 스카우팅 보드**.
> `baseball-ai`와 같은 검증 원칙(**시간 순서 검증 · 불확실성 구간 · 틀린 가설 기각**)으로 설계했다.

**▶ 온라인 데모: [kbo-foreign-scouting.streamlit.app](https://kbo-foreign-scouting-f3zmsk2lrv78ijgrl2wkzx.streamlit.app/)** (설치 없이 브라우저에서 2027 영입 보드·지표별 상위 %·검색 하이라이트·구종 차트·40인 로스터 필터 바로 실행)
**▶ Tableau Public 대시보드 (3탭): [KBO 2027 Foreign Scouting Board](https://public.tableau.com/shared/R9XPBZ4K7)** (투수 90% 구간 덤벨·구종 무브먼트 필터 액션 / 타자 K%·BB% 사분면·타구속도 / PCL·IL 환경 및 2026 블라인드 검증)

## 한눈에 보기

| 질문 | 답 (2019~2025 확장 윈도우 · 2023~2025 블라인드 홀드아웃 · 2026 블라인드 검증) |
| --- | --- |
| 트리플A(PCL vs IL) 환경 차이는 얼마나 큰가? | 최근 4년(2023~2026) 평균 OPS: **PCL `0.803` vs IL `0.767` (+36포인트)** vs MLB `0.721`. 원시 ERA로 보면 PCL 투수(`n=42`)를 실제보다 못한다고 과소평가(편향 `+3.3`, RMSE `20.4`) → SQL 리그 보정 후 편향 `+1.9`, RMSE `18.9` |
| 미국 성적 중 KBO로 가장 잘 이어지는 지표는? | **타자 삼진율 `r = +0.604 [+0.421, +0.747]` (`ρ = 0.633`, 90% 구간 89%)**, **타자 볼넷률 `r = +0.312` (구간 93%)**, **투수 삼진율 `r = +0.377`**, **투수 볼넷률 `r = +0.320` (구간 94%)**, **투수 K-BB% `r = +0.267`** |
| 투수 KBO 성적(`FIP-`)은 어떤 모델이 가장 정확한가? | **2단계 스킬 분해(미국→KBO K%·BB% 먼저 전환 → KBO 전체 투수 식으로 FIP- 재조립)**가 2023~2025 홀드아웃 **RMSE `17.2`** (`r = +0.213`, 90% 구간 92%)로 기준선(`18.1`)·원시 ERA(`18.1`)·직접 회귀(`19.2`)를 모두 앞섬 |
| 타자 종합 `OPS+`도 순위를 매길 수 있나? | **아니다.** KBO 구단이 이미 상위 타자만 골라 영입하는 **선발 편향(range restriction)** 때문에 종합 `OPS+` 직접 예측과 2단계 분해 모두 기준선(RMSE `28.5`)을 넘지 못함 → 검증된 **K%·BB% 전환 + PCL 보정 OPS+** 중심으로 보드 설계 |
| 입단 전 기록으로 "중도 퇴출"을 맞힐 수 있나? | **아니었다.** 타자 AUC `0.450`, 투수 AUC `0.376` (동전 던지기 이하). 부상·단기 적응·구단 인내심은 박스스코어로 예측 불가해 **퇴출 위험 점수 기능 폐기** |
| 부분 MLB Statcast(`EV·배럴·구속`)를 더하면 나아지나? | 4A 경계선 선수는 MLB 표본이 없거나 작아 오차가 개선되지 않음 → 기본 모델에서 제외 |
| **2026 KBO 실제 시즌 완전 블라인드 채점은?** | 2015~2025 동결 모델 → 2026 신규 외국인: **투수 2단계 `FIP-` RMSE `18.7`(기준선 `20.3`) · `r = +0.483` · `BB% r = +0.563`(90% 구간 `100%`)**, **타자 `K% r = +0.436` · `BB% r = +0.494`(구간 `100%`) · 미국 보정 `OPS+` 순위 `ρ = +0.690`** (보드 `#23` 힐리어드 OPS `0.967` · `#36` 카스트로 `0.928`, `validate_kbo_2026.py`) |
| **1년차→2년차 외국인 재계약 시 무엇을 봐야 하나?** | 2015~2026 연속 시즌(투수 94쌍·타자 47쌍): 투수 **`ERA-` 유지력은 `r = +0.065`**인 반면 `BB%(+0.437)`·`K%(+0.421)`·`FIP-(+0.240)` 유지, **`(ERA−FIP)` 격차 → 내년 ERA 변화 `r = −0.389`**(행운 그룹 내년 `+0.44` 악화). 타자 **`K%(+0.888)`·`BB%(+0.629)`·`ISO(+0.571)`** vs `BABIP(+0.239)` 회귀 → **2027 재계약 진단표** 제공 (`validate_deep_dives.py`) |
| **미국 `HR/9`·급락 추세·구종 트래킹·90% 이탈 신호 백테스트 결과는?** | 미국 `HR/9`(`r = −0.111`)·`GB%`(`+0.031`)·최근 급락(`+0.145`)은 모델 투입 **기각**; 2024~2026 신규 36명(5.8만 구) 중 **포심 `IVB`만 실제 KBO `K%`와 유의(`r = +0.324 [+0.05, +0.56]`, `≥16 in` 평균 `+3.8%p` 급등)**. 2019~2026 외표본 백테스트(`val_pi90_backtest.csv`)로 오탐 3종(투수 `HR/9≥1.35` p=0.749 · 타자 MLB 고삼진 p=0.935 · 타자 직전 하락 평균회귀 반등)은 보드에서 제거하고 포심 하이IVB(채택 p=0.033)·타자 AA/소표본(경계 p=0.066)만 유지 |

자세한 검증 과정과 기각된 가설은 [문제 해결 사례집 (사례 6개)](docs/CASE_STUDY.md)에 정리했다.

## 시스템 구조

```mermaid
flowchart TD
    S1["KBO 공식 기록실 2015~2026<br/>Basic1+Basic2 (학습 2015~25 · 블라인드 2026)"] --> DB["SQLite DB<br/>kbo_scouting.db"]
    S2["MLB Stats API 2012~2026<br/>MLB·AAA(PCL/IL)·AA (9.1만 행)"] --> DB
    S3["Baseball Savant 2015~2026<br/>MLB Statcast + 2026 AAA/MLB 트래킹"] --> DB
    S4["위키백과 한·영 외국인 명단<br/>3자 ID 매칭 (258명 중 251명·97.3%)"] --> DB
    DB --> SQL["SQL 분석 레이어 (sql/01~03)<br/>PCL·IL 보정 · 3년 가중 · 2027 후보 뷰"]
    SQL --> M["경험적 베이즈 + 2단계 스킬 분해<br/>2019~2025 확장 / 2026 완전 블라인드"]
    M --> OUT1["Streamlit 스카우팅 보드<br/>app.py (4개 탭 · 2027 보드)"]
    M --> OUT2["Tableau Public 3종 대시보드 + BI 마트<br/>tableau/kbo_scouting_tableau.xlsx · exports/*.csv"]
```

## SQL 분석 레이어 (`sql/`)

구단 데이터팀 실무 환경에 맞춰 전처리·환경 보정·피처 집계를 순수 SQL로 분리했다.

| 파일 | 역할 | 주요 SQL 기법 |
| --- | --- | --- |
| `sql/01_league_env.sql` | 연도·리그별 득점/투구 환경 기준표 (`PCL`·`2021 AAA W` 통합, `IL`·`2021 AAA E` 통합, `MEX` 제외) | CTE, 조건 집계, 복합 인덱스 최적화 |
| `sql/02_player_features.sql` | KBO 연도별 환경 보정(`OPS+`, `FIP-`, `ERA-`, `K-BB%`) + 미국 PCL·IL 분리 정규화 + Savant 결합 | `JOIN`, `LEFT JOIN`, `ROW_NUMBER() OVER` |
| `sql/03_foreign_panel.sql` | 외국인 데뷔 시즌 직전 3년(`t-3 ~ t-1`) 가중 패널(누수 차단) + 2026/2027 4A 영입 후보 풀 | 다중 CTE, 최근성×표본 가중 집계, `HAVING` 필터 |

## 실행 방법

```bash
pip install -r requirements.txt

# 방법 A: 이미 생성된 보드·검증 결과로 대시보드 바로 켜기
streamlit run app.py

# 방법 B: 원천 수집부터 DB·SQL·검증·보드까지 전체 재현
python pipeline.py --list
python pipeline.py

# 테스트 실행
python tests/test_sql_and_exports.py
python tests/test_tableau_mart.py
python tests/test_app.py
```

## Tableau Public 대시보드 & BI 마트 (`tableau/`, `exports/`)

- **라이브 대시보드 (Tableau Public 3탭)**: [KBO 2027 Foreign Scouting Board (MLB/AAA → KBO)](https://public.tableau.com/shared/R9XPBZ4K7) — `1. 2027 투수 영입 보드`(컨텍스트 필터 · 90% 구간 이중축 덤벨 · `mlbam_id` Relationship 구종 무브먼트 연동), `2. 2027 타자 영입 보드`(K% 반전×BB% 사분면 · 타구속도·HardHit%), `3. PCL·IL 환경 & 2026 검증`(리그 OPS 추이 · 2026 블라인드 회귀선 · 백테스트 채택/기각표)
- **`tableau/kbo_scouting_tableau.xlsx`** (`tableau/build_tableau_mart.py`로 재현, `tests/test_tableau_mart.py` 검증) — 9개 시트 통합 Excel 마트(모든 `%` 비율 `0~1` 정규화 · `mlbam_id` 조인 키 정리 · 제작 가이드 `tableau/TABLEAU_BUILD_GUIDE.md` 포함)
- 아래 `exports/*.csv` 18종은 Tableau Desktop·Excel에서 한글 깨짐 없이 바로 열 수 있도록 `UTF-8-SIG`로 함께 내보낸다.

- `exports/board_2027_pitchers.csv` — **2027 투수 후보 435명** (비40인 213명; 2024~2026 미국 성적 기반, 선발·스윙맨·26년 불펜 전환 과거 선발 포함; 2단계 `FIP-` [90% 구간]·평균↑/에이스 확률·백테스트 검증 90% 이탈 신호, 실시간 40인 로스터·고액 MLB 베테랑 FA·마이너 4A·FA/KBO 기입단 구분, 2026 AAA·MLB 직구 구속·RPM·IVB/HB 무브·포심 IVB·선발 체력 `IP/GS` 91.7%·후반 구속 유지력 62.3%, 강점·단점·보완 포인트, 과거 유사 KBO 외인 Top 3)
- `exports/pitcher_arsenal_2027.csv` — 2027 투수 후보 435명 전원(100%)의 2026 구종별 구사율·평균 구속(mph/km/h)·RPM·수직/수평 무브(IVB/HB)·익스텐션·헛스윙률 상세 테이블 (2,356행)
- `exports/board_2027_batters.csv` — **2027 타자 후보 642명** (비40인 394명; 2024~2026 미국 성적·100PA+ 단축 시즌 포함; 검증된 K%·BB% [90% 구간]·`K≤22%`/`BB≥9%` 확률·백테스트 검증 90% 이탈 신호, PCL 보정 OPS+, 실시간 40인 로스터·고액 MLB 베테랑 FA·4A·FA/KBO 기입단 구분, 2026 AAA·MLB 타구속도 EV·HardHit%·Barrel%·타구방향 Pull/Cent/Oppo%·실제 수비 포지션/이닝 100%, 강점·단점·보완 포인트, 과거 유사 KBO 외인 Top 3)
- `exports/val_pi90_backtest.csv` — 2019~2026 외표본 90% 이탈 신호(`pi90_signal`) 채택·기각 백테스트 결과표
- `exports/board_2026_pitchers.csv` / `board_2026_batters.csv` / `pitcher_arsenal_2026.csv` — 2026 블라인드 검증 재현용 2026 동결 보드 아카이브
- `exports/historical_foreign_pitchers.csv` / `historical_foreign_batters.csv` — 2015~2025 실제 외국인 성적 + OOF 검증 예측
- `exports/league_env_batting.csv` / `league_env_pitching.csv` — 2012~2026 미국(MLB·PCL·IL·AA) 및 2015~2025 KBO 환경 비교표

## 한계 및 참고

- **표본 크기와 선발 편향**: KBO 외국인 타자(PA≥100)는 11년간 70명, 투수(IP≥40)는 140명이다. 이미 각 구단이 선별한 상위권 선수들만 모인 표본이라 종합 성적(`OPS+`, `ERA-`) 예측 분산이 크다.
- **세부 계약 조건 한계**: MLB 30개 구단 실시간 40인 로스터·마이너 소속·FA/방출 여부는 공식 Stats API로 반영해 40인 로스터 선수를 기본 제외한다. 다만 KBO 신규 외국인 연봉 상한(100만 달러) 대비 실제 시장가, 마이너 계약의 해외 옵트아웃/이적료 조항은 공개 API에 없어 최종 영입 검토 시 별도 확인이 필요하다.
- **원천 데이터 제외**: KBO·MLB·Savant 원천 CSV와 `kbo_scouting.db`는 `.gitignore`로 제외했으며 `python pipeline.py`로 재현할 수 있다.
