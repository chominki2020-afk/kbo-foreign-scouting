"""
KBO 공식 기록실(koreabaseball.com) 2015~2025 정규시즌 타자·투수 기록(Basic1+Basic2)
및 위키백과 KBO 외국인 선수 한·영 매칭 명단(CC BY-SA) 수집기.

실행:
  python fetch_kbo.py                  # 2015~2025 전체 수집 (기존 파일 있으면 건너뜀)
  python fetch_kbo.py --force          # 덮어쓰기 재수집
  python fetch_kbo.py --start 2024 --end 2025
"""
import argparse
import os
import re
import time

import pandas as pd
import requests
from bs4 import BeautifulSoup

DATA_DIR = "data"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
WIKI_HEADERS = {"User-Agent": "KboForeignScoutingResearch/1.0 (educational portfolio project)"}

KBO_URLS = {
    "hit1": "https://www.koreabaseball.com/Record/Player/HitterBasic/Basic1.aspx",
    "hit2": "https://www.koreabaseball.com/Record/Player/HitterBasic/Basic2.aspx",
    "pit1": "https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic1.aspx",
    "pit2": "https://www.koreabaseball.com/Record/Player/PitcherBasic/Basic2.aspx",
}

PFX = "ctl00$ctl00$ctl00$cphContents$cphContents$cphContents$"


def _hidden_and_selects(html_txt):
    data = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', html_txt, re.I):
        tag = m.group(0)
        nm = re.search(r'name="([^"]+)"', tag)
        vl = re.search(r'value="([^"]*)"', tag)
        if nm:
            data[nm.group(1)] = vl.group(1) if vl else ""
    soup = BeautifulSoup(html_txt, "html.parser")
    for sel in soup.find_all("select"):
        n = sel.get("name")
        if n:
            opt = sel.find("option", selected=True) or sel.find("option")
            data[n] = opt.get("value", "") if opt else ""
    return data, soup


def _post(sess, url, html_txt, overrides, retries=3):
    data, _ = _hidden_and_selects(html_txt)
    data.update(overrides)
    for attempt in range(retries):
        try:
            r = sess.post(url, data=data, timeout=20)
            r.raise_for_status()
            if "에러 | KBO홈페이지" not in r.text:
                return r.text
        except Exception:
            if attempt == retries - 1:
                raise
        time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"KBO postback error on {url}")


def _parse_table(html_txt, season, team_code):
    soup = BeautifulSoup(html_txt, "html.parser")
    tbl = soup.find("table", class_="tData01")
    if not tbl:
        return [], []
    headers = [th.get_text(strip=True) for th in tbl.select("thead th")]
    rows = []
    for tr in tbl.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue
        link = tr.find("a", href=re.compile(r"playerId=(\d+)"))
        if not link:
            continue
        pid = int(re.search(r"playerId=(\d+)", link["href"]).group(1))
        rec = {"season": season, "team_code": team_code, "kbo_player_id": pid}
        for col, td in zip(headers, tds):
            rec[col] = td.get_text(strip=True)
        rows.append(rec)
    # 페이지 번호 링크(btnNo2, btnNo3 ...) 추출
    pages = []
    for a in soup.select("div.paging a"):
        href = a.get("href", "")
        m = re.search(r"__doPostBack\('([^']*btnNo(\d+))'", href)
        if m and int(m.group(2)) > 1:
            pages.append((int(m.group(2)), m.group(1)))
    pages.sort()
    return rows, pages


def _parse_ip(val):
    """KBO 이닝 문자열('145 1/3', '6 2/3', '120')을 실수 이닝으로 변환"""
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s == "-":
        return None
    parts = s.split()
    try:
        base = float(parts[0])
        if len(parts) == 2 and "/" in parts[1]:
            num, den = parts[1].split("/")
            return base + float(num) / float(den)
        return base
    except Exception:
        return None


def _to_num(series):
    return pd.to_numeric(series.replace({"-": None, "": None}), errors="coerce")


