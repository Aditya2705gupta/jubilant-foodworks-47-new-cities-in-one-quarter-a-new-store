-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- Live public data: dominos_india_kpis, qsr_store_counts (scraped), reported_kpis (Q2 FY27, typed in).
-- Synthetic: stores, store_months, store_segments. "Ramped" = ADS at 80% or more of the tier benchmark.

-- name: network_by_quarter
-- Domino's India per quarter from public decks and letters. Net adds come from the store count (LAG); where a
-- quarter's count is missing, from "stores added", else from the openings rebuilt in stores.
WITH kpis AS (
  SELECT quarter, quarter_end, metric, value FROM dominos_india_kpis
  UNION ALL
  SELECT r.quarter, r.quarter_end, r.metric, r.value FROM reported_kpis r
  WHERE NOT EXISTS (SELECT 1 FROM dominos_india_kpis d WHERE d.quarter = r.quarter AND d.metric = r.metric)
), wide AS (
  SELECT quarter, quarter_end,
         MAX(value) FILTER (WHERE metric = 'stores') AS stores,
         MAX(value) FILTER (WHERE metric = 'stores_added') AS stores_added,
         MAX(value) FILTER (WHERE metric = 'cities') AS cities,
         MAX(value) FILTER (WHERE metric = 'new_cities') AS new_cities,
         MAX(value) FILTER (WHERE metric = 'lfl_pct') AS lfl_pct,
         MAX(value) FILTER (WHERE metric = 'order_growth_pct') AS order_growth_pct,
         MAX(value) FILTER (WHERE metric = 'delivery_mix_pct') AS delivery_mix_pct,
         MAX(value) FILTER (WHERE metric = 'mature_ads_rs') AS mature_ads_rs
  FROM kpis
  GROUP BY quarter, quarter_end
), opened AS (
  SELECT open_quarter AS quarter, COUNT(*) AS opened FROM stores GROUP BY open_quarter
)
SELECT w.quarter, w.quarter_end, w.stores,
       COALESCE(w.stores - LAG(w.stores) OVER q, w.stores_added, o.opened) AS net_adds,
       w.cities, COALESCE(w.new_cities, w.cities - LAG(w.cities) OVER q) AS new_cities,
       w.lfl_pct, w.order_growth_pct, w.delivery_mix_pct, w.mature_ads_rs
FROM wide w
LEFT JOIN opened o USING (quarter)
WINDOW q AS (ORDER BY w.quarter_end)
ORDER BY w.quarter_end;

-- name: openings_by_cohort
-- Stores opened per quarter, the new-city split and the running total since Q2 FY25.
SELECT open_quarter,
       COUNT(*) AS stores,
       SUM(new_city) AS new_city_stores,
       COUNT(*) - SUM(new_city) AS existing_city_stores,
       ROUND(100.0 * SUM(new_city) / COUNT(*), 1) AS new_city_share_pct,
       SUM(COUNT(*)) OVER (ORDER BY MIN(open_month)) AS running_total
FROM stores
GROUP BY open_quarter
ORDER BY MIN(open_month);

-- name: ramp_curve_by_tier
-- Sales as a share of the tier benchmark, by month since opening (first 18 months).
SELECT s.city_tier, m.month_since_open,
       COUNT(*) AS stores,
       ROUND(AVG(m.ratio_to_benchmark)::numeric, 3) AS avg_ratio,
       ROUND(percentile_cont(0.5) WITHIN GROUP (ORDER BY m.ratio_to_benchmark)::numeric, 3) AS median_ratio
FROM store_months m
JOIN stores s USING (store_id)
WHERE m.month_since_open <= 18
GROUP BY s.city_tier, m.month_since_open
ORDER BY s.city_tier, m.month_since_open;

-- name: months_to_ramp
-- By opening quarter and city tier: share of stores (open 6+ months) ramped by month 6, median months to ramp.
WITH ramp AS (
  SELECT store_id, MIN(month_since_open) FILTER (WHERE ratio_to_benchmark >= 0.8) AS month_ramped
  FROM store_months
  GROUP BY store_id
)
SELECT s.open_quarter, s.city_tier,
       COUNT(*) AS stores,
       COUNT(*) FILTER (WHERE s.months_open >= 6) AS stores_open_6m,
       COUNT(*) FILTER (WHERE s.months_open >= 6 AND r.month_ramped <= 6) AS ramped_by_m6,
       ROUND(100.0 * COUNT(*) FILTER (WHERE s.months_open >= 6 AND r.month_ramped <= 6)
             / NULLIF(COUNT(*) FILTER (WHERE s.months_open >= 6), 0), 1) AS pct_ramped_by_m6,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY r.month_ramped) AS median_months_to_ramp
FROM stores s
JOIN ramp r USING (store_id)
GROUP BY s.open_quarter, s.city_tier
ORDER BY MIN(s.open_month), s.city_tier;

-- name: ramp_by_city_type
-- The headline: new-city against existing-city stores, open 6+ months.
WITH ramp AS (
  SELECT store_id, MIN(month_since_open) FILTER (WHERE ratio_to_benchmark >= 0.8) AS month_ramped
  FROM store_months
  GROUP BY store_id
)
SELECT CASE WHEN s.new_city = 1 THEN 'New city' ELSE 'Existing city' END AS city_type,
       COUNT(*) AS stores_open_6m,
       COUNT(*) FILTER (WHERE r.month_ramped <= 6) AS ramped_by_m6,
       ROUND(100.0 * COUNT(*) FILTER (WHERE r.month_ramped <= 6) / COUNT(*), 1) AS pct_ramped_by_m6,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY r.month_ramped) AS median_months_to_ramp,
       COUNT(*) FILTER (WHERE r.month_ramped IS NULL) AS not_ramped_yet
