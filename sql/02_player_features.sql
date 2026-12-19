-- 02_player_features.sql
-- 선수-시즌별 리그 환경 보정 지표(KBO OPS+ / FIP- / K-BB%, 미국 PCL·IL 분리 보정 지표 + Statcast 결합)

DROP VIEW IF EXISTS v_kbo_bat_norm;
CREATE VIEW v_kbo_bat_norm AS
SELECT
    b.season,
    b.kbo_player_id,
    b.player_name_ko,
    b.team_name,
    b.g,
    b.pa,
    b.ab,
    b.hr,
    b.bb,
    b.so,
    b.avg,
    b.obp,
    b.slg,
    b.ops,
    ROUND(100.0 * (b.obp / NULLIF(e.lg_obp, 0) + b.slg / NULLIF(e.lg_slg, 0) - 1.0), 1) AS ops_plus,
    ROUND(b.slg - b.avg, 4) AS iso,
    ROUND(1.0 * b.bb / NULLIF(b.pa, 0), 4) AS bb_pct,
    ROUND(1.0 * b.so / NULLIF(b.pa, 0), 4) AS k_pct,
    ROUND(1.0 * b.bb / NULLIF(b.pa, 0) - e.lg_bb_pct, 4) AS bb_pct_diff,
    ROUND(1.0 * b.so / NULLIF(b.pa, 0) - e.lg_k_pct, 4) AS k_pct_diff,
    ROUND((b.slg - b.avg) - e.lg_iso, 4) AS iso_diff,
    ROW_NUMBER() OVER (PARTITION BY b.kbo_player_id ORDER BY b.season) AS kbo_yr_num
FROM kbo_batting b
JOIN v_kbo_bat_env e ON b.season = e.season
WHERE b.pa > 0;

DROP VIEW IF EXISTS v_kbo_pit_norm;
CREATE VIEW v_kbo_pit_norm AS
WITH base AS (
    SELECT
        p.*,
        e.lg_era,
        e.lg_fip_const,
        e.lg_k_pct,
        e.lg_bb_pct,
        e.lg_k_bb_pct,
        e.lg_hr9,
        (13.0 * p.hr + 3.0 * (p.bb + COALESCE(p.hbp, 0)) - 2.0 * p.so) / NULLIF(p.ip, 0) + e.lg_fip_const AS fip,
        1.0 * p.so / NULLIF(p.tbf, 0) AS k_pct,
        1.0 * p.bb / NULLIF(p.tbf, 0) AS bb_pct,
        9.0 * p.hr / NULLIF(p.ip, 0) AS hr9
    FROM kbo_pitching p
    JOIN v_kbo_pit_env e ON p.season = e.season
    WHERE p.ip > 0
)
SELECT
    season,
    kbo_player_id,
    player_name_ko,
    team_name,
    g,
    qs,
    ip,
    tbf,
    era,
    whip,
    ROUND(fip, 3) AS fip,
    ROUND(100.0 * era / NULLIF(lg_era, 0), 1) AS era_minus,
    ROUND(100.0 * fip / NULLIF(lg_era, 0), 1) AS fip_minus,
    ROUND(k_pct, 4) AS k_pct,
    ROUND(bb_pct, 4) AS bb_pct,
    ROUND(k_pct - bb_pct, 4) AS k_bb_pct,
    ROUND((k_pct - bb_pct) - lg_k_bb_pct, 4) AS k_bb_diff,
    ROUND(hr9, 3) AS hr9,
    ROW_NUMBER() OVER (PARTITION BY kbo_player_id ORDER BY season) AS kbo_yr_num
FROM base;