def fetch_kbo_page_series(url, start_year, end_year, label):
    sess = requests.Session()
    sess.headers.update(HEADERS)
    r0 = sess.get(url, timeout=20)
    r0.raise_for_status()
    base_html = r0.text
    all_rows = []
    for yr in range(start_year, end_year + 1):
        # 1) 시즌 선택 + 정규시즌(0)
        h_yr = _post(sess, url, base_html, {
            "__EVENTTARGET": f"{PFX}ddlSeason$ddlSeason",
            f"{PFX}ddlSeason$ddlSeason": str(yr),
            f"{PFX}ddlSeries$ddlSeries": "0",
            f"{PFX}ddlTeam$ddlTeam": "",
        })
        _, soup_yr = _hidden_and_selects(h_yr)
        team_sel = soup_yr.find("select", attrs={"name": f"{PFX}ddlTeam$ddlTeam"})
        teams = [(o["value"], o.get_text(strip=True)) for o in team_sel.find_all("option") if o.get("value")]
        yr_count = 0
        for tcode, _ in teams:
            h_tm = _post(sess, url, h_yr, {
                "__EVENTTARGET": f"{PFX}ddlTeam$ddlTeam",
                f"{PFX}ddlTeam$ddlTeam": tcode,
            })
            rows, extra_pages = _parse_table(h_tm, yr, tcode)
            all_rows.extend(rows)
            yr_count += len(rows)
            h_cur = h_tm
            for _, target in extra_pages:
                h_cur = _post(sess, url, h_cur, {"__EVENTTARGET": target})
                p_rows, _ = _parse_table(h_cur, yr, tcode)
                all_rows.extend(p_rows)
                yr_count += len(p_rows)
            time.sleep(0.12)
        print(f"  [{label}] {yr}: {yr_count}행 ({len(teams)}팀)")
        base_html = h_yr
    return pd.DataFrame(all_rows)


def fetch_kbo_batting(start_year, end_year):
    b1 = fetch_kbo_page_series(KBO_URLS["hit1"], start_year, end_year, "KBO 타자 Basic1")
    b2 = fetch_kbo_page_series(KBO_URLS["hit2"], start_year, end_year, "KBO 타자 Basic2")
    b1 = b1.drop_duplicates(subset=["season", "kbo_player_id"])
    b2 = b2.drop_duplicates(subset=["season", "kbo_player_id"])
    keep2 = ["season", "kbo_player_id", "BB", "IBB", "HBP", "SO", "GDP", "SLG", "OBP", "OPS"]
    m = b1.merge(b2[[c for c in keep2 if c in b2.columns]], on=["season", "kbo_player_id"], how="left")
    m = m.rename(columns={
        "선수명": "player_name_ko", "팀명": "team_name",
        "AVG": "avg", "G": "g", "PA": "pa", "AB": "ab", "R": "r", "H": "h",
        "2B": "doubles", "3B": "triples", "HR": "hr", "TB": "tb", "RBI": "rbi",
        "SAC": "sac", "SF": "sf", "BB": "bb", "IBB": "ibb", "HBP": "hbp",
        "SO": "so", "GDP": "gdp", "SLG": "slg", "OBP": "obp", "OPS": "ops",
    })
    num_cols = ["g", "pa", "ab", "r", "h", "doubles", "triples", "hr", "tb", "rbi",
                "sac", "sf", "bb", "ibb", "hbp", "so", "gdp", "avg", "obp", "slg", "ops"]
    for c in num_cols:
        if c in m.columns:
            m[c] = _to_num(m[c])
    cols = ["season", "kbo_player_id", "player_name_ko", "team_code", "team_name"] + [c for c in num_cols if c in m.columns]
    return m[cols].sort_values(["season", "pa"], ascending=[True, False]).reset_index(drop=True)


def fetch_kbo_pitching(start_year, end_year):
    p1 = fetch_kbo_page_series(KBO_URLS["pit1"], start_year, end_year, "KBO 투수 Basic1")
    p2 = fetch_kbo_page_series(KBO_URLS["pit2"], start_year, end_year, "KBO 투수 Basic2")
    p1 = p1.drop_duplicates(subset=["season", "kbo_player_id"])
    p2 = p2.drop_duplicates(subset=["season", "kbo_player_id"])
    keep2 = ["season", "kbo_player_id", "CG", "SHO", "QS", "BSV", "TBF", "NP", "AVG", "2B", "3B", "SAC", "SF", "IBB", "WP", "BK"]
    m = p1.merge(p2[[c for c in keep2 if c in p2.columns]], on=["season", "kbo_player_id"], how="left")
    m["ip"] = m["IP"].map(_parse_ip)
    m = m.rename(columns={
        "선수명": "player_name_ko", "팀명": "team_name",
        "ERA": "era", "G": "g", "W": "w", "L": "l", "SV": "sv", "HLD": "hld",
        "WPCT": "wpct", "H": "h", "HR": "hr", "BB": "bb", "HBP": "hbp", "SO": "so",
        "R": "r", "ER": "er", "WHIP": "whip", "QS": "qs", "TBF": "tbf", "NP": "np",
        "AVG": "baa", "IBB": "ibb", "WP": "wp",
    })
    num_cols = ["g", "w", "l", "sv", "hld", "qs", "ip", "tbf", "np", "h", "hr",
                "bb", "ibb", "hbp", "so", "r", "er", "wp", "era", "whip", "baa"]
    for c in num_cols:
        if c in m.columns and c != "ip":
            m[c] = _to_num(m[c])
    cols = ["season", "kbo_player_id", "player_name_ko", "team_code", "team_name"] + [c for c in num_cols if c in m.columns]
    return m[cols].sort_values(["season", "ip"], ascending=[True, False]).reset_index(drop=True)