FROM stores s
JOIN ramp r USING (store_id)
WHERE s.months_open >= 6
GROUP BY s.new_city
ORDER BY s.new_city DESC;

-- name: delivery_mix_vs_network
-- New stores' delivery share against the latest public network delivery mix.
WITH network AS (
  SELECT value FROM (
    SELECT quarter_end, value FROM dominos_india_kpis WHERE metric = 'delivery_mix_pct'
    UNION ALL
    SELECT quarter_end, value FROM reported_kpis WHERE metric = 'delivery_mix_pct'
  ) d
  ORDER BY quarter_end DESC
  LIMIT 1
)
SELECT s.city_tier, CASE WHEN s.new_city = 1 THEN 'New city' ELSE 'Existing city' END AS city_type,
       COUNT(DISTINCT s.store_id) AS stores,
       ROUND(AVG(m.delivery_share_pct)::numeric, 1) AS delivery_share_pct,
       (SELECT value FROM network) AS network_delivery_pct,
       ROUND((AVG(m.delivery_share_pct) - (SELECT value FROM network))::numeric, 1) AS gap_pts
FROM stores s
JOIN store_months m USING (store_id)
GROUP BY s.city_tier, s.new_city
ORDER BY s.city_tier, s.new_city DESC;

-- name: neighbour_lfl
-- LFL of the nearest existing store over a new store's first six months, by distance between the two.
SELECT CASE WHEN nearest_store_km < 1 THEN '0-1 km' WHEN nearest_store_km < 2 THEN '1-2 km'
            WHEN nearest_store_km < 3 THEN '2-3 km' WHEN nearest_store_km < 4 THEN '3-4 km'
            ELSE '4 km or more' END AS distance_band,
       COUNT(*) AS new_stores,
       ROUND(AVG(neighbour_lfl_pct)::numeric, 1) AS avg_neighbour_lfl_pct,
       COUNT(*) FILTER (WHERE neighbour_lfl_pct < 0) AS neighbours_shrinking
FROM stores
WHERE neighbour_lfl_pct IS NOT NULL
GROUP BY 1
ORDER BY 1;

-- name: support_ranking
-- Stores open 6+ months that have never reached 80% of benchmark, ranked by the monthly sales gap.
WITH ramp AS (
  SELECT store_id, MIN(month_since_open) FILTER (WHERE ratio_to_benchmark >= 0.8) AS month_ramped,
         MAX(month_since_open) AS last_month
  FROM store_months
  GROUP BY store_id
), latest AS (
  SELECT m.store_id, m.ads_rs, m.ratio_to_benchmark
  FROM store_months m JOIN ramp r ON r.store_id = m.store_id AND r.last_month = m.month_since_open
)
SELECT RANK() OVER (ORDER BY (0.8 * s.benchmark_ads_rs - l.ads_rs) DESC) AS support_rank,
       s.store_id, s.town, s.open_quarter, s.city_tier, s.new_city, s.months_open,
       l.ratio_to_benchmark AS latest_ratio,
       ROUND(30 * (0.8 * s.benchmark_ads_rs - l.ads_rs)) AS monthly_sales_gap_rs,
       g.ramp_shape, g.shape_recovery_pct,
       CASE WHEN g.ramp_shape = 'Rising' THEN 'Fix operations' ELSE 'Review the site' END AS next_step
FROM stores s
JOIN ramp r USING (store_id)
JOIN latest l USING (store_id)
LEFT JOIN store_segments g USING (store_id)
WHERE s.months_open >= 6 AND r.month_ramped IS NULL
ORDER BY support_rank;

-- name: store_scorecard
-- One row per new store with its monthly ratios, for the prototype to recompute any filter or threshold.
SELECT s.store_id, s.town, s.open_quarter, s.open_month, s.city_tier, s.new_city, s.months_open,
       s.benchmark_ads_rs, s.nearest_store_km, s.neighbour_lfl_pct, s.delivery_min_first3, s.repeat_30d_pct,
       g.ramp_shape, g.shape_recovery_pct,
       ROUND(AVG(m.delivery_share_pct)::numeric, 1) AS delivery_share_pct,
       string_agg(m.ratio_to_benchmark::text, ',' ORDER BY m.month_since_open) AS ratios
FROM stores s
JOIN store_months m USING (store_id)
LEFT JOIN store_segments g USING (store_id)
GROUP BY s.store_id, s.town, s.open_quarter, s.open_month, s.city_tier, s.new_city, s.months_open,
         s.benchmark_ads_rs, s.nearest_store_km, s.neighbour_lfl_pct, s.delivery_min_first3, s.repeat_30d_pct,
         g.ramp_shape, g.shape_recovery_pct
ORDER BY s.store_id;

-- name: chain_store_adds
-- India store additions by QSR chain, Jun to Sep 2026 (MRO tracker): who else is opening fast.
SELECT RANK() OVER (ORDER BY net_change DESC) AS rank, chain, india_operator,
       stores_2026_06_30, stores_2026_09_30, net_change,
       ROUND(100.0 * net_change / stores_2026_06_30, 1) AS growth_pct
FROM qsr_store_counts
ORDER BY rank;
