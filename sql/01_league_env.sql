-- 01_league_env.sql
-- KBO 및 MLB/AAA/AA 연도·리그별 득점·투구 환경 기준표
-- 특히 Triple-A의 극단적 타고투저 환경(PCL / 2021 AAA W)과 International League(INT / 2021 AAA E)를 분리 정규화한다.

CREATE INDEX IF NOT EXISTS idx_mb_ms ON mlb_milb_batting(mlbam_id, season);
CREATE INDEX IF NOT EXISTS idx_mp_ms ON mlb_milb_pitching(mlbam_id, season);
CREATE INDEX IF NOT EXISTS idx_kb_ps ON kbo_batting(kbo_player_id, season);
CREATE INDEX IF NOT EXISTS idx_kp_ps ON kbo_pitching(kbo_player_id, season);

DROP VIEW IF EXISTS v_kbo_bat_env;
DROP TABLE IF EXISTS v_kbo_bat_env;
CREATE TABLE v_kbo_bat_env AS
SELECT
    season,
    COUNT(*) AS n_players,
    SUM(pa) AS tot_pa,
    ROUND(1.0 * SUM(h + bb + hbp) / NULLIF(SUM(ab + bb + hbp + sf), 0), 4) AS lg_obp,
    ROUND(1.0 * SUM(tb) / NULLIF(SUM(ab), 0), 4) AS lg_slg,
    ROUND(
        1.0 * SUM(h + bb + hbp) / NULLIF(SUM(ab + bb + hbp + sf), 0)
        + 1.0 * SUM(tb) / NULLIF(SUM(ab), 0), 4
    ) AS lg_ops,
    ROUND(1.0 * SUM(tb - h) / NULLIF(SUM(ab), 0), 4) AS lg_iso,
    ROUND(1.0 * SUM(bb) / NULLIF(SUM(pa), 0), 4) AS lg_bb_pct,
    ROUND(1.0 * SUM(so) / NULLIF(SUM(pa), 0), 4) AS lg_k_pct
FROM kbo_batting
WHERE pa > 0
GROUP BY season;

DROP VIEW IF EXISTS v_kbo_pit_env;
DROP TABLE IF EXISTS v_kbo_pit_env;
CREATE TABLE v_kbo_pit_env AS
WITH agg AS (
    SELECT
        season,
        COUNT(*) AS n_players,
        SUM(ip) AS tot_ip,
        SUM(tbf) AS tot_tbf,
        9.0 * SUM(er) / NULLIF(SUM(ip), 0) AS lg_era,
        (13.0 * SUM(hr) + 3.0 * SUM(bb + COALESCE(hbp, 0)) - 2.0 * SUM(so)) / NULLIF(SUM(ip), 0) AS raw_fip,
        1.0 * SUM(so) / NULLIF(SUM(tbf), 0) AS lg_k_pct,
        1.0 * SUM(bb) / NULLIF(SUM(tbf), 0) AS lg_bb_pct,
        9.0 * SUM(hr) / NULLIF(SUM(ip), 0) AS lg_hr9
    FROM kbo_pitching
    WHERE ip > 0
    GROUP BY season
)
SELECT
    season,
    n_players,
    ROUND(tot_ip, 1) AS tot_ip,
    ROUND(lg_era, 3) AS lg_era,
    ROUND(lg_era - raw_fip, 3) AS lg_fip_const,
    ROUND(lg_era, 3) AS lg_fip,
    ROUND(lg_k_pct, 4) AS lg_k_pct,
    ROUND(lg_bb_pct, 4) AS lg_bb_pct,
    ROUND(lg_k_pct - lg_bb_pct, 4) AS lg_k_bb_pct,
    ROUND(lg_hr9, 3) AS lg_hr9
FROM agg;

