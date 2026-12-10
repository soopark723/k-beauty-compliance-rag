-- Day 5: five questions to answer with SQL once the data is loaded.
-- Written to run on both PostgreSQL and SQLite. Run them, look at the output,
-- and paste one or two interesting results into your README.
--   psql:   docker compose exec postgres psql -U kbeauty -d compliance -f /dev/stdin < sql/queries.sql
--   sqlite: sqlite3 data/compliance.db < sql/queries.sql

-- 1. Coverage: how many active entries per country and status?
SELECT country, status, COUNT(*) AS entries, COUNT(DISTINCT ingredient_id) AS substances
FROM regulation_entries
WHERE is_active
GROUP BY country, status
ORDER BY country, status;

-- 2. Banned in the EU but only restricted (or not listed) in Korea
SELECT i.inci_name, i.cas_no, i.name_ko,
       kr.status AS kr_status, kr.max_conc_pct AS kr_max_pct, kr.source_ref AS kr_source
FROM ingredients i
JOIN regulation_entries eu
  ON eu.ingredient_id = i.ingredient_id AND eu.country = 'EU' AND eu.status = 'banned' AND eu.is_active
LEFT JOIN regulation_entries kr
  ON kr.ingredient_id = i.ingredient_id AND kr.country = 'KR' AND kr.is_active
WHERE kr.status IS NULL OR kr.status = 'restricted'
ORDER BY i.inci_name;

-- 3. Restricted in both: whose limit is stricter? (one row per KR/EU limit pair)
SELECT i.inci_name,
       kr.max_conc_pct AS kr_pct, kr.product_scope AS kr_scope,
       eu.max_conc_pct AS eu_pct, eu.product_scope AS eu_scope,
       CASE WHEN kr.max_conc_pct < eu.max_conc_pct THEN 'KR stricter'
            WHEN kr.max_conc_pct > eu.max_conc_pct THEN 'EU stricter'
            ELSE 'same' END AS comparison
FROM ingredients i
JOIN regulation_entries kr ON kr.ingredient_id = i.ingredient_id AND kr.country = 'KR'
     AND kr.status = 'restricted' AND kr.is_active AND kr.max_conc_pct IS NOT NULL
JOIN regulation_entries eu ON eu.ingredient_id = i.ingredient_id AND eu.country = 'EU'
     AND eu.status = 'restricted' AND eu.is_active AND eu.max_conc_pct IS NOT NULL
ORDER BY i.inci_name;

-- 4. Exporter check: can a product with these ingredients/concentrations go to the EU?
--    (edit the VALUES list. This is the query the agent's sql_lookup tool will generalize)
WITH formula(inci_name, pct) AS (
    -- sample names below. Swap in real INCI names once real data is loaded
    VALUES ('EXAMPLIUM ACID', 1.0), ('DEMONOL', 0.1), ('WATER', 70.0)
)
SELECT f.inci_name, f.pct AS formula_pct, e.status, e.max_conc_pct, e.product_scope, e.source_ref,
       CASE WHEN e.status = 'banned' THEN 'NOT ALLOWED'
            WHEN e.max_conc_pct IS NOT NULL AND f.pct > e.max_conc_pct THEN 'OVER LIMIT'
            WHEN e.entry_id IS NULL THEN 'not listed (check other annexes)'
            ELSE 'ok' END AS verdict
FROM formula f
LEFT JOIN regulation_entries e
  ON e.inci_name = f.inci_name AND e.country = 'EU' AND e.is_active;

-- 5. Data quality: rows the parser couldn't fully structure
SELECT country, annex,
       SUM(CASE WHEN match_method = 'unidentified' THEN 1 ELSE 0 END) AS no_identifier,
       SUM(CASE WHEN status = 'restricted' AND max_conc_pct IS NULL THEN 1 ELSE 0 END) AS restricted_without_number,
       SUM(CASE WHEN match_method = 'fuzzy' THEN 1 ELSE 0 END) AS fuzzy_matches,
       COUNT(*) AS total
FROM regulation_entries
GROUP BY country, annex
ORDER BY country, annex;
