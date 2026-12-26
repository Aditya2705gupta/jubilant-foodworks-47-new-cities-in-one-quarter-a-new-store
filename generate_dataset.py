"""Synthetic new-store data for Domino's India, calibrated to the live public KPIs in data/live/.

Public anchors (data/live/dominos_india_kpis.csv, scraped from JFL decks and letters and the MRO tracker):
- openings per quarter = the change in Domino's India store count (net additions), Q2 FY25 to Q2 FY27
- new-city stores per quarter = the change in cities served (one store per new city, an assumption)
- tier benchmark = the latest mature-store ADS (Rs per store per day) x a tier factor (an assumption)
Everything at store level (tier, ramp, distance, neighbour LFL, delivery time) is synthetic. Fixed seed.
"""
import csv
import math
import random
from pathlib import Path

SEED = 42
ROOT = Path(__file__).parent
DATA = ROOT / "data"
LIVE = DATA / "live" / "dominos_india_kpis.csv"
LAST_MONTH = (2026, 9)  # data runs to 30 Sep 2026, the end of Q2 FY27
TIER_FACTOR = {1: 1.0, 2: 0.85, 3: 0.7}  # assumption: smaller towns mature at lower daily sales
# Q2 FY27 figures the scraper can't fetch (the PDFs sit behind a robots.txt block); from the JFL letter to
# shareholders of 6 Nov 2026 as cited in RESEARCH.md.
LETTER = "https://nse-bse-announcements.s3.ap-south-1.amazonaws.com/jublfood/JUBLFOOD_06112026152646_LettertoShareholders.pdf"
REPORTED = {"cities": 587, "new_cities": 47, "stores_added": 88, "lfl_pct": 4.1, "order_growth_pct": 6.3,
            "delivery_mix_pct": 75.8}
# Ramp shapes (synthetic): share by store type, target ratio to benchmark, months constant, delivery minutes.
SHAPES = {
    "steady": dict(target=(0.92, 1.15), tau=(1.3, 2.6), start=0.6, minutes=27, repeat=0.42),
    "slow_start": dict(target=(0.9, 1.05), tau=(4.5, 8.0), start=0.7, minutes=41, repeat=0.28),
    "weak_site": dict(target=(0.55, 0.74), tau=(1.5, 3.5), start=0.6, minutes=30, repeat=0.33),
}
MIX = {True: (0.5, 0.28, 0.22), False: (0.7, 0.17, 0.13)}  # new city?: steady, slow_start, weak_site


def quarters(rows):
    """Quarter -> {metric: value}, with Q2 FY27 completed from the letter, oldest first."""
    q = {}
    for r in rows:
        q.setdefault(r["quarter"], {})[r["metric"]] = float(r["value"])
    for k, v in REPORTED.items():
        q.setdefault("Q2FY27", {}).setdefault(k, v)
    return dict(sorted(q.items(), key=lambda kv: (kv[0][4:], kv[0][:2])))


def openings(q):
    """Quarter -> (stores opened, of which in new cities). Store counts missing for a quarter are rebuilt from
    'stores added'; the new-city count falls back to the change in cities."""
    out, stores, cities = {}, None, None
    for name, m in q.items():
        s = m.get("stores", (stores or 0) + m.get("stores_added", 0))
        c = m.get("cities")
        if stores is not None:
            out[name] = (int(s - stores), int(m.get("new_cities", c - cities)))
        stores, cities = s, c
    return out


def months(name):
    """The three calendar months (year, month) of a fiscal quarter like Q2FY27 (FY27 = Apr 2026 to Mar 2027)."""
    fy, n = 2000 + int(name[4:]), int(name[1])
    first = 4 + 3 * (n - 1)  # month number counted from January of fy - 1; 13 = January of fy
    return [(fy - 1 + (first + i - 1) // 12, (first + i - 1) % 12 + 1) for i in range(3)]


def write(name, rows):
    path = DATA / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def generate() -> Path:
    rng = random.Random(SEED)
    DATA.mkdir(exist_ok=True)
    q = quarters(list(csv.DictReader(LIVE.open())))
    ads = [m["mature_ads_rs"] for m in q.values() if "mature_ads_rs" in m][-1]
    write("reported_kpis", [{"quarter": "Q2FY27", "quarter_end": "2026-09-30", "metric": k, "value": v,
                             "source": "JFL letter to shareholders, 6 Nov 2026", "source_url": LETTER}
                            for k, v in REPORTED.items()])
    stores, store_months, n = [], [], 0
    for quarter, (opened, new_city) in openings(q).items():
        for i in range(opened):
            n += 1
            is_new = i < new_city
            tier = (3 if rng.random() < 0.85 else 2) if is_new else rng.choices([1, 2, 3], [0.4, 0.35, 0.25])[0]
            shape = rng.choices(list(SHAPES), MIX[is_new])[0]
            s = SHAPES[shape]
            target, tau = rng.uniform(*s["target"]), rng.uniform(*s["tau"]) + (0.8 if tier == 3 else 0)
            year, month = rng.choice(months(quarter))
            open_months = (LAST_MONTH[0] - year) * 12 + LAST_MONTH[1] - month + 1
            km = None if is_new else round(min(9, max(0.6, rng.lognormvariate(math.log(3.2), 0.5))), 1)
            neighbour_lfl = None
            if km is not None and open_months >= 6:  # neighbour's LFL over the new store's first six months
                neighbour_lfl = round(4.0 + rng.gauss(0, 3) - 9 * max(0.0, 1 - km / 3.5), 1)
            benchmark = round(ads * TIER_FACTOR[tier])
            stores.append({
                "store_id": f"DS-{n:04d}", "open_quarter": quarter, "open_month": f"{year}-{month:02d}",
                "town": f"{'New town' if is_new else 'Town'} {n:03d}", "city_tier": tier,
                "new_city": int(is_new), "months_open": open_months, "benchmark_ads_rs": benchmark,
                "nearest_store_km": km, "neighbour_lfl_pct": neighbour_lfl,
                "delivery_min_first3": round(rng.gauss(s["minutes"] + (2 if tier == 3 else 0), 4)),
                "repeat_30d_pct": round(100 * min(0.7, max(0.1, rng.gauss(s["repeat"], 0.05))), 1),
            })
            base_delivery = {1: 0.74, 2: 0.77, 3: 0.8}[tier]
            for m in range(1, open_months + 1):
                # rounded first, so ads_rs and the ratio agree exactly (SQL and the prototype use one each)
                ratio = round(max(0.05, target * (1 - s["start"] * math.exp(-(m - 1) / tau)) + rng.gauss(0, 0.04)), 3)
                store_months.append({
                    "store_id": f"DS-{n:04d}", "month_since_open": m, "ads_rs": round(ratio * benchmark),
                    "ratio_to_benchmark": round(ratio, 3),
                    "delivery_share_pct": round(100 * min(0.95, base_delivery + rng.gauss(0, 0.02)), 1),
                })
    write("store_months", store_months)
    path = write("stores", stores)
    import sys
    sys.path.insert(0, str(ROOT))
    from model.segments import run
    run()
    return path


if __name__ == "__main__":
    print(f"wrote {generate()}")