DROP VIEW IF EXISTS v_us_bat_env;
DROP TABLE IF EXISTS v_us_bat_env;
CREATE TABLE v_us_bat_env AS
WITH tagged AS (
    SELECT
        season,
        level,
        CASE
            WHEN level = 'MLB' THEN 'MLB'
            WHEN league_name IN ('PCL', 'AAA W') THEN 'PCL'
            WHEN league_name IN ('INT', 'AAA E') THEN 'IL'
            WHEN league_name = 'MEX' THEN 'MEX'
            ELSE 'AA'
        END AS league_group,
        pa, ab, h, doubles, triples, hr, bb, hbp, sf, so
    FROM mlb_milb_batting
    WHERE pa > 0
)
SELECT
    season,
    level,
    league_group,
    COUNT(*) AS n_splits,
    SUM(pa) AS tot_pa,
    ROUND(1.0 * SUM(h + bb + COALESCE(hbp, 0)) / NULLIF(SUM(ab + bb + COALESCE(hbp, 0) + COALESCE(sf, 0)), 0), 4) AS lg_obp,
    ROUND(1.0 * SUM(h + doubles + 2 * triples + 3 * hr) / NULLIF(SUM(ab), 0), 4) AS lg_slg,
    ROUND(
        1.0 * SUM(h + bb + COALESCE(hbp, 0)) / NULLIF(SUM(ab + bb + COALESCE(hbp, 0) + COALESCE(sf, 0)), 0)
        + 1.0 * SUM(h + doubles + 2 * triples + 3 * hr) / NULLIF(SUM(ab), 0), 4
    ) AS lg_ops,
    ROUND(1.0 * SUM(doubles + 2 * triples + 3 * hr) / NULLIF(SUM(ab), 0), 4) AS lg_iso,
    ROUND(1.0 * SUM(bb) / NULLIF(SUM(pa), 0), 4) AS lg_bb_pct,
    ROUND(1.0 * SUM(so) / NULLIF(SUM(pa), 0), 4) AS lg_k_pct
FROM tagged
GROUP BY season, level, league_group;

DROP VIEW IF EXISTS v_us_pit_env;
DROP TABLE IF EXISTS v_us_pit_env;
CREATE TABLE v_us_pit_env AS
WITH tagged AS (
    SELECT
        season,
        level,
        CASE
            WHEN level = 'MLB' THEN 'MLB'
            WHEN league_name IN ('PCL', 'AAA W') THEN 'PCL'
            WHEN league_name IN ('INT', 'AAA E') THEN 'IL'
            WHEN league_name = 'MEX' THEN 'MEX'
            ELSE 'AA'
        END AS league_group,
        ip, tbf, er, hr, bb, hbp, so
    FROM mlb_milb_pitching
    WHERE ip > 0
),
agg AS (
    SELECT
        season,
        level,
        league_group,
        COUNT(*) AS n_splits,
        SUM(ip) AS tot_ip,
        9.0 * SUM(er) / NULLIF(SUM(ip), 0) AS lg_era,
        (13.0 * SUM(hr) + 3.0 * SUM(bb + COALESCE(hbp, 0)) - 2.0 * SUM(so)) / NULLIF(SUM(ip), 0) AS raw_fip,
        1.0 * SUM(so) / NULLIF(SUM(tbf), 0) AS lg_k_pct,
        1.0 * SUM(bb) / NULLIF(SUM(tbf), 0) AS lg_bb_pct,
        9.0 * SUM(hr) / NULLIF(SUM(ip), 0) AS lg_hr9
    FROM tagged
    GROUP BY season, level, league_group
)
SELECT
    season,
    level,
    league_group,
    n_splits,
    ROUND(tot_ip, 1) AS tot_ip,
    ROUND(lg_era, 3) AS lg_era,
    ROUND(lg_era - raw_fip, 3) AS lg_fip_const,
    ROUND(lg_era, 3) AS lg_fip,
    ROUND(lg_k_pct, 4) AS lg_k_pct,
    ROUND(lg_bb_pct, 4) AS lg_bb_pct,
    ROUND(lg_k_pct - lg_bb_pct, 4) AS lg_k_bb_pct,
    ROUND(lg_hr9, 3) AS lg_hr9
FROM agg;

CREATE INDEX idx_us_bat_env ON v_us_bat_env(season, level, league_group);
CREATE INDEX idx_us_pit_env ON v_us_pit_env(season, level, league_group);
