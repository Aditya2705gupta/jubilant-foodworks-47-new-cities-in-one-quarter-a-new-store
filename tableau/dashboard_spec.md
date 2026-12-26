# Tableau dashboard spec

Aditya publishes this on Tableau Public from the extracts in `data/`. Until then the README shows the static
chart `report/ramp_curve.png`.

- **Data source:** `data/stores.csv` joined to `data/store_months.csv` on `store_id` (one to many), left join
  `data/store_segments.csv` on `store_id`. Separate source: `data/live/dominos_india_kpis.csv` (long format:
  pivot `metric` into columns).
- **Calculated fields:**
  - `Ramped` = `[ratio_to_benchmark] >= [Ramp line]` (parameter `Ramp line`, 0.6 to 1.0, default 0.8)
  - `Month ramped` = `{FIXED [store_id] : MIN(IF [Ramped] THEN [month_since_open] END)}`
  - `Ramped by month 6` = `IF [months_open] >= 6 THEN IIF([Month ramped] <= 6, 1, 0) END` (null for younger stores)
  - `Monthly gap Rs` = `30 * ([Ramp line] * [benchmark_ads_rs] - [ads_rs])` on each store's last month
  - `Within radius` = `[nearest_store_km] <= [Delivery radius]` (parameter, 1 to 5 km, default 3)
- **Sheets:**
  1. KPI band: stores opened, AVG(`Ramped by month 6`), median `Month ramped`, AVG(`neighbour_lfl_pct`) split by `Within radius`.
  2. Ramp curve: line; columns `month_since_open` (1 to 18), rows MEDIAN(`ratio_to_benchmark`), colour `city_tier`, reference line at `Ramp line`.
  3. Cohort table: rows `open_quarter`; columns stores, SUM(`new_city`), AVG(`Ramped by month 6`) as a bar, median `Month ramped`.
  4. Neighbour LFL: bars of AVG(`neighbour_lfl_pct`) by distance band (0-1, 1-2, 2-3, 3-4, 4+ km).
  5. Support list: table of stores with `months_open` >= 6 and null `Month ramped`, sorted by `Monthly gap Rs` descending, top 10, with `ramp_shape`.
  6. Network: bars of net additions and new cities per quarter from the live KPIs.
- **Filters (apply to all sheets 1-5):** `open_quarter`, `new_city`, `city_tier`; parameters `Ramp line` and `Delivery radius`.
- **Dashboard layout:** 1280 x 900. Top: the KPI band, with "Ramped by month 6" as the one big number. Middle: ramp
  curve left, cohort table right. Bottom: support list full width, neighbour LFL and network bars beneath it.
  Footer text: "Store-level data is synthetic, shaped to JFL's public store counts."
- **Click steps:**
  1. Connect to Text file `stores.csv`; add `store_months.csv` and `store_segments.csv` as relationships on `store_id`.
  2. Create the two parameters and the calculated fields above.
  3. Build sheets 1 to 6; show the parameter controls.
  4. New dashboard, fixed size 1280 x 900, place sheets as in the layout, add the filters and apply to all using this source.
  5. Publish to Tableau Public and paste the link below.
- **Published link:** not published yet.
