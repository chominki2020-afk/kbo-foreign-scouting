# Tableau Public 대시보드 3종 제작 가이드 (`kbo-foreign-scouting`)

`tableau/kbo_scouting_tableau.xlsx`를 Tableau Public에 연결해 **포트폴리오용 라이브 대시보드 3종**을 20~30분 안에 조립·발행하는 단계별 레시피입니다.

> **사전 준비물**
> - 데이터 파일: `tableau/kbo_scouting_tableau.xlsx` (9개 시트, 모든 비율 컬럼 `0~1` 소수 정규화 및 `mlbam_id` 조인 키 정리 완료)
> - 레이아웃 참고 미리보기: `tableau/dashboard_preview.html` (실제 2027 데이터로 렌더링된 3개 대시보드 완성 목표 화면)
> - 도구: **Tableau Public Desktop** (또는 `public.tableau.com` 웹 에디터)

---

## 0단계: 데이터 연결 및 관계(Relationship) 설정 (3분)

1. Tableau Public 실행 → 좌측 **연결 → Microsoft Excel** → `tableau/kbo_scouting_tableau.xlsx` 선택.
2. 데이터 원본(Data Source) 캔버스에서 **첫 번째 데이터 원본(`KBO_2027_Pitchers`)** 구성:
   - `Pitchers_2027` 시트를 캔버스 중앙으로 드래그.
   - `Arsenal_2027` 시트를 `Pitchers_2027` 오른쪽으로 드래그해 **관계(Relationship, 주황색 선)** 연결.
   - 관계 편집 창에서 **`mlbam_id = mlbam_id`** 확인 (다대일: 투수 1명 ↔ 구종 여러 행).
3. 나머지 시트는 상단 메뉴 **데이터 → 새 데이터 원본 → Microsoft Excel**로 같은 파일을 연결해 독립 데이터 원본으로 추가 (서로 단위가 달라 혼합 방지):
   - 데이터 원본 2 (`Batters_2027`): `Batters_2027` 시트
   - 데이터 원본 3 (`League_Env`): `League_Env` 시트
   - 데이터 원본 4 (`Val_2026_Pitchers`): `Val_2026_Pitchers` 시트
   - 데이터 원본 5 (`Val_2026_Batters`): `Val_2026_Batters` 시트
   - 데이터 원본 6 (`PI90_Backtest`): `PI90_Backtest` 시트

> **면접 포인트**: "왜 `Pitchers_2027`과 `Arsenal_2027`을 물리적 `JOIN` 대신 Tableau **Relationship(논리 계층)**으로 연결했나요?"
> → 투수 1명이 평균 5.4개 구종을 가지므로 단순 `JOIN`을 하면 투수 테이블의 예상 `FIP-`나 이닝 합계가 5.4배 중복 집계됩니다. Relationship은 시트별 집계 수준을 유지한 채 `mlbam_id` 필터만 정확히 전달합니다.

---

## 1단계: 공통 계산된 필드(Calculated Field) 등록 (3분)

상단 메뉴 **분석 → 계산된 필드 만들기**에서 아래 필드를 추가해 두면 대시보드 제작이 빨라집니다.

### `Pitchers_2027` 데이터 원본
| 필드 이름 | 수식 (복사·붙여넣기) | 용도 |
| --- | --- | --- |
| `FIP- 90% 구간 라벨` | `STR(ROUND([Pred Kbo Fip Minus], 1)) + " [" + STR(ROUND([Fip Minus Lo90], 0)) + "~" + STR(ROUND([Fip Minus Hi90], 0)) + "]"` | 랭킹 차트 레이블·툴팁 |
| `선발 즉시전력 여부` | `IF CONTAINS([Stamina Grade], "이닝이터") OR CONTAINS([Stamina Grade], "선발 적합") THEN "선발 즉시전력" ELSE "스윙맨·전환" END` | 선발 체력 원클릭 필터 |
| `포심 하이IVB 신호` | `IF CONTAINS([Pi90 Signal], "상방 잠재") THEN "상방 잠재 (IVB≥16in)" ELSE [Pi90 Signal] END` | 백테스트 검증 상방 신호 강조 |

### `Batters_2027` 데이터 원본
| 필드 이름 | 수식 | 용도 |
| --- | --- | --- |
| `컨택-선구안 사분면` | `IF [Pred Kbo K Pct] <= 0.22 AND [Pred Kbo Bb Pct] >= 0.09 THEN "핵심 타깃 (저K·고BB)" ELSEIF [Pred Kbo K Pct] <= 0.22 THEN "컨택형 (저K)" ELSEIF [Pred Kbo Bb Pct] >= 0.09 THEN "선구안·파워형 (고BB)" ELSE "하이리스크 (고K·저BB)" END` | 타자 사분면 색상/필터 |
| `K% 90% 구간 라벨` | `STR(ROUND([Pred Kbo K Pct]*100, 1)) + "% [" + STR(ROUND([K Pct Lo90]*100, 1)) + "~" + STR(ROUND([K Pct Hi90]*100, 1)) + "%]"` | 타자 툴팁 |

