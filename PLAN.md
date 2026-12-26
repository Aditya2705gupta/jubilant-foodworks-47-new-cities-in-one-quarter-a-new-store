# Plan: a new-store ramp scorecard for Domino's India

## Who uses it
A network-planning or business analyst at Jubilant FoodWorks who reviews each quarter's new Domino's stores:
which ones are reaching normal sales, which need operations support, and which look like a wrong site. Behind
the data is the small-city customer ordering for the first time, whose first late order decides whether they
order again.

## The one question
Of the stores opened in each quarter, how many reach a normal sales level by month six, by city tier and
new-city versus existing-city, and which slow stores should get help first?

## Data model
- `data/live/dominos_india_kpis.csv` (live, scraped): stores, cities, new cities, LFL, order growth, delivery
  mix and mature-store ADS per quarter, Q1 FY25 to Q2 FY27, from JFL decks and letters plus the MRO tracker.
- `data/live/qsr_store_counts.csv` (live): India store counts by chain, Jun and Sep 2026.
- `data/reported_kpis.csv`: the Q2 FY27 figures the scraper cannot fetch (587 cities, 47 new cities, LFL 4.1%,
  order growth 6.3%, delivery 75.8%), typed in from the JFL letter of 6 Nov 2026 as cited in RESEARCH.md.
- `data/stores.csv` (synthetic): one row per new store. The number of openings per quarter is the public net
  store addition, and the number of new-city stores is the public count of new cities. Tier, distance to the
  nearest existing store, neighbour LFL and first-months delivery time are synthetic.
- `data/store_months.csv` (synthetic): one row per store per month since opening, to Sep 2026: average daily
  sales (ADS), the ratio to its tier benchmark, delivery share.
- `data/store_segments.csv` (model output): ramp shape cluster per store and how often past stores of that
  shape recovered.

Tier benchmark = latest public mature-store ADS (Rs 80,069, Q4 FY26) x 1.0 / 0.85 / 0.7 for tier 1 / 2 / 3
(assumption). A store has "ramped" in the first month its ADS reaches 80% of its benchmark (adjustable).

## Analysis
- SQL (Neon, `sql/queries.sql`): network by quarter with LAG (net adds, new cities), openings by cohort with a
  running total, ramp curve by tier, months to ramp by cohort and tier (percentile, FILTER), delivery mix
  against 75.8%, neighbour LFL inside and outside the delivery radius, support-first ranking (RANK by monthly
  sales gap), the per-store scorecard the prototype reads, and chain store additions.
- Python (`model/segments.py`): KMeans (k=3) on the first six months' ramp shape. Trained on older cohorts,
  tested on the Q2 FY26 cohort: does the shape cluster predict "ramps by month 12" for stores that were slow at
  month 6 better than a simple rule (month-6 ratio of 0.65 or more)?
- `analysis.py`: prints the headline numbers and draws the static ramp chart for the README and report.

## Prototype screen
Stage band with the problem and a Today/Fix flowchart. One switch:
- Customer view: the Domino's app order tracker as a first-time customer in a chosen new store's town sees it.
- Team view: filters (opening quarter, city tier, ramp threshold, delivery radius) that recompute the KPI tiles,
  the ramp curve, the cohort table and the support-first list. Live public network numbers with "Data last
  updated". "Check the numbers" links to SQL lines and CSVs.

## Three test scenarios (differ from the main data)
1. A store that never reaches the threshold: no month to ramp, counted as not ramped, ranked by its gap.
2. A store open only three months: left out of the month-six share, shown as too early.
3. A new-city store with no store nearby: never flagged for cannibalisation, whatever the radius.

## Headline number
Share of new stores reaching ramp by month six, new-city versus existing-city stores, and the LFL of existing
stores within 3 km of a new opening versus those further away (both on synthetic data).
