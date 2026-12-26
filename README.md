# Spot the slow new Domino's stores by month six, not a year later

An independent project on **Jubilant Foodworks**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Jubilant Foodworks.

**Live prototype:** https://jubilant-foodworks-47-new-cities-in.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

> Store-level data is synthetic, generated to match public store counts. Findings are illustrative, not the company's real numbers. The quarterly network figures are real and scraped live.

## Problem

Domino's India added 88 stores in Q2 FY27 to reach 2,601 in 587 cities, and entered **47 new cities in that one
quarter**. Management plans about 300 additions a year. In the same quarter LFL was 4.1% while order growth was 6.3%,
so new stores carry more of the growth than same-store demand
([JFL letter to shareholders, 6 Nov 2026](https://nse-bse-announcements.s3.ap-south-1.amazonaws.com/jublfood/JUBLFOOD_06112026152646_LettertoShareholders.pdf),
[BytePost, Dec 2026](https://bytepost.co.in/how-dominos-india-makes-money/)). Eight commissaries are built for 4,000+
stores, so supply is not the limit ([OneHash, Nov-Dec 2026](https://www.onehash.ai/teardowns/dominos-india-supply-chain-jubilant-foodworks)).

At about a store a day, a slow new store hides inside the network average. The question is which new stores reach
normal sales fast, which take sales from a neighbour, and which slow ones need help first.

## The customer

Two people sit behind this scorecard:

1. **The network-planning analyst** who decides where the next 300 stores go and which recent openings need support.
   Today they see store count and network LFL; they need each cohort's ramp, month by month.
2. **The small-town customer ordering Domino's for the first time.** Their journey: the app says Domino's now delivers
   to their town, they order, and the store either keeps the speed promise or it doesn't. When a new store is stretched,
   the first order looks like this: "Order delayed by 1 hr. Pizza is cold. Veggie are stale"
   ([Zomato, Bengaluru, Dec 2026](https://www.zomato.com/review/bEKDnbb)), or "Order took 1 hour, and Order delivered to
   someone else" ([Zomato, Mumbai, Dec 2026](https://www.zomato.com/review/lXwPnRr?ztype=review&zid=552237418&zsource=facebook)).
   A customer like that may never order again, and the store never reaches what its site could do.

The prototype shows both: the customer view is the first order in a new town from three kinds of new store, and the
team view is the scorecard that tells them apart.

## Product thinking

- **Why this first:** site decisions are made at about one store a day. A cohort scorecard makes each quarter's openings
  teach the next quarter's site choices, and it needs no new data collection, only store sales by month.
- **Success metric:** share of new stores reaching the ramp line (80% of the tier benchmark) by month six.
  **Guardrail:** LFL of the existing store within delivery distance of each opening, tracked for six months.
- **Smallest version worth shipping:** one screen by opening quarter and city tier: store count, months to ramp,
  delivery mix, neighbour impact, and a ranked list of slow stores. That is the prototype.
- **Trade-off:** public data gives store counts and cities, not store sales. I kept the cohort sizes real and made the
  store-level sales synthetic and labelled, rather than presenting guesses as real numbers.
- **What to test next:** whether the scorecard's month-three flag picks the same stores as the regional teams would,
  run in shadow mode on two cohorts.

## Business questions

- Of the stores opened each quarter, what share reaches normal sales by month six, by city tier and new city against
  existing city?
- How much do new stores weaken the existing store nearby, and at what distance?
- Which slow stores should get help first, and is the fix operational or is it the site?

## Findings

All from `analysis.py` on the synthetic stores (shaped to public counts).

1. **New-city stores ramp later:** 52.9% of new-city stores (54 of 102 open six months or more) reach the ramp line by
   month six, against 70.2% in existing cities (240 of 342). Median months to ramp: 5 against 4.
2. **Openings near an existing store weaken it:** neighbour LFL is +1.0% for the 133 new stores within 3 km and +4.1% for
   the 209 further away. 58 of those 133 neighbours shrank.
3. **75 stores are below the line after six months or more,** together Rs 260.0 lakh a month short of it; the top 10 are
   Rs 58.6 lakh. The model splits them into 21 "Rising" (fix operations) and 54 "Flat" (review the site).
4. **The model ties a simple rule:** on the 27 slow stores of the Q2 FY26 test cohort, KMeans shape clusters and the
   rule "month 5-6 sales at 65% or more will recover" were both right on 74.1%. Past "Rising" slow stores ramped by
   month 12 in 88% of cases and "Flat" ones in 6%; rising stores had late first deliveries (about 41 minutes against 31).
   The value is the reason it gives, not better prediction.
5. **Q2 FY27's 47 new-city stores:** at the sample's new-city rate, about 22 of them will miss the line at month six.

![Median ramp curve by city tier (synthetic)](report/ramp_curve.png)

## Recommendations

1. **Review every opening cohort at month three and month six against its tier curve.** Owner: network planning.
   Impact: slow stores surface two to three quarters sooner. Test: shadow mode on two cohorts, comparing the scorecard's
   flags with the regional teams' own picks.
2. **Send "Rising" slow stores to operations first** (rider and shift cover). Owner: operations. Impact: these stores
   recovered in 88% of past cases in the sample. Test: A/B within the rising group for 8 weeks; decision rule: keep the
   extra cover if month-12 ramp share is 10 points higher than control.
3. **Hold back on sites within 2 km of an existing store unless that store is over capacity.** Owner: business
   development. Impact: in the sample the neighbour's LFL turns negative under 2 km. Test: track neighbour LFL for six
   months after every opening as the guardrail.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `network_by_quarter` | Live public KPIs per quarter; LAG for net adds and new cities | 10 |
| `openings_by_cohort` | Openings per quarter, new-city split, running total | 9 |
| `ramp_curve_by_tier` | Median and average sales ratio by month since opening, by tier | 54 |
| `months_to_ramp` | Share ramped by month 6 and median months to ramp, by quarter and tier | 27 |
| `ramp_by_city_type` | The headline: new city against existing city | 2 |
| `delivery_mix_vs_network` | New stores' delivery share against the 75.8% network mix | 5 |
| `neighbour_lfl` | Neighbour LFL by distance band | 5 |
| `support_ranking` | Slow stores ranked by monthly sales gap (RANK), with model shape and next step | 75 |
| `store_scorecard` | One row per store with its monthly ratios; what the prototype reads | 572 |
| `chain_store_adds` | India store additions by QSR chain, Jun to Sep 2026 | 8 |

## Walkthrough

1. The top band states the problem and shows the stage number: the share of new-city stores that ramp by month six.
2. **Customer view:** tap "Fast ramp", "Slow, late deliveries" and "Slow, deliveries on time". The phone shows the first
   order from that store's town (delivery time against the 20-minute promise) and the cards beside it show the store's
   month-six sales, repeat rate and ramp month.
3. Flip the switch to the **Domino's team view.** Change the opening quarter, city or tier, and move the ramp line or
   delivery radius: the KPI tiles, ramp curve, cohort table and support-first list all recompute.
4. "Check the numbers" links each figure to its SQL lines and CSV files. "Guide me" walks through all of this.

## Tested with

`tests/test_project.py` (pytest, on Neon):

1. **A store that never reaches the line** (8 months, peaks at 75%): no ramp month, counted as not ramped, ranked first
   for support with a gap of exactly 30 x (80% - 75%) x its benchmark, next step "Review the site". Passed.
2. **A store open only three months** that ramped in month 2: left out of the month-six share, so existing-city share
   stays 0% over 1 store. Passed.
3. **A new-city store with no store nearby:** never in the neighbour LFL view. Passed.

Also: the data reproduces byte for byte, Q2 FY27 openings equal the public 88 stores and 47 new cities, all 572 openings
add up to 2,601 - 2,029, and every query returns rows on Neon.

## How I used AI

Claude (Anthropic) wrote most of the code from my plan: the generator, the SQL, the clustering, the prototype and this
README. What I checked by hand: the public counts in the scraped CSV against the generator's cohorts, every SQL result
table, and 10 slow stores' monthly curves against their model label (all 10 matched what the curve showed; one "Rising"
store was still under the line at month 11). One correction: the first generator put Q4 openings a year in the future
(a fiscal-year bug), so 59 stores silently dropped out of the scorecard. I caught it because the cohort table listed Q4
FY25 after Q3 FY26; a test now pins the quarter-to-month mapping. A second: clustering all stores put every slow store in
one cluster, so I clustered only the stores that missed month six and added delivery time as a feature.

## Decisions

- **Track: data.** The lens is DA. Live data is JFL's public quarterly KPIs; store-level sales are synthetic because
  no store-level data is public.
- **Q2 FY27 figures typed in** (`data/reported_kpis.csv`): the scraper can't fetch the Q2 FY27 PDFs (robots.txt blocks
  their host), so 587 cities, 47 new cities, LFL 4.1%, order growth 6.3% and delivery 75.8% come from the JFL letter as
  cited in RESEARCH.md. The SQL prefers the live value when both exist.
- **Ramp line at 80% of a tier benchmark**, with tier factors 1.0 / 0.85 / 0.7 on the latest public mature-store ADS
  (Rs 80,069, Q4 FY26). Adjustable in the prototype.
- **Capex payback left out:** RESEARCH.md has no capex figure, so the business measure is the monthly sales gap in rupees.
- **Customer view as a phone:** the customer meets a new store through the Domino's app, so the order tracker is the
  honest surface. No logo file was provided, so the app bar shows the name "Domino's" in text.
- **Font:** Open Sans as the nearest free match for Domino's web type; I could not check the site's CSS without web access.
- **Chain comparison kept in SQL, not on screen:** fewer components; it is in the report data for the cluster.
- **Test scenarios use a scratch schema** (`jfl_ramp_test`) on the projects database, dropped after the test.

## Limitations

- Synthetic store data: ramp speeds, tier factors, distances, delivery times and the neighbour effect are my
  assumptions, so the findings show what the scorecard would surface, not what is true at Domino's.
- Net store additions stand in for openings; closures and relocations are not public. One store per new city is assumed.
- The model's test set is 27 stores; a 74.1% tie with the rule says little either way.
- There was no phone walk-through for this data project; the customer journey and friction come from public reviews in
  RESEARCH.md.
- No capex or store P&L is public, so payback months are not computed.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed) and runs the ramp-shape model
python helpers.py               # loads the CSVs into Postgres and runs every query in sql/queries.sql
python -m pytest -q
python analysis.py              # optional: headline numbers and the charts in report/
```