def _clean_wiki_cell(txt):
    txt = re.sub(r"<ref[^>]*>.*?</ref>", "", txt, flags=re.S)
    txt = re.sub(r"<ref[^>]*/>", "", txt)
    txt = re.sub(r"<!--.*?-->", "", txt, flags=re.S)
    txt = re.sub(r"\{\{[^{}]*\}\}", "", txt)
    txt = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", txt)
    txt = re.sub(r"\[\[([^\]]+)\]\]", r"\1", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = txt.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", txt).strip()


KO_TEAM_PAGES = [
    ("KIA", "KIA 타이거즈의 외국인 선수 목록"),
    ("KT", "KT 위즈의 외국인 선수 목록"),
    ("LG", "LG 트윈스의 외국인 선수 목록"),
    ("NC", "NC 다이노스의 외국인 선수 목록"),
    ("SSG", "SSG 랜더스의 외국인 선수 목록"),
    ("두산", "두산 베어스의 외국인 선수 목록"),
    ("롯데", "롯데 자이언츠의 외국인 선수 목록"),
    ("삼성", "삼성 라이온즈의 외국인 선수 목록"),
    ("키움", "키움 히어로즈의 외국인 선수 목록"),
    ("한화", "한화 이글스의 외국인 선수 목록"),
]


def _wiki_get(url, params, retries=5):
    for attempt in range(retries):
        r = requests.get(url, params=params, headers=WIKI_HEADERS, timeout=25)
        if r.status_code == 429:
            wait = float(r.headers.get("Retry-After", 3.0 * (attempt + 1)))
            time.sleep(min(wait, 15.0))
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def _ko_to_en_titles(ko_titles):
    """한국어 위키백과 문서 제목 목록 → 영어 위키백과 제목(langlinks) 일괄 조회"""
    titles = sorted(set(t for t in ko_titles if t))
    mapping = {}
    for i in range(0, len(titles), 45):
        batch = titles[i:i + 45]
        data = _wiki_get("https://ko.wikipedia.org/w/api.php", {
            "action": "query", "titles": "|".join(batch),
            "prop": "langlinks", "lllang": "en", "lllimit": "max",
            "redirects": 1, "format": "json",
        })
        q = data.get("query") or {}
        norm_map = {x["from"]: x["to"] for x in q.get("normalized") or []}
        redir_map = {x["from"]: x["to"] for x in q.get("redirects") or []}
        pages = q.get("pages") or {}
        by_title = {}
        for p in pages.values():
            lls = p.get("langlinks") or []
            if lls:
                en_t = re.sub(r"\s*\([^)]*\)$", "", lls[0]["*"]).strip()
                by_title[p["title"]] = en_t
        for orig in batch:
            cur = norm_map.get(orig, orig)
            cur = redir_map.get(cur, cur)
            if cur in by_title:
                mapping[orig] = by_title[cur]
        time.sleep(0.6)
    return mapping


def _fetch_ko_wiki_teams():
    """10개 구단 한국어 위키백과 외국인 선수 목록을 단 1회 배치 요청으로 파싱 + 영어 위키백과 제목 연결"""
    title_to_team = {page: team for team, page in KO_TEAM_PAGES}
    data = _wiki_get("https://ko.wikipedia.org/w/api.php", {
        "action": "query",
        "titles": "|".join(page for _, page in KO_TEAM_PAGES),
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "format": "json",
        "formatversion": "2",
    })
    raw = []
    for pg in (data.get("query") or {}).get("pages") or []:
        team = title_to_team.get(pg.get("title", ""), "")
        revs = pg.get("revisions") or []
        if not team or not revs:
            continue
        wt = (revs[0].get("slots") or {}).get("main", {}).get("content", "")
        # 연도별 표 블록 파싱 (일반적으로 투수(국기+링크, 성적, 비고) | 타자(국기+링크, 포지션, 성적, 비고))
        cur_yr = None
        for block in wt.split("\n|-"):
            ym = re.search(r"(199\d|20[0-2]\d)년", block)
            if ym:
                cur_yr = int(ym.group(1))
            if cur_yr is None or cur_yr < 2013:
                continue
            # 블록 내 셀 분리 (줄 시작 | 또는 ||)
            cells = []
            for ln in block.splitlines():
                s = ln.strip()
                if not s.startswith("|") or s.startswith(("|}", "|+")):
                    continue
                body = s[1:]
                for part in body.split("||"):
                    if "|" in part and not re.match(r"^\s*(\[\[|\{\{)", part):
                        lhs, rhs = part.split("|", 1)
                        if any(k in lhs for k in ("rowspan", "colspan", "style", "align")):
                            part = rhs
                    cells.append(part.strip())
            # 국기 템플릿({{국기그림|...}})이 있는 셀마다 선수 추출; 위치/뒤 셀의 포지션 키워드로 투수/타자 판별
            for ci, cell in enumerate(cells):
                if "국기그림" not in cell and "flagicon" not in cell.lower():
                    continue
                links = re.findall(r"\[\[([^|\]]+)(?:\|([^\]]+))?\]\]", cell)
                if not links:
                    continue
                ko_title, disp = links[-1][0].strip(), (links[-1][1] or links[-1][0]).strip()
                ko_disp = re.sub(r"\s*\([^)]*\)$", "", disp).strip()
                if not re.search(r"[가-힣A-Za-z]", ko_disp):
                    continue
                # 뒤 셀에 포지션(내야수/외야수/1루수/2루수/3루수/유격수/포수/지명타자/좌익수/우익수/중견수)이 있으면 타자, 아니면 투수
                next_cell = cells[ci + 1] if ci + 1 < len(cells) else ""
                is_bat = bool(re.search(r"(루수|유격수|외야수|내야수|좌익수|우익수|중견수|포수|지명타자|타자)", next_cell))
                is_pit = bool(re.search(r"(평균자책|승\s*\d+패|홀드|세이브|투수)", next_cell))
                role = "B" if (is_bat and not is_pit) else ("P" if is_pit else ("B" if ci >= 3 else "P"))
                # 비고(퇴출 여부) 확인
                note_cells = " ".join(cells[ci + 1:ci + 4])
                released = int(bool(re.search(r"퇴출|웨이버|방출|부상\s*교체", note_cells)))
                raw.append({
                    "ko_wiki_title": ko_title,
                    "name_ko": ko_disp,
                    "role": role,
                    "season": cur_yr,
                    "team": team,
                    "released_flag": released,
                })
        time.sleep(0.1)
    df = pd.DataFrame(raw)
    if df.empty:
        return df
    en_map = _ko_to_en_titles(df["ko_wiki_title"].tolist())
    df["name_en"] = df["ko_wiki_title"].map(en_map).fillna("")
    # 선수별 첫 등장 연도(데뷔연도)와 팀·퇴출 요약
    agg = df.groupby(["ko_wiki_title", "role"]).agg(
        name_ko=("name_ko", "first"),
        name_en=("name_en", "first"),
        debut_year=("season", "min"),
        last_wiki_year=("season", "max"),
        teams=("team", lambda s: ",".join(sorted(set(s)))),
        ever_released=("released_flag", "max"),
    ).reset_index()
    print(f"  [ko.wiki 10구단] 외국인 선수 {len(agg)}명 (영문명 자동 연결 {(agg['name_en'] != '').sum()}명)")
    return agg


def fetch_wiki_foreign_kbo():
    """영어 위키백과 + 한국어 위키백과 10개 구단 외국인 선수 명단 통합 (kbo_player_id 포함)"""
    en_rows = []
    en_data = _wiki_get("https://en.wikipedia.org/w/api.php", {
        "action": "query", "titles": "List_of_foreign_KBO_League_players",
        "prop": "revisions", "rvprop": "content", "rvslots": "main",
        "format": "json", "formatversion": "2",
    })
    en_wt = (((en_data.get("query") or {}).get("pages") or [{}])[0].get("revisions") or [{}])[0].get("slots", {}).get("main", {}).get("content", "")
    sec_parts = re.split(r"==\s*(Current Players|Former Players)\s*==", en_wt)
    sections = []
    for idx in range(1, len(sec_parts) - 1, 2):
        sections.append(("current" if "Current" in sec_parts[idx] else "former", sec_parts[idx + 1]))
    for status, wt in sections:
        cur_year = None
        for block in wt.split("\n|-"):
            yr_m = re.search(r"(\d{4})\s+KBO League season", block)
            if yr_m:
                cur_year = int(yr_m.group(1))
                continue
            pid_m = re.search(r"playerId=(\d+)", block)
            kbo_pid = int(pid_m.group(1)) if pid_m else None
            lines = [ln.strip() for ln in block.splitlines() if ln.strip().startswith(("!", "|"))]
            cells = []
            for ln in lines:
                if ln.startswith(("|}", "{|", "|+")):
                    continue
                body = ln[1:].strip()
                for part in re.split(r"\|\||!!", body):
                    if "|" in part and not re.match(r"^\s*\[\[", part):
                        lhs, rhs = part.split("|", 1)
                        if any(k in lhs for k in ("scope=", "style=", "align=", "colspan=", "rowspan=")):
                            part = rhs
                    cells.append(_clean_wiki_cell(part))
            if len(cells) < 5 or cells[0].lower() in ("player", "name"):
                continue
            en_name = re.sub(r"\s*\([^)]*\)$", "", cells[0]).strip()
            ko_name = cells[1].strip()
            if not en_name or not re.search(r"[가-힣]", ko_name):
                continue
            debut_yr = cur_year
            for c in cells[3:7]:
                m_yr = re.search(r"(19\d{2}|20\d{2})", c)
                if m_yr:
                    debut_yr = int(m_yr.group(1))
                    break
            pos = cells[3] if len(cells) > 3 else ""
            if status == "current" and len(cells) >= 6:
                if not re.search(r"(Pitcher|Infield|Outfield|Catcher|P|IF|OF|C|1B|2B|3B|SS|DH)", pos, re.I) and len(cells) > 4:
                    pos = cells[4]
            role = "P" if re.search(r"pitcher|\b[LRS]?P\b|투수", str(pos), re.I) else "B"
            en_rows.append({
                "name_en": en_name,
                "name_ko": ko_name,
                "role": role,
                "debut_year": debut_yr,
                "kbo_player_id_wiki": kbo_pid,
                "ever_released": 0,
                "source": "en_wiki",
            })
    df_en = pd.DataFrame(en_rows)
    df_ko = _fetch_ko_wiki_teams()
    if not df_ko.empty:
        df_ko = df_ko[df_ko["name_en"] != ""].assign(kbo_player_id_wiki=None, source="ko_wiki")[
            ["name_en", "name_ko", "role", "debut_year", "kbo_player_id_wiki", "ever_released", "source"]
        ]
    both = pd.concat([df_en, df_ko], ignore_index=True)
    both["en_key"] = both["name_en"].str.lower().str.replace(r"[^a-z]", "", regex=True)
    # en_wiki의 kbo_player_id_wiki와 ko_wiki의 ever_released·더 이른 debut_year를 통합
    merged = both.groupby(["en_key", "role"]).agg(
        name_en=("name_en", "first"),
        name_ko=("name_ko", "first"),
        debut_year=("debut_year", "min"),
        kbo_player_id_wiki=("kbo_player_id_wiki", "first"),
        ever_released=("ever_released", "max"),
        source=("source", lambda s: "+".join(sorted(set(s)))),
    ).reset_index().drop(columns=["en_key"])
    print(f"  [Wikipedia 통합] 외국인 선수 {len(merged)}명 (2015~2025 데뷔: {merged['debut_year'].between(2015, 2025).sum()}명)")
    return merged


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=2015)
    ap.add_argument("--end", type=int, default=2025)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only-wiki", action="store_true")
    a = ap.parse_args()
    os.makedirs(DATA_DIR, exist_ok=True)

    f_wiki = os.path.join(DATA_DIR, "wiki_foreign_kbo.csv")
    if a.force or a.only_wiki or not os.path.exists(f_wiki):
        fetch_wiki_foreign_kbo().to_csv(f_wiki, index=False, encoding="utf-8-sig")
        print(f"저장: {f_wiki}")
    if a.only_wiki:
        raise SystemExit(0)

    f_hit = os.path.join(DATA_DIR, "kbo_batting.csv")
    if a.force or not os.path.exists(f_hit):
        fetch_kbo_batting(a.start, a.end).to_csv(f_hit, index=False, encoding="utf-8-sig")
        print(f"저장: {f_hit}")

    f_pit = os.path.join(DATA_DIR, "kbo_pitching.csv")
    if a.force or not os.path.exists(f_pit):
        fetch_kbo_pitching(a.start, a.end).to_csv(f_pit, index=False, encoding="utf-8-sig")
        print(f"저장: {f_pit}")
