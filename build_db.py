"""
수집한 CSV(KBO, MLB/AAA/AA, Baseball Savant, 위키백과 외국인 명단)를
SQLite 데이터베이스(data/kbo_scouting.db)로 적재하고,
외국인 선수 ID 매칭 테이블(foreign_crosswalk) 및 매칭 품질 검증표를 생성한다.

실행:
  python build_db.py
"""
import os
import re
import sqlite3
import unicodedata

import pandas as pd

DATA_DIR = "data"
DB_PATH = os.path.join(DATA_DIR, "kbo_scouting.db")

# KBO 등록명과 위키백과 영문/한글 표기 차이나 흔한 약칭 보정 (검증 로그에서 확인된 예외용)
KO_ALIAS = {
    "버나디나": "로저 버나디나",
    "로맥": "제이미 로맥",
    "러프": "다린 러프",
    "스크럭스": "재비어 스크럭스",
    "초이스": "마이클 초이스",
    "로하스": "멜 로하스 주니어",
    "샌즈": "제리 샌즈",
    "터커": "프레스턴 터커",
    "라모스": "로베르토 라모스",
    "오스틴": "오스틴 딘",
    "도슨": "로니 도슨",
    "에레디아": "기예르모 에레디아",
    "데이비슨": "맷 데이비슨",
    "페라자": "요나단 페라자",
    "레이예스": "빅터 레이예스",
    "카디네스": "루벤 카디네스",
    "디아즈": "르윈 디아즈",
    "맥키넌": "데이비드 맥키넌",
    "소크라테스": "소크라테스 브리토",
    "피렐라": "호세 피렐라",
    "푸이그": "야시엘 푸이그",
    "알포드": "앤서니 알포드",
    "보어": "저스틴 보어",
    "페르난데스": "호세 미겔 페르난데스",
    "로사리오": "윌린 로사리오",
    "테임즈": "에릭 테임즈",
    "나바로": "야마이코 나바로",
    "히메네스": "루이스 히메네스",
    "아두치": "짐 아두치",
    "번즈": "앤디 번즈",
    "플로레스": "라몬 플로레스",
    "모타": "호세 모타",
    "힐리": "라이언 힐리",
    "크론": "케빈 크론",
    "마티니": "닉 마티니",
    "팔카": "다니엘 팔카",
    "터크먼": "마이크 터크먼",
    "오그레디": "브라이언 오그레디",
    "러셀": "애디슨 러셀",
    "가르시아": "로벨 가르시아",
    "페디": "에릭 페디",
    "하트": "카일 하트",
    "네일": "제임스 네일",
    "엔스": "디트릭 엔스",
    "헤이수스": "엔마누엘 데 헤이수스",
    "후라도": "아리엘 후라도",
    "벤자민": "웨스 벤자민",
    "쿠에바스": "윌리엄 쿠에바스",
    "뷰캐넌": "데이비드 뷰캐넌",
    "수아레즈": "앨버트 수아레즈",
    "루친스키": "드류 루친스키",
    "린드블럼": "조쉬 린드블럼",
    "니퍼트": "더스틴 니퍼트",
    "해커": "에릭 해커",
    "소사": "헨리 소사",
    "켈리": "케이시 켈리",
    "요키시": "에릭 요키시",
    "스트레일리": "댄 스트레일리",
    "알칸타라": "라울 알칸타라",
    "미란다": "아리엘 미란다",
    "폰트": "윌머 폰트",
    "플럿코": "아담 플럿코",
    "반즈": "찰리 반즈",
    "윌커슨": "애런 윌커슨",
    "코너": "코너 시볼드",
    "레예스": "데니 레예스",
    "와이스": "라이언 와이스",
    "바리아": "하이메 바리아",
    "라우어": "에릭 라우어",
    "크로우": "윌 크로우",
    "발라조빅": "조던 발라조빅",
    "시라카와": "시라카와 케이쇼",
    "폰세": "코디 폰세",
    "로건": "로건 앨런",
    "콜어빈": "콜 어빈",
    "치리노스": "요니 치리노스",
    "앤더슨": "드류 앤더슨",
    "화이트": "미치 화이트",
    "올러": "아담 올러",
    "감보아": "알렉 감보아",
    "데이비슨": "맷 데이비슨",
    "베탄코트": "크리스티안 베탕코우르트",
    "스크럭스": "재비어 스크러그스",
    "애디튼": "닉 에디튼",
    "마켈": "파커 마켈",
    "아델만": "팀 애들먼",
    "애들먼": "팀 애들먼",
    "오간도": "알렉시 오간도",
    "서캠프": "에릭 서캠프",
    "고메즈": "헥터 고메즈",
    "고메스": "헥터 고메즈",
    "한나한": "잭 한나한",
    "마르테": "앤디 마르테",
    "마리몬": "슈가 마리몬",
    "윌리엄슨": "맥 윌리엄슨",
}