### `Val_2026_Pitchers` 데이터 원본
| 필드 이름 | 수식 | 용도 |
| --- | --- | --- |
| `90% 구간 적중 여부` | `IF [Fip In90] THEN "90% 구간 적중" ELSE "구간 이탈" END` | 2026 블라인드 검증 색상 |
| `평균 절대 오차(MAE)` | `ABS([Fip Minus] - [Pred Kbo Fip Minus])` | 상단 검증 KPI 카드 |

---

## 2단계: 대시보드 1 — 2027 투수 영입 보드 & 구종 무브먼트 맵 (8분)

### 시트 구성 (4개 시트)
1. **시트 `P1_KPI_요약`** (상단 KPI 배너)
   - 필터: `Candidate Group` = `현실적 후보 (FA·4A)` (이 필터를 **이 데이터 원본을 사용하는 모든 시트에 적용**으로 설정!)
   - 텍스트(Text)에 `COUNTD([Mlbam Id])` (후보 수), `AVG([Pred Kbo Fip Minus])` (평균 예상 FIP-), `AVG([Fb Velo Kmh])` (평균 직구 km/h), `AVG([Prob Kbo Above Avg])` (평균↑ 확률, 서식 `0.0%`) 배치.
2. **시트 `P2_투수_랭킹_90구간`** (좌측 메인 차트 — 덤벨/구간 바 + 점)
   - 행(Rows): `Name En` (정렬: `Pred Kbo Fip Minus` 오름차순 — 낮을수록 에이스)
   - 열(Columns): `Measure Values` (`Fip Minus Lo90`, `Fip Minus Hi90`) + 이중 축(Dual Axis)으로 `Pred Kbo Fip Minus`
   - 마크 1 (`Measure Values`): **라인(Line)**, 경로(Path)에 `Measure Names` → 90% 신뢰구간 가로 선 완성!
   - 마크 2 (`Pred Kbo Fip Minus`): **원(Circle)**, 색상 = `Roster Tier`, 레이블 = `FIP- 90% 구간 라벨`
   - 필터: `Name En` → **상위(Top) → 필드 기준 하위 20개 `Pred Kbo Fip Minus` (최솟값)** (또는 `Realistic Rank <= 20`)
   - 참조선(Analytics 탭): X축 `100` (KBO 평균, 회색 점선), `85` (에이스 기준, 초록 점선)
3. **시트 `P3_구종_무브먼트_맵`** (우측 상단 — `Arsenal_2027` 시트 기반)
   - 열(Columns): `Hb Arm In` (수평 무브먼트, 인치 — 차원/평균, 축 범위 `-22 ~ +22`)
   - 행(Rows): `Ivb In` (유도 수직 무브먼트 IVB, 인치 — 축 범위 `-18 ~ +24`)
   - 마크: **원(Circle)**, 세부정보 = `Pitch Type`, `Name En`
   - 색상 = `Pitch Name Ko`, 크기 = `Usage Pct` (구사율), 레이블 = `Pitch Name Ko` + `Avg Speed Kmh`
   - 참조선: X축 `0`, Y축 `0` (십자선) + Y축 `16` (포심 하이IVB 검증 임계선, 주황 점선)
   - 툴팁: 구종명, 구사율(`0.0%`), 평균 구속(km/h), 회전수(RPM), IVB/HB(in), 헛스윙률(`0.0%`)
4. **시트 `P4_선수_스카우팅_상세`** (우측 하단 요약 표)
   - 행(Rows): `Name En`, `Hand Ko`, `Debut Age`, `Roster Tier`, `Stamina Grade`, `Pi90 Signal`, `Arsenal Summary`, `Kbo Comps`
   - 툴팁(또는 텍스트)에 `Scouting Pros`, `Scouting Cons`, `Improvement Plan` 배치.

### 대시보드 조립 & 인터랙션 (`Dashboard 1: 2027 투수 영입 보드`)
- 크기: **고정 크기 → 일반 데스크톱 (`1360 × 820`)**
- 배치: 상단 `P1_KPI_요약` + 우측 필터 바(`Candidate Group`, `Hand Ko`, `선발 즉시전력 여부`, `Pi90 Signal`, `Kbo Signed Group`) / 좌측(55%) `P2_투수_랭킹_90구간` / 우측(45%) 상단 `P3_구종_무브먼트_맵` + 하단 `P4_선수_스카우팅_상세`.
- **핵심 동작 (Filter Action)**:
  - 상단 **대시보드 → 동작(Actions) → 동작 추가 → 필터**
  - 원본 시트: `P2_투수_랭킹_90구간` (선택 시 실행)
  - 대상 시트: `P3_구종_무브먼트_맵`, `P4_선수_스카우팅_상세`
  - 선택 해제 결과: **모든 값 표시** (또는 지정 선수 유지)
  - → 랭킹에서 **Blake Wehunt**나 **Ben Wereski**를 클릭하면 우측 구종 무브먼트 맵과 스카우팅 리포트가 즉시 해당 선수로 연동됩니다!

---

## 3단계: 대시보드 2 — 2027 타자 보드 & 타구·포지션 프로파일 (6분)