DROP VIEW IF EXISTS v_us_bat_norm;
CREATE VIEW v_us_bat_norm AS
WITH tagged AS (
    SELECT
        m.*,
        CASE
            WHEN m.level = 'MLB' THEN 'MLB'
            WHEN m.league_name IN ('PCL', 'AAA W') THEN 'PCL'
            WHEN m.league_name IN ('INT', 'AAA E') THEN 'IL'
            WHEN m.league_name = 'MEX' THEN 'MEX'
            ELSE 'AA'
        END AS league_group,
        1.0 * (m.h + m.bb + COALESCE(m.hbp, 0)) / NULLIF(m.ab + m.bb + COALESCE(m.hbp, 0) + COALESCE(m.sf, 0), 0) AS calc_obp,
        1.0 * (m.h + m.doubles + 2 * m.triples + 3 * m.hr) / NULLIF(m.ab, 0) AS calc_slg,
        1.0 * (m.doubles + 2 * m.triples + 3 * m.hr) / NULLIF(m.ab, 0) AS calc_iso
    FROM mlb_milb_batting m
    WHERE m.pa > 0
)
SELECT
    t.season,
    t.mlbam_id,
    t.player_name,
    t.age,
    t.level,
    t.league_group,
    t.pa,
    t.ab,
    t.hr,
    t.bb,
    t.so,
    ROUND(t.calc_obp, 4) AS obp,
    ROUND(t.calc_slg, 4) AS slg,
    ROUND(t.calc_obp + t.calc_slg, 4) AS ops,
    ROUND(100.0 * (t.calc_obp / NULLIF(e.lg_obp, 0) + t.calc_slg / NULLIF(e.lg_slg, 0) - 1.0), 1) AS ops_plus,
    ROUND(t.calc_iso, 4) AS iso,
    ROUND(t.calc_iso - e.lg_iso, 4) AS iso_diff,
    ROUND(1.0 * t.bb / NULLIF(t.pa, 0), 4) AS bb_pct,
    ROUND(1.0 * t.so / NULLIF(t.pa, 0), 4) AS k_pct,
    ROUND(1.0 * t.bb / NULLIF(t.pa, 0) - e.lg_bb_pct, 4) AS bb_pct_diff,
    ROUND(1.0 * t.so / NULLIF(t.pa, 0) - e.lg_k_pct, 4) AS k_pct_diff,
    ROUND(1.0 * t.go / NULLIF(t.go + t.ao, 0), 4) AS gb_rate,
    s.exit_velocity_avg AS sc_ev,
    s.barrel_batted_rate AS sc_barrel,
    s.hard_hit_percent AS sc_hard_hit,
    s.oz_swing_percent AS sc_chase,
    s.whiff_percent AS sc_whiff,
    s.xwoba AS sc_xwoba
FROM tagged t
JOIN v_us_bat_env e
  ON t.season = e.season AND t.level = e.level AND t.league_group = e.league_group
LEFT JOIN savant_batting s
  ON t.level = 'MLB' AND t.season = s.season AND t.mlbam_id = s.mlbam_id
WHERE t.league_group != 'MEX';

DROP VIEW IF EXISTS v_us_pit_norm;
CREATE VIEW v_us_pit_norm AS
WITH tagged AS (
    SELECT
        m.*,
        CASE
            WHEN m.level = 'MLB' THEN 'MLB'
            WHEN m.league_name IN ('PCL', 'AAA W') THEN 'PCL'
            WHEN m.league_name IN ('INT', 'AAA E') THEN 'IL'
            WHEN m.league_name = 'MEX' THEN 'MEX'
            ELSE 'AA'
        END AS league_group
    FROM mlb_milb_pitching m
    WHERE m.ip > 0
),
calc AS (
    SELECT
        t.*,
        e.lg_era,
        e.lg_fip_const,
        e.lg_k_bb_pct,
        e.lg_hr9,
        9.0 * t.er / NULLIF(t.ip, 0) AS calc_era,
        (13.0 * t.hr + 3.0 * (t.bb + COALESCE(t.hbp, 0)) - 2.0 * t.so) / NULLIF(t.ip, 0) + e.lg_fip_const AS calc_fip,
        1.0 * t.so / NULLIF(t.tbf, 0) AS k_pct,
        1.0 * t.bb / NULLIF(t.tbf, 0) AS bb_pct,
        9.0 * t.hr / NULLIF(t.ip, 0) AS hr9
    FROM tagged t
    JOIN v_us_pit_env e
      ON t.season = e.season AND t.level = e.level AND t.league_group = e.league_group
    WHERE t.league_group != 'MEX'
)
SELECT
    c.season,
    c.mlbam_id,
    c.player_name,
    c.age,
    c.level,
    c.league_group,
    c.g,
    c.gs,
    c.ip,
    c.tbf,
    ROUND(c.calc_era, 3) AS era,
    ROUND(c.calc_fip, 3) AS fip,
    ROUND(100.0 * c.calc_era / NULLIF(c.lg_era, 0), 1) AS era_minus,
    ROUND(100.0 * c.calc_fip / NULLIF(c.lg_era, 0), 1) AS fip_minus,
    ROUND(c.k_pct, 4) AS k_pct,
    ROUND(c.bb_pct, 4) AS bb_pct,
    ROUND(c.k_pct - c.bb_pct, 4) AS k_bb_pct,
    ROUND((c.k_pct - c.bb_pct) - c.lg_k_bb_pct, 4) AS k_bb_diff,
    ROUND(c.hr9, 3) AS hr9,
    ROUND(1.0 * c.go / NULLIF(c.go + c.ao, 0), 4) AS gb_rate,
    ROUND(1.0 * c.gs / NULLIF(c.g, 0), 4) AS gs_share,
    s.fastball_avg_speed AS sc_velo,
    s.whiff_percent AS sc_whiff,
    s.xwoba AS sc_xwoba,
    s.barrel_batted_rate AS sc_barrel
FROM calc c
LEFT JOIN savant_pitching s
  ON c.level = 'MLB' AND c.season = s.season AND c.mlbam_id = s.mlbam_id;