# 흔한 영어 이름 변형 (nickname -> formal / alternate)
EN_ALIAS = {
    "jim adduci": "james adduci",
    "josh lindblom": "joshua lindblom",
    "dan straily": "daniel straily",
    "drew rucinski": "andrew rucinski",
    "drew anderson": "andrew anderson",
    "drew gagnon": "andrew gagnon",
    "mike tuchman": "michael tauchman",
    "mike tauchman": "michael tauchman",
    "matt davidson": "matthew davidson",
    "nick martini": "nicholas martini",
    "nick kingham": "nicholas kingham",
    "chris flexen": "christopher flexen",
    "jaime barria": "jaime barria",
    "jose miguel fernandez": "jose fernandez",
    "socrates brito": "socrates brito",
    "enmanuel de jesus": "enmanuel de jesus",
    "willie cuevas": "william cuevas",
    "jake brigham": "jacob brigham",
    "zach reks": "zachary reks",
    "zack godley": "zachary godley",
    "ben lively": "benjamin lively",
    "alex wilson": "alexander wilson",
    "sam gaviglio": "samuel gaviglio",
    "wes benjamin": "wesley benjamin",
    "tyler wilson": "philip tyler wilson",
    "rich hill": "richard hill",
    "tony sipp": "anthony sipp",
    "charlie barnes": "charles barnes",
    "mitch white": "mitchell white",
    "logan allen": "logan allen",
    "kyle hart": "kyle hart",
    "james naile": "james naile",
    "cody ponce": "cody ponce",
    "cole irvin": "cole irvin",
    "yonny chirinos": "yonny chirinos",
    "denyi reyes": "denyi reyes",
    "connor seabold": "connor seabold",
    "ryan weiss": "ryan weiss",
    "eric lauer": "eric lauer",
    "will crowe": "william crowe",
    "jordan balazovic": "jordan balazovic",
    "eric fedde": "erick fedde",
    "erick fedde": "erick fedde",
    "mel rojas jr": "mel rojas",
    "ruben cardenas": "ruben cardenas",
    "victor reyes": "victor reyes",
    "yonathan perlaza": "yonathan perlaza",
    "guillermo heredia": "guillermo heredia",
    "austin dean": "austin dean",
    "ronnie dawson": "ronnie dawson",
    "lewin diaz": "lewin diaz",
    "david mckinnon": "david mckinnon",
    "henry ramos": "henry ramos",
    "roberto ramos": "roberto ramos",
    "addison russell": "addison russell",
    "robel garcia": "robel garcia",
}