### 시트 구성 (3개 시트, `Batters_2027` 데이터 원본)
1. **시트 `B1_컨택_선구안_사분면`** (좌측 메인 산점도)
   - 필터: `Candidate Group` = `현실적 후보 (FA·4A)` (모든 타자 시트 공유)
   - 열(Columns): `Pred Kbo K Pct` (**축 반전(Reversed)** 체크! 오른쪽일수록 낮은 삼진율·우수 컨택)
   - 행(Rows): `Pred Kbo Bb Pct` (위쪽일수록 높은 볼넷률·우수 선구안)
   - 마크: **원(Circle)**, 세부정보 = `Name En`, 크기 = `Pre Ops Plus`, 색상 = `Pos Group`
   - 참조선: X축 `0.22` (22% 컨택 기준), Y축 `0.09` (9% 선구안 기준)
2. **시트 `B2_타구속도_하드히트`** (우측 상단 산점도)
   - 열(Columns): `Avg Ev Kmh` (평균 타구속도 km/h)
   - 행(Rows): `Hard Hit Pct` (서식 `0.0%`)
   - 마크: **원(Circle)**, 세부정보 = `Name En`, 색상 = `Spray Type`, 크기 = `Barrel Pct`
3. **시트 `B3_타자_상위_테이블`** (우측 하단 또는 하단 전체)
   - 행(Rows): `Realistic Rank`, `Name En`, `Primary Pos`, `Hand Ko`, `Roster Tier`, `Pi90 Signal`
   - 열(Columns): `Measure Names` (`Pre Ops Plus`, `Pred Kbo K Pct`, `Pred Kbo Bb Pct`, `Avg Ev Kmh`, `Hard Hit Pct`, `Pull Pct`, `Oppo Pct`)
- **동작(Filter Action)**: `B1_컨택_선구안_사분면` 또는 `B3_타자_상위_테이블`에서 선수 클릭 시 `B2_타구속도_하드히트` 하이라이트/필터 연동! 상단에 `Candidate Group`, `Pos Group`, `Hand Ko`, `Kbo Signed Group` 필터 배치.

---

## 4단계: 대시보드 3 — PCL·IL 환경 보정 & 2026 블라인드 검증 (6분)

### 시트 구성 (3개 시트)
1. **시트 `V1_리그별_OPS_추이`** (`League_Env` 데이터 원본)
   - 필터: `Season >= 2019`, `League Group` ∈ `{PCL, IL, MLB, KBO}`
   - 열(Columns): `Season` (연속형), 행(Rows): `Lg Ops` (축 범위 `0.68 ~ 0.86`, 0 포함 해제)
   - 색상 = `League Label` (`PCL` 주황 강조, `IL` 파랑, `KBO` 초록, `MLB` 회색)
   - 주석(Annotation): 2023~2026 구간에 `"PCL 평균 OPS 0.803 vs IL 0.767 (+36pt)"` 표시.
2. **시트 `V2_2026_투수_블라인드_검증`** (`Val_2026_Pitchers` 데이터 원본)
   - 필터: `Qual 40ip` = `40IP+ (검증 표본)`
   - 열(Columns): `Pred Kbo Fip Minus` (예측 FIP-), 행(Rows): `Fip Minus` (실제 2026 KBO FIP-)
   - 마크: **원(Circle)**, 세부정보 = `Player Name Ko`, `Name En`, 크기 = `Ip`, 색상 = `90% 구간 적중 여부`, 레이블 = `Player Name Ko`
   - Analytics 탭 → **추세선(선형)** 추가 (`r = +0.483` 시각화) + **참조선(대각선)** 또는 축 범위 동일 고정(`50 ~ 130`).
3. **시트 `V3_90구간_이탈신호_백테스트`** (`PI90_Backtest` 데이터 원본)
   - 행(Rows): `Role`, `Signal Rule`, `Sample Period`, `Flag Outcome`, `Rest Outcome`, `P Value`, `Verdict`
   - 색상(마크=사각형 하이라이트 표): `Verdict` (채택=초록, 경계/참고=노랑, 기각=회색/빨강) → **"틀린 가설 3종은 과감히 기각했다"**는 검증 철학을 한눈에 전달!

---

## 5단계: Tableau Public 발행 및 포트폴리오 링크 연결 (3분)

1. Tableau Public 상단 **파일 → Tableau Public에 저장(Save to Tableau Public)** 클릭 (무료 계정 로그인).
2. 통합 문서 제목: **`KBO 2027 Foreign Scouting Board (MLB/AAA → KBO)`**
3. 저장 후 브라우저에서 열리는 Tableau Public 프로필 페이지에서:
   - 설정(톱니바퀴) → **시트를 탭으로 표시(Show Sheets as Tabs)** ON → 방문자가 상단 탭으로 대시보드 1·2·3을 한 번에 넘겨볼 수 있습니다!
   - **설명(Description)**에 GitHub 저장소 URL과 Streamlit 앱 URL 기재.
4. 발행된 **Tableau Public 공유 URL**을 복사해 채팅에 알려 주시면, `README.md`, `README_EN.md`, 노션 포트폴리오 페이지에 라이브 배지·링크로 바로 연결해 드립니다.
