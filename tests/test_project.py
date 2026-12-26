import csv
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from generate_dataset import generate, months, openings, quarters  # noqa: E402
from helpers import engine, load, queries, run  # noqa: E402

NEON = pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (ROOT / ".env").exists(),
                          reason="needs DATABASE_URL (Neon)")


def snapshot():
    return {p.name: p.read_text() for p in sorted((ROOT / "data").glob("*.csv"))}


def test_data_reproduces():
    generate()
    first = snapshot()
    generate()
    assert snapshot() == first


def test_openings_match_public_counts():
    q = quarters(list(csv.DictReader((ROOT / "data" / "live" / "dominos_india_kpis.csv").open())))
    o = openings(q)
    assert o["Q2FY27"] == (88, 47)  # 2,513 -> 2,601 stores; 540 -> 587 cities
    assert sum(n for n, _ in o.values()) == 2601 - 2029
    assert months("Q4FY25") == [(2025, 1), (2025, 2), (2025, 3)]


def test_queries_are_named():
    assert len(queries()) >= 6


# Three scenarios that differ from the main data: tiny hand-made stores loaded into a scratch schema.
SCENARIO = {
    "stores": [
        # never reaches 80%: no month to ramp, must be ranked for support
        dict(store_id="T1", open_quarter="Q1FY26", open_month="2025-05", town="Test 1", city_tier=2, new_city=0,
             months_open=8, benchmark_ads_rs=60000, nearest_store_km=4.5, neighbour_lfl_pct=3.0,
             delivery_min_first3=30, repeat_30d_pct=30.0),
        # open three months: left out of the month-6 share even though it ramped
        dict(store_id="T2", open_quarter="Q2FY27", open_month="2026-07", town="Test 2", city_tier=1, new_city=0,
             months_open=3, benchmark_ads_rs=80000, nearest_store_km=1.0, neighbour_lfl_pct=None,
             delivery_min_first3=25, repeat_30d_pct=45.0),
        # new city, no store nearby: never in the neighbour LFL view
        dict(store_id="T3", open_quarter="Q1FY26", open_month="2025-05", town="Test 3", city_tier=3, new_city=1,
             months_open=8, benchmark_ads_rs=56000, nearest_store_km=None, neighbour_lfl_pct=None,
             delivery_min_first3=28, repeat_30d_pct=40.0),
    ],
    "ratios": {"T1": [0.3, 0.5, 0.6, 0.62, 0.65, 0.7, 0.72, 0.75], "T2": [0.5, 0.85, 0.9],
               "T3": [0.4, 0.7, 0.82, 0.9, 0.9, 0.95, 0.9, 0.92]},
}


@NEON
def test_scenarios_on_neon():
    import pandas as pd
    from sqlalchemy import text
    eng = engine()
    stores = pd.DataFrame(SCENARIO["stores"])
    months_ = pd.DataFrame([dict(store_id=s, month_since_open=i + 1, ads_rs=round(r * b), ratio_to_benchmark=r,
                                 delivery_share_pct=76.0)
                            for s, rs in SCENARIO["ratios"].items()
                            for b in [stores.set_index("store_id").benchmark_ads_rs[s]] for i, r in enumerate(rs)])
    segs = pd.DataFrame([dict(store_id="T1", ramp_shape="Flat", shape_recovery_pct=6.0)])
    schema = "jfl_ramp_test"
    with eng.begin() as con:
        con.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE; CREATE SCHEMA "{schema}"'))
        for name, df in [("stores", stores), ("store_months", months_), ("store_segments", segs)]:
            df.to_sql(name, con, schema=schema, index=False)

    def q(name):
        with eng.begin() as con:
            con.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            return pd.read_sql(text(queries()[name]), con)

    try:
        support = q("support_ranking")
        assert support.store_id.tolist() == ["T1"]
        assert support.monthly_sales_gap_rs[0] == 30 * (0.8 * 60000 - 0.75 * 60000)
        assert support.next_step[0] == "Review the site"
        city = q("ramp_by_city_type").set_index("city_type")
        assert city.loc["Existing city", "stores_open_6m"] == 1  # T2 (3 months) left out
        assert city.loc["Existing city", "pct_ramped_by_m6"] == 0
        assert city.loc["New city", "pct_ramped_by_m6"] == 100
        band = q("neighbour_lfl")
        assert band.new_stores.sum() == 1  # only T1 has a neighbour LFL
    finally:
        with eng.begin() as con:
            con.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))


@NEON
def test_every_query_runs_on_neon():
    generate()
    load()
    for name in queries():
        assert len(run(name)), f"{name} returned no rows"


@NEON
def test_headline_matches_sql():
    city = run("ramp_by_city_type").set_index("city_type")
    assert city.loc["New city", "pct_ramped_by_m6"] < city.loc["Existing city", "pct_ramped_by_m6"]
    net = run("network_by_quarter").set_index("quarter")
    assert net.loc["Q2FY27", "new_cities"] == 47 and net.loc["Q2FY27", "net_adds"] == 88