def norm_en(name):
    if not name or pd.isna(name):
        return ""
    s = unicodedata.normalize("NFKD", str(name))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    s = re.sub(r"[^a-z\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_ko(name):
    if not name or pd.isna(name):
        return ""
    return re.sub(r"\s+", "", str(name)).strip()


def is_likely_korean_native(name_ko):
    """순수 한국 성+이름 2~3글자 패턴 여부 (단, KBO 외인 2글자 등록명 '러프','하트','네일','엔스','폰트','보어','크론','반즈','폰세','로맥','로건','샌즈','소사' 등은 위키 명단과 대조)"""
    s = norm_ko(name_ko)
    # 4글자 이상이거나 외국 성씨에 흔한 글자 포함 시 외인 후보로 허용; 실제 판정은 위키 명단 정확 매칭으로 수행
    return len(s) == 3 and s[0] in "김이박최정강조윤장임한오서신권황안송전홍유고문양손배백허남심노하곽성차주우구민진지엄채원천방공현함변염여추도소석선설마길연위표명기반라왕금옥육인맹제모탁국어은편"


def build_crosswalk(kbo_bat, kbo_pit, wiki, milb_bat, milb_pit):
    """KBO 선수(kbo_player_id) ↔ 위키백과(영문명·데뷔연도) ↔ MLB/MiLB(mlbam_id) 3자 매칭"""
    # 1) KBO 선수별 요약 (역할, 첫 시즌, 마지막 시즌, 총 PA/IP)
    kb = kbo_bat.groupby("kbo_player_id").agg(
        player_name_ko=("player_name_ko", "first"),
        first_kbo_season=("season", "min"),
        last_kbo_season=("season", "max"),
        kbo_seasons=("season", "nunique"),
        kbo_volume=("pa", "sum"),
        kbo_teams=("team_name", lambda s: ",".join(sorted(set(s.dropna())))),
    ).reset_index()
    kb["role"] = "B"

    kp = kbo_pit.groupby("kbo_player_id").agg(
        player_name_ko=("player_name_ko", "first"),
        first_kbo_season=("season", "min"),
        last_kbo_season=("season", "max"),
        kbo_seasons=("season", "nunique"),
        kbo_volume=("ip", "sum"),
        kbo_teams=("team_name", lambda s: ",".join(sorted(set(s.dropna())))),
    ).reset_index()
    kp["role"] = "P"

    # KBO 투타 겸업/극소 타석 투수 제거: 주 역할 선택
    kbo_all = pd.concat([kb, kp], ignore_index=True)
    # 같은 kbo_player_id가 둘 다 있으면 타석/이닝 기준으로 주 역할 선택
    kbo_all["score"] = kbo_all.apply(lambda r: r["kbo_volume"] if r["role"] == "B" else r["kbo_volume"] * 4.0, axis=1)
    kbo_all = kbo_all.sort_values("score", ascending=False).drop_duplicates("kbo_player_id").drop(columns=["score"])

    # 2) 위키백과 외국인 명단 토큰 인덱스 (2010+ 데뷔 중심으로 하되 전체 유지)
    wk = wiki.copy()
    wk["name_en_norm"] = wk["name_en"].map(norm_en)
    wk["name_ko_full"] = wk["name_ko"].map(norm_ko)
    wk["ko_tokens"] = wk["name_ko"].map(lambda s: [norm_ko(t) for t in re.split(r"[\s·\-]+", str(s)) if len(norm_ko(t)) >= 2])

    # 3) MLB/MiLB 이름 → mlbam_id 인덱스 (역할별 + 전체)
    def build_mlb_index(df):
        sub = df.dropna(subset=["mlbam_id", "player_name"]).copy()
        sub["en_norm"] = sub["player_name"].map(norm_en)
        sub["last_tok"] = sub["en_norm"].map(lambda s: s.split()[-1] if s else "")
        grp = sub.groupby(["mlbam_id", "en_norm"]).agg(
            player_name=("player_name", "first"),
            min_yr=("season", "min"),
            max_yr=("season", "max"),
            seasons=("season", lambda s: set(s.astype(int))),
        ).reset_index()
        by_name = {}
        for _, r in grp.iterrows():
            by_name.setdefault(r["en_norm"], []).append(r)
        return by_name, grp

    mlb_idx = {
        "B": build_mlb_index(milb_bat),
        "P": build_mlb_index(milb_pit),
    }

    def find_mlbam(en_name, role, first_kbo_yr):
        en_n = norm_en(en_name)
        cands = []
        for q in [en_n, EN_ALIAS.get(en_n, "")]:
            if not q:
                continue
            cands.extend(mlb_idx[role][0].get(q, []))
        # 역할 테이블에 없으면 반대쪽/전체(예: 외야수 등록인데 투수 기록)가 아닌 성+이름 첫글자 매칭 시도
        if not cands:
            parts = en_n.split()
            if len(parts) >= 2:
                first_p, last_p = parts[0], parts[-1]
                grp = mlb_idx[role][1]
                sub = grp[grp["en_norm"].map(lambda s: s.endswith(" " + last_p) and s.startswith(first_p[:3]))]
                # 입단 직전 3년 안에 활동 기록이 있는 후보만 허용
                for _, r in sub.iterrows():
                    if any(first_kbo_yr - 4 <= y <= first_kbo_yr for y in r["seasons"]):
                        cands.append(r)
        if not cands:
            return None, None, "no_mlb_match"
        # 중복 제거 후 입단 직전 시즌 활동이 가장 가까운 선수 선택
        uniq = {int(c["mlbam_id"]): c for c in cands}.values()
        def rank(c):
            pre = [y for y in c["seasons"] if y < first_kbo_yr]
            gap = (first_kbo_yr - max(pre)) if pre else 99
            return (gap, abs(c["max_yr"] - (first_kbo_yr - 1)))
        best = min(uniq, key=rank)
        return int(best["mlbam_id"]), best["player_name"], "matched"

    # 4) KBO 각 선수를 위키백과 외국인 명단에 매칭
    matched_rows = []
    used_wiki = set()

    # 2015~2025 KBO에 등장한 선수들 중 위키 외국인 후보 매칭
    for _, kr in kbo_all.iterrows():
        ko = norm_ko(kr["player_name_ko"])
        role = kr["role"]
        f_yr = int(kr["first_kbo_season"])
        l_yr = int(kr["last_kbo_season"])

        # 후보 위키 행 탐색 (역할 일치 우선; ko_wiki 오분류 예외 허용)
        ko_alias_full = norm_ko(KO_ALIAS.get(ko, ""))
        cands = []
        for idx, wr in wk.iterrows():
            role_match = (wr["role"] == role)
            if not role_match and not (ko_alias_full and ko_alias_full == wr["name_ko_full"]):
                continue
            d_yr = wr["debut_year"]
            # 데뷔연도 정합성: KBO 기록은 2015년부터이므로 f_yr==2015면 d_yr<=2015 허용, f_yr>2015면 d_yr가 f_yr±1 (또는 재입단)
            if pd.notna(d_yr):
                d_yr = int(d_yr)
                if f_yr == 2015:
                    if not (2007 <= d_yr <= 2015):
                        continue
                else:
                    if not (f_yr - 2 <= d_yr <= f_yr + 1):
                        if not (2010 <= d_yr < f_yr and (ko == wr["name_ko_full"] or ko in wr["ko_tokens"] or (ko_alias_full and ko_alias_full == wr["name_ko_full"]))):
                            continue

            # 이름 매칭 점수 (영어 위키백과에 kbo_player_id_wiki가 있으면 최우선 정확 매칭)
            score = 0
            wpid = wr.get("kbo_player_id_wiki")
            if pd.notna(wpid) and int(wpid) == int(kr["kbo_player_id"]):
                score = 200
            elif ko == wr["name_ko_full"] or (ko_alias_full and ko_alias_full == wr["name_ko_full"]):
                score = 100
            elif ko in wr["ko_tokens"]:
                if is_likely_korean_native(ko):
                    continue
                score = 80
            elif len(ko) >= 3 and (ko in wr["name_ko_full"]):
                if is_likely_korean_native(ko):
                    continue
                score = 70
            elif len(ko) >= 2 and any(t.endswith(ko) or t.startswith(ko) for t in wr["ko_tokens"] if len(t) >= 3):
                if is_likely_korean_native(ko):
                    continue
                score = 72
            else:
                continue

            # 데뷔 연도 정확 일치 보너스
            if pd.notna(d_yr):
                if int(d_yr) == f_yr:
                    score += 15
                elif abs(int(d_yr) - f_yr) == 1:
                    score += 8
                else:
                    score -= abs(int(d_yr) - f_yr)
            cands.append((score, idx, wr))

        if not cands:
            continue
        cands.sort(key=lambda x: x[0], reverse=True)
        best_score, widx, wr = cands[0]
        if best_score < 70:
            continue
        used_wiki.add(widx)
        mlbam_id, mlb_name, status = find_mlbam(wr["name_en"], role, f_yr)
        matched_rows.append({
            "kbo_player_id": int(kr["kbo_player_id"]),
            "player_name_ko": kr["player_name_ko"],
            "name_en": wr["name_en"],
            "role": role,
            "wiki_debut_year": int(wr["debut_year"]) if pd.notna(wr["debut_year"]) else None,
            "first_kbo_season": f_yr,
            "last_kbo_season": l_yr,
            "kbo_seasons": int(kr["kbo_seasons"]),
            "kbo_teams": kr["kbo_teams"],
            "ever_released": int(wr["ever_released"]) if "ever_released" in wr and pd.notna(wr["ever_released"]) else 0,
            "mlbam_id": mlbam_id,
            "mlb_player_name": mlb_name,
            "match_status": status,
        })

    cw = pd.DataFrame(matched_rows).sort_values(["first_kbo_season", "role", "name_en"]).reset_index(drop=True)

    # 위키백과 2015~2025 데뷔 외국인 중 KBO에 매칭 안 된 선수 목록 (감사 로그용)
    wk_recent = wk[wk["debut_year"].between(2015, 2025, inclusive="both")]
    ucols = [c for c in ["name_en", "name_ko", "role", "debut_year", "source"] if c in wk_recent.columns]
    unmatched_wiki = wk_recent.loc[~wk_recent.index.isin(used_wiki), ucols].copy()
    return cw, unmatched_wiki


def main():
    kbo_bat = pd.read_csv(os.path.join(DATA_DIR, "kbo_batting.csv"))
    kbo_pit = pd.read_csv(os.path.join(DATA_DIR, "kbo_pitching.csv"))
    wiki = pd.read_csv(os.path.join(DATA_DIR, "wiki_foreign_kbo.csv"))
    milb_bat = pd.read_csv(os.path.join(DATA_DIR, "mlb_milb_batting.csv"))
    milb_pit = pd.read_csv(os.path.join(DATA_DIR, "mlb_milb_pitching.csv"))
    sav_bat = pd.read_csv(os.path.join(DATA_DIR, "savant_batting.csv"))
    sav_pit = pd.read_csv(os.path.join(DATA_DIR, "savant_pitching.csv"))

    cw, unmatched_wiki = build_crosswalk(kbo_bat, kbo_pit, wiki, milb_bat, milb_pit)

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    kbo_bat.to_sql("kbo_batting", con, index=False)
    kbo_pit.to_sql("kbo_pitching", con, index=False)
    wiki.to_sql("wiki_foreign_kbo", con, index=False)
    milb_bat.to_sql("mlb_milb_batting", con, index=False)
    milb_pit.to_sql("mlb_milb_pitching", con, index=False)
    sav_bat.to_sql("savant_batting", con, index=False)
    sav_pit.to_sql("savant_pitching", con, index=False)
    cw.to_sql("foreign_crosswalk", con, index=False)
    prof_csv = os.path.join(DATA_DIR, "candidate_profiles.csv")
    ars_csv = os.path.join(DATA_DIR, "candidate_pitch_arsenal.csv")
    if os.path.exists(prof_csv):
        pd.read_csv(prof_csv).to_sql("candidate_profiles", con, index=False)
        con.execute("CREATE INDEX idx_cprof_id ON candidate_profiles(mlbam_id)")
    if os.path.exists(ars_csv):
        pd.read_csv(ars_csv).to_sql("candidate_pitch_arsenal", con, index=False)
        con.execute("CREATE INDEX idx_cars_id ON candidate_pitch_arsenal(mlbam_id)")

    # 조회 성능을 위한 인덱스
    idx_sql = [
        "CREATE INDEX idx_kb_sp ON kbo_batting(season, kbo_player_id)",
        "CREATE INDEX idx_kp_sp ON kbo_pitching(season, kbo_player_id)",
        "CREATE INDEX idx_mb_sm ON mlb_milb_batting(season, sport_id, mlbam_id)",
        "CREATE INDEX idx_mp_sm ON mlb_milb_pitching(season, sport_id, mlbam_id)",
        "CREATE INDEX idx_sb_sm ON savant_batting(season, mlbam_id)",
        "CREATE INDEX idx_sp_sm ON savant_pitching(season, mlbam_id)",
        "CREATE INDEX idx_cw_kbo ON foreign_crosswalk(kbo_player_id)",
        "CREATE INDEX idx_cw_mlb ON foreign_crosswalk(mlbam_id)",
    ]
    for q in idx_sql:
        con.execute(q)
    con.commit()
    con.close()

    cw.to_csv(os.path.join(DATA_DIR, "foreign_crosswalk.csv"), index=False, encoding="utf-8-sig")
    unmatched_wiki.to_csv(os.path.join(DATA_DIR, "crosswalk_unmatched_wiki.csv"), index=False, encoding="utf-8-sig")

    tot = len(cw)
    ok_mlb = (cw["match_status"] == "matched").sum()
    b_ok = ((cw["role"] == "B") & (cw["match_status"] == "matched")).sum()
    p_ok = ((cw["role"] == "P") & (cw["match_status"] == "matched")).sum()
    print(f"DB 저장 완료: {DB_PATH}")
    print(f"  KBO 타자 {len(kbo_bat):,}행 · KBO 투수 {len(kbo_pit):,}행")
    print(f"  MLB/MiLB 타자 {len(milb_bat):,}행 · MLB/MiLB 투수 {len(milb_pit):,}행")
    print(f"  Savant 타자 {len(sav_bat):,}행 · Savant 투수 {len(sav_pit):,}행")
    print(f"  외국인 선수 매칭: KBO↔위키 {tot}명 중 MLB/MiLB ID 연결 {ok_mlb}명 ({ok_mlb / max(tot, 1):.1%}) — 타자 {b_ok}명, 투수 {p_ok}명")
    print(f"  위키(2015~2025) 미매칭: {len(unmatched_wiki)}명 (data/crosswalk_unmatched_wiki.csv)")
    no_mlb = cw[cw["match_status"] != "matched"]
    if len(no_mlb):
        print("  MLB/MiLB 미연결 샘플:", no_mlb[["name_en", "player_name_ko", "role", "first_kbo_season"]].head(12).to_dict("records"))


if __name__ == "__main__":
    main()
