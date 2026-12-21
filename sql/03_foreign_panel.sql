-- 03_foreign_panel.sql
-- (1) 외국인 선수 데뷔 시즌별 입단 직전 3년(t-3 ~ t-1) 가중 미국 성적 → KBO 데뷔 성적 패널 (누수 없음)
-- (2) 2026 시즌 KBO 영입 후보군(2025 AAA 활동 4A 경계선 선수) 동일 피처 스키마 뷰

DROP VIEW IF EXISTS v_panel_batters;
CREATE VIEW v_panel_batters AS
WITH debut AS (
    SELECT
        cw.kbo_player_id,
        cw.mlbam_id,
        cw.name_en,
        cw.player_name_ko,
        cw.ever_released,
        kb.season AS debut_season,
        kb.team_name AS kbo_team,
        kb.g AS kbo_g,
        kb.pa AS kbo_pa,
        kb.hr AS kbo_hr,
        kb.ops AS kbo_ops,
        kb.ops_plus AS kbo_ops_plus,
        kb.k_pct AS kbo_k_pct,
        kb.bb_pct AS kbo_bb_pct,
        kb.iso AS kbo_iso
    FROM foreign_crosswalk cw
    JOIN v_kbo_bat_norm kb
      ON cw.kbo_player_id = kb.kbo_player_id AND kb.kbo_yr_num = 1
    WHERE cw.role = 'B' AND cw.match_status = 'matched'
),
pre_us AS (
    SELECT
        d.kbo_player_id,
        d.debut_season,
        u.*,
        -- 최근 시즌 가중치: t-1 = 3, t-2 = 2, t-3 = 1
        (4 - (d.debut_season - u.season)) * u.pa AS w
    FROM debut d
    JOIN v_us_bat_norm u
      ON d.mlbam_id = u.mlbam_id
     AND u.season BETWEEN d.debut_season - 3 AND d.debut_season - 1
),
agg AS (
    SELECT
        kbo_player_id,
        SUM(pa) AS pre_tot_pa,
        SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) AS pre_mlb_pa,
        SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END) AS pre_aaa_pa,
        SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) AS pre_aa_pa,
        SUM(CASE WHEN league_group = 'PCL' THEN pa ELSE 0 END) AS pre_pcl_pa,
        MAX(age + (debut_season - season)) AS debut_age,
        ROUND(SUM(ops * w) / NULLIF(SUM(w), 0), 4) AS pre_ops_raw,
        ROUND(SUM(ops_plus * w) / NULLIF(SUM(w), 0), 1) AS pre_ops_plus,
        -- 레벨 보정 가중 OPS+ (MLB +18, AAA 0, AA -14 수준의 경험적 간격 비교용 피처는 별도 mlb_share/aa_share로 모델이 학습)
        ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
        ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
        ROUND(SUM(iso * w) / NULLIF(SUM(w), 0), 4) AS pre_iso,
        ROUND(SUM(k_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct_diff,
        ROUND(SUM(bb_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct_diff,
        ROUND(SUM(iso_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_iso_diff,
        ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
              NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
        -- 입단 직전 3년 내 MLB Statcast 가중 평균 (있는 선수만)
        ROUND(SUM(CASE WHEN sc_ev IS NOT NULL THEN sc_ev * pa ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_ev IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_ev,
        ROUND(SUM(CASE WHEN sc_barrel IS NOT NULL THEN sc_barrel * pa ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_barrel IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_barrel,
        ROUND(SUM(CASE WHEN sc_chase IS NOT NULL THEN sc_chase * pa ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_chase IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_chase,
        ROUND(SUM(CASE WHEN sc_whiff IS NOT NULL THEN sc_whiff * pa ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_whiff IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_whiff
    FROM pre_us
    GROUP BY kbo_player_id
)
SELECT
    d.*,
    a.pre_tot_pa,
    a.pre_mlb_pa,
    a.pre_aaa_pa,
    a.pre_aa_pa,
    ROUND(1.0 * a.pre_mlb_pa / NULLIF(a.pre_tot_pa, 0), 4) AS mlb_share,
    ROUND(1.0 * a.pre_aa_pa / NULLIF(a.pre_tot_pa, 0), 4) AS aa_share,
    ROUND(1.0 * a.pre_pcl_pa / NULLIF(a.pre_aaa_pa, 0), 4) AS pcl_share,
    a.debut_age,
    a.pre_ops_raw,
    a.pre_ops_plus,
    a.pre_k_pct,
    a.pre_bb_pct,
    a.pre_iso,
    a.pre_k_pct_diff,
    a.pre_bb_pct_diff,
    a.pre_iso_diff,
    a.pre_gb_rate,
    a.pre_sc_ev,
    a.pre_sc_barrel,
    a.pre_sc_chase,
    a.pre_sc_whiff,
    CASE WHEN d.kbo_pa < 250 THEN 1 ELSE 0 END AS low_volume_exit
FROM debut d
JOIN agg a ON d.kbo_player_id = a.kbo_player_id
WHERE a.pre_tot_pa >= 100;

DROP VIEW IF EXISTS v_panel_pitchers;
CREATE VIEW v_panel_pitchers AS
WITH debut AS (
    SELECT
        cw.kbo_player_id,
        cw.mlbam_id,
        cw.name_en,
        cw.player_name_ko,
        cw.ever_released,
        kp.season AS debut_season,
        kp.team_name AS kbo_team,
        kp.g AS kbo_g,
        kp.qs AS kbo_qs,
        kp.ip AS kbo_ip,
        kp.era AS kbo_era,
        kp.fip AS kbo_fip,
        kp.era_minus AS kbo_era_minus,
        kp.fip_minus AS kbo_fip_minus,
        kp.k_pct AS kbo_k_pct,
        kp.bb_pct AS kbo_bb_pct,
        kp.k_bb_pct AS kbo_k_bb_pct,
        kp.whip AS kbo_whip
    FROM foreign_crosswalk cw
    JOIN v_kbo_pit_norm kp
      ON cw.kbo_player_id = kp.kbo_player_id AND kp.kbo_yr_num = 1
    WHERE cw.role = 'P' AND cw.match_status = 'matched'
),
pre_us AS (
    SELECT
        d.kbo_player_id,
        d.debut_season,
        u.*,
        (4 - (d.debut_season - u.season)) * u.ip AS w
    FROM debut d
    JOIN v_us_pit_norm u
      ON d.mlbam_id = u.mlbam_id
     AND u.season BETWEEN d.debut_season - 3 AND d.debut_season - 1
),
agg AS (
    SELECT
        kbo_player_id,
        ROUND(SUM(ip), 1) AS pre_tot_ip,
        ROUND(SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END), 1) AS pre_mlb_ip,
        ROUND(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 1) AS pre_aaa_ip,
        ROUND(SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END), 1) AS pre_aa_ip,
        ROUND(SUM(CASE WHEN league_group = 'PCL' THEN ip ELSE 0 END), 1) AS pre_pcl_ip,
        MAX(age + (debut_season - season)) AS debut_age,
        ROUND(SUM(era * w) / NULLIF(SUM(w), 0), 3) AS pre_era_raw,
        ROUND(SUM(fip * w) / NULLIF(SUM(w), 0), 3) AS pre_fip_raw,
        ROUND(SUM(era_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_era_minus,
        ROUND(SUM(fip_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_fip_minus,
        ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
        ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
        ROUND(SUM(k_bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_pct,
        ROUND(SUM(k_bb_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_diff,
        ROUND(SUM(hr9 * w) / NULLIF(SUM(w), 0), 3) AS pre_hr9,
        ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
              NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
        ROUND(SUM(gs_share * w) / NULLIF(SUM(w), 0), 4) AS pre_gs_share,
        ROUND(SUM(CASE WHEN sc_velo IS NOT NULL THEN sc_velo * ip ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_velo IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_velo,
        ROUND(SUM(CASE WHEN sc_whiff IS NOT NULL THEN sc_whiff * ip ELSE 0 END) /
              NULLIF(SUM(CASE WHEN sc_whiff IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_whiff
    FROM pre_us
    GROUP BY kbo_player_id
)
SELECT
    d.*,
    a.pre_tot_ip,
    a.pre_mlb_ip,
    a.pre_aaa_ip,
    a.pre_aa_ip,
    ROUND(1.0 * a.pre_mlb_ip / NULLIF(a.pre_tot_ip, 0), 4) AS mlb_share,
    ROUND(1.0 * a.pre_aa_ip / NULLIF(a.pre_tot_ip, 0), 4) AS aa_share,
    ROUND(1.0 * a.pre_pcl_ip / NULLIF(a.pre_aaa_ip, 0), 4) AS pcl_share,
    a.debut_age,
    a.pre_era_raw,
    a.pre_fip_raw,
    a.pre_era_minus,
    a.pre_fip_minus,
    a.pre_k_pct,
    a.pre_bb_pct,
    a.pre_k_bb_pct,
    a.pre_k_bb_diff,
    a.pre_hr9,
    a.pre_gb_rate,
    a.pre_gs_share,
    a.pre_sc_velo,
    a.pre_sc_whiff,
    CASE WHEN d.kbo_ip < 80 THEN 1 ELSE 0 END AS low_volume_exit
FROM debut d
JOIN agg a ON d.kbo_player_id = a.kbo_player_id
WHERE a.pre_tot_ip >= 30;

-- 2026 KBO 영입 후보군: 2025 AAA·MLB 비주전(4A·단축시즌·부상복귀 포함) 타자 풀 확장
DROP VIEW IF EXISTS v_candidates_2026_bat;
CREATE VIEW v_candidates_2026_bat AS
WITH pool AS (
    SELECT
        mlbam_id,
        MAX(player_name) AS name_en,
        SUM(CASE WHEN season = 2025 AND level = 'AAA' THEN pa ELSE 0 END) AS aaa_pa_2025,
        SUM(CASE WHEN season = 2025 AND level = 'MLB' THEN pa ELSE 0 END) AS mlb_pa_2025
    FROM v_us_bat_norm
    WHERE season = 2025
    GROUP BY mlbam_id
    HAVING (aaa_pa_2025 + mlb_pa_2025) >= 100 AND mlb_pa_2025 < 300
),
pre_us AS (
    SELECT
        p.mlbam_id,
        p.name_en,
        u.*,
        (4 - (2026 - u.season)) * u.pa AS w
    FROM pool p
    JOIN v_us_bat_norm u
      ON p.mlbam_id = u.mlbam_id
     AND u.season BETWEEN 2023 AND 2025
)
SELECT
    mlbam_id,
    MAX(name_en) AS name_en,
    SUM(pa) AS pre_tot_pa,
    SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) AS pre_mlb_pa,
    SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END) AS pre_aaa_pa,
    SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) AS pre_aa_pa,
    ROUND(1.0 * SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) / NULLIF(SUM(pa), 0), 4) AS mlb_share,
    ROUND(1.0 * SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) / NULLIF(SUM(pa), 0), 4) AS aa_share,
    ROUND(1.0 * SUM(CASE WHEN league_group = 'PCL' THEN pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END), 0), 4) AS pcl_share,
    MAX(age + (2026 - season)) AS debut_age,
    ROUND(SUM(ops * w) / NULLIF(SUM(w), 0), 4) AS pre_ops_raw,
    ROUND(SUM(ops_plus * w) / NULLIF(SUM(w), 0), 1) AS pre_ops_plus,
    ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
    ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
    ROUND(SUM(iso * w) / NULLIF(SUM(w), 0), 4) AS pre_iso,
    ROUND(SUM(k_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct_diff,
    ROUND(SUM(bb_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct_diff,
    ROUND(SUM(iso_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_iso_diff,
    ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
          NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
    ROUND(SUM(CASE WHEN sc_ev IS NOT NULL THEN sc_ev * pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_ev IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_ev,
    ROUND(SUM(CASE WHEN sc_barrel IS NOT NULL THEN sc_barrel * pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_barrel IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_barrel
FROM pre_us
GROUP BY mlbam_id
HAVING debut_age BETWEEN 23 AND 37;

-- 2026 KBO 영입 후보군: 2025 AAA·MLB 비주전 선발·스윙맨·과거 선발 출신 불펜 전환 투수 포함
DROP VIEW IF EXISTS v_candidates_2026_pit;
CREATE VIEW v_candidates_2026_pit AS
WITH pool AS (
    SELECT
        mlbam_id,
        MAX(player_name) AS name_en,
        SUM(CASE WHEN season = 2025 AND level = 'AAA' THEN ip ELSE 0 END) AS aaa_ip_2025,
        SUM(CASE WHEN season = 2025 AND level = 'MLB' THEN ip ELSE 0 END) AS mlb_ip_2025,
        SUM(CASE WHEN season = 2025 AND level = 'AAA' THEN gs ELSE 0 END) AS aaa_gs_2025,
        SUM(CASE WHEN season BETWEEN 2023 AND 2025 THEN gs ELSE 0 END) AS gs_2325
    FROM v_us_pit_norm
    WHERE season BETWEEN 2023 AND 2025
    GROUP BY mlbam_id
    HAVING (aaa_ip_2025 + mlb_ip_2025) >= 40 AND mlb_ip_2025 < 100 AND gs_2325 >= 5
),
pre_us AS (
    SELECT
        p.mlbam_id,
        p.name_en,
        u.*,
        (4 - (2026 - u.season)) * u.ip AS w
    FROM pool p
    JOIN v_us_pit_norm u
      ON p.mlbam_id = u.mlbam_id
     AND u.season BETWEEN 2023 AND 2025
)
SELECT
    mlbam_id,
    MAX(name_en) AS name_en,
    ROUND(SUM(ip), 1) AS pre_tot_ip,
    ROUND(SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END), 1) AS pre_mlb_ip,
    ROUND(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 1) AS pre_aaa_ip,
    ROUND(SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END), 1) AS pre_aa_ip,
    ROUND(1.0 * SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END) / NULLIF(SUM(ip), 0), 4) AS mlb_share,
    ROUND(1.0 * SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END) / NULLIF(SUM(ip), 0), 4) AS aa_share,
    ROUND(1.0 * SUM(CASE WHEN league_group = 'PCL' THEN ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 0), 4) AS pcl_share,
    MAX(age + (2026 - season)) AS debut_age,
    ROUND(SUM(era * w) / NULLIF(SUM(w), 0), 3) AS pre_era_raw,
    ROUND(SUM(fip * w) / NULLIF(SUM(w), 0), 3) AS pre_fip_raw,
    ROUND(SUM(era_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_era_minus,
    ROUND(SUM(fip_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_fip_minus,
    ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
    ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
    ROUND(SUM(k_bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_pct,
    ROUND(SUM(k_bb_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_diff,
    ROUND(SUM(hr9 * w) / NULLIF(SUM(w), 0), 3) AS pre_hr9,
    ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
          NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
    ROUND(SUM(gs_share * w) / NULLIF(SUM(w), 0), 4) AS pre_gs_share,
    ROUND(SUM(CASE WHEN sc_velo IS NOT NULL THEN sc_velo * ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_velo IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_velo,
    ROUND(SUM(CASE WHEN sc_whiff IS NOT NULL THEN sc_whiff * ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_whiff IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_whiff
FROM pre_us
GROUP BY mlbam_id
HAVING debut_age BETWEEN 23 AND 39;

-- 2027 KBO 영입 후보군: 2026 AAA·MLB 비주전(4A·단축시즌·부상복귀 포함) 타자 풀 (2024~2026 3년 가중)
DROP VIEW IF EXISTS v_candidates_2027_bat;
CREATE VIEW v_candidates_2027_bat AS
WITH pool AS (
    SELECT
        mlbam_id,
        MAX(player_name) AS name_en,
        SUM(CASE WHEN season = 2026 AND level = 'AAA' THEN pa ELSE 0 END) AS aaa_pa_2026,
        SUM(CASE WHEN season = 2026 AND level = 'MLB' THEN pa ELSE 0 END) AS mlb_pa_2026
    FROM v_us_bat_norm
    WHERE season = 2026
    GROUP BY mlbam_id
    HAVING (aaa_pa_2026 + mlb_pa_2026) >= 100 AND mlb_pa_2026 < 300
),
pre_us AS (
    SELECT
        p.mlbam_id,
        p.name_en,
        u.*,
        (4 - (2027 - u.season)) * u.pa AS w
    FROM pool p
    JOIN v_us_bat_norm u
      ON p.mlbam_id = u.mlbam_id
     AND u.season BETWEEN 2024 AND 2026
)
SELECT
    mlbam_id,
    MAX(name_en) AS name_en,
    SUM(pa) AS pre_tot_pa,
    SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) AS pre_mlb_pa,
    SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END) AS pre_aaa_pa,
    SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) AS pre_aa_pa,
    ROUND(1.0 * SUM(CASE WHEN level = 'MLB' THEN pa ELSE 0 END) / NULLIF(SUM(pa), 0), 4) AS mlb_share,
    ROUND(1.0 * SUM(CASE WHEN level = 'AA' THEN pa ELSE 0 END) / NULLIF(SUM(pa), 0), 4) AS aa_share,
    ROUND(1.0 * SUM(CASE WHEN league_group = 'PCL' THEN pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN level = 'AAA' THEN pa ELSE 0 END), 0), 4) AS pcl_share,
    MAX(age + (2027 - season)) AS debut_age,
    ROUND(SUM(ops * w) / NULLIF(SUM(w), 0), 4) AS pre_ops_raw,
    ROUND(SUM(ops_plus * w) / NULLIF(SUM(w), 0), 1) AS pre_ops_plus,
    ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
    ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
    ROUND(SUM(iso * w) / NULLIF(SUM(w), 0), 4) AS pre_iso,
    ROUND(SUM(k_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct_diff,
    ROUND(SUM(bb_pct_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct_diff,
    ROUND(SUM(iso_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_iso_diff,
    ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
          NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
    ROUND(SUM(CASE WHEN sc_ev IS NOT NULL THEN sc_ev * pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_ev IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_ev,
    ROUND(SUM(CASE WHEN sc_barrel IS NOT NULL THEN sc_barrel * pa ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_barrel IS NOT NULL THEN pa ELSE 0 END), 0), 2) AS pre_sc_barrel
FROM pre_us
GROUP BY mlbam_id
HAVING debut_age BETWEEN 23 AND 37;

-- 2027 KBO 영입 후보군: 2026 AAA·MLB 비주전 선발·스윙맨·과거 선발 출신 불펜 전환 투수 포함 (2024~2026 3년 가중)
DROP VIEW IF EXISTS v_candidates_2027_pit;
CREATE VIEW v_candidates_2027_pit AS
WITH pool AS (
    SELECT
        mlbam_id,
        MAX(player_name) AS name_en,
        SUM(CASE WHEN season = 2026 AND level = 'AAA' THEN ip ELSE 0 END) AS aaa_ip_2026,
        SUM(CASE WHEN season = 2026 AND level = 'MLB' THEN ip ELSE 0 END) AS mlb_ip_2026,
        SUM(CASE WHEN season = 2026 AND level = 'AAA' THEN gs ELSE 0 END) AS aaa_gs_2026,
        SUM(CASE WHEN season BETWEEN 2024 AND 2026 THEN gs ELSE 0 END) AS gs_2426
    FROM v_us_pit_norm
    WHERE season BETWEEN 2024 AND 2026
    GROUP BY mlbam_id
    HAVING (aaa_ip_2026 + mlb_ip_2026) >= 40 AND mlb_ip_2026 < 100 AND gs_2426 >= 5
),
pre_us AS (
    SELECT
        p.mlbam_id,
        p.name_en,
        u.*,
        (4 - (2027 - u.season)) * u.ip AS w
    FROM pool p
    JOIN v_us_pit_norm u
      ON p.mlbam_id = u.mlbam_id
     AND u.season BETWEEN 2024 AND 2026
)
SELECT
    mlbam_id,
    MAX(name_en) AS name_en,
    ROUND(SUM(ip), 1) AS pre_tot_ip,
    ROUND(SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END), 1) AS pre_mlb_ip,
    ROUND(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 1) AS pre_aaa_ip,
    ROUND(SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END), 1) AS pre_aa_ip,
    ROUND(1.0 * SUM(CASE WHEN level = 'MLB' THEN ip ELSE 0 END) / NULLIF(SUM(ip), 0), 4) AS mlb_share,
    ROUND(1.0 * SUM(CASE WHEN level = 'AA' THEN ip ELSE 0 END) / NULLIF(SUM(ip), 0), 4) AS aa_share,
    ROUND(1.0 * SUM(CASE WHEN league_group = 'PCL' THEN ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN level = 'AAA' THEN ip ELSE 0 END), 0), 4) AS pcl_share,
    MAX(age + (2027 - season)) AS debut_age,
    ROUND(SUM(era * w) / NULLIF(SUM(w), 0), 3) AS pre_era_raw,
    ROUND(SUM(fip * w) / NULLIF(SUM(w), 0), 3) AS pre_fip_raw,
    ROUND(SUM(era_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_era_minus,
    ROUND(SUM(fip_minus * w) / NULLIF(SUM(w), 0), 1) AS pre_fip_minus,
    ROUND(SUM(k_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_pct,
    ROUND(SUM(bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_bb_pct,
    ROUND(SUM(k_bb_pct * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_pct,
    ROUND(SUM(k_bb_diff * w) / NULLIF(SUM(w), 0), 4) AS pre_k_bb_diff,
    ROUND(SUM(hr9 * w) / NULLIF(SUM(w), 0), 3) AS pre_hr9,
    ROUND(SUM(CASE WHEN gb_rate IS NOT NULL THEN gb_rate * w ELSE 0 END) /
          NULLIF(SUM(CASE WHEN gb_rate IS NOT NULL THEN w ELSE 0 END), 0), 4) AS pre_gb_rate,
    ROUND(SUM(gs_share * w) / NULLIF(SUM(w), 0), 4) AS pre_gs_share,
    ROUND(SUM(CASE WHEN sc_velo IS NOT NULL THEN sc_velo * ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_velo IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_velo,
    ROUND(SUM(CASE WHEN sc_whiff IS NOT NULL THEN sc_whiff * ip ELSE 0 END) /
          NULLIF(SUM(CASE WHEN sc_whiff IS NOT NULL THEN ip ELSE 0 END), 0), 2) AS pre_sc_whiff
FROM pre_us
GROUP BY mlbam_id
HAVING debut_age BETWEEN 23 AND 39;
