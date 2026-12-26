"""Headline numbers and the static charts for the README and report. Runs the named queries on Neon.
Run after helpers.py: .venv/bin/python analysis.py  (writes report/findings.json and report/*.png)"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from helpers import engine, run  # noqa: E402

ROOT = Path(__file__).parent
INK, MUTED, ACCENT, LINE = "#0a1317", "#5f6f7d", "#006491", "#ccd3db"


def findings(eng=None) -> dict:
    eng = eng or engine()
    city = run("ramp_by_city_type", eng).set_index("city_type")
    stores = run("store_scorecard", eng)
    near = stores[stores.neighbour_lfl_pct.notna()]
    inside = near[near.nearest_store_km <= 3]
    outside = near[near.nearest_store_km > 3]
    support = run("support_ranking", eng)
    net = run("network_by_quarter", eng).set_index("quarter")
    new_rate = city.loc["New city", "pct_ramped_by_m6"]
    q2 = stores[stores.open_quarter == "Q2FY27"]
    return {
        "stores_in_sample": int(len(stores)),
        "q2fy27_openings": int(net.loc["Q2FY27", "net_adds"]),
        "q2fy27_new_cities": int(net.loc["Q2FY27", "new_cities"]),
        "q2fy27_new_city_stores": int(q2.new_city.sum()),
        "new_city_pct_ramped_m6": float(new_rate),
        "existing_city_pct_ramped_m6": float(city.loc["Existing city", "pct_ramped_by_m6"]),
        "new_city_stores_6m": int(city.loc["New city", "stores_open_6m"]),
        "existing_city_stores_6m": int(city.loc["Existing city", "stores_open_6m"]),
        "new_city_median_months": float(city.loc["New city", "median_months_to_ramp"]),
        "existing_city_median_months": float(city.loc["Existing city", "median_months_to_ramp"]),
        "q2fy27_new_city_expected_slow": round(int(q2.new_city.sum()) * (1 - new_rate / 100)),
        "neighbour_lfl_within_3km": round(float(inside.neighbour_lfl_pct.mean()), 1),
        "neighbour_lfl_beyond_3km": round(float(outside.neighbour_lfl_pct.mean()), 1),
        "stores_within_3km": int(len(inside)),
        "stores_beyond_3km": int(len(outside)),
        "neighbours_shrinking_within_3km": int((inside.neighbour_lfl_pct < 0).sum()),
        "support_stores": int(len(support)),
        "support_fix_operations": int((support.next_step == "Fix operations").sum()),
        "support_review_site": int((support.next_step == "Review the site").sum()),
        "support_monthly_gap_rs_lakh": round(float(support.monthly_sales_gap_rs.sum()) / 1e5, 1),
        "support_top10_monthly_gap_rs_lakh": round(float(support.head(10).monthly_sales_gap_rs.sum()) / 1e5, 1),
        "model": json.loads((ROOT / "model" / "metrics.json").read_text()),
    }


def charts(eng=None) -> None:
    eng = eng or engine()
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": LINE, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                         "axes.spines.right": False})
    curve = run("ramp_curve_by_tier", eng)
    fig, ax = plt.subplots(figsize=(7, 3.4), dpi=160)
    for tier, colour in [(1, INK), (2, MUTED), (3, ACCENT)]:
        c = curve[curve.city_tier == tier]
        ax.plot(c.month_since_open, 100 * c.median_ratio, color=colour, lw=2, label=f"Tier {tier}")
    ax.axhline(80, color=LINE, lw=1, ls="--")
    ax.text(18, 81.5, "Ramp line: 80% of benchmark", ha="right", color=MUTED, fontsize=8)
    ax.set_xlabel("Months since opening")
    ax.set_ylabel("Median sales, % of tier benchmark")
    ax.set_ylim(0, 110)
    ax.set_xticks([1, 3, 6, 9, 12, 15, 18])
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("Synthetic data: median ramp curve by city tier", loc="left", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "ramp_curve.png")
    plt.close(fig)

    band = run("neighbour_lfl", eng)
    fig, ax = plt.subplots(figsize=(7, 3), dpi=160)
    colours = [ACCENT if b in ("0-1 km", "1-2 km", "2-3 km") else LINE for b in band.distance_band]
    ax.bar(band.distance_band, band.avg_neighbour_lfl_pct, color=colours)
    for x, (v, n) in enumerate(zip(band.avg_neighbour_lfl_pct, band.new_stores)):
        ax.text(x, max(v, 0) + 0.3, f"{v:+.1f}%  (n={n})", ha="center", fontsize=8, color=INK)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xlabel("Distance from the new store to the nearest existing store")
    ax.set_ylabel("Neighbour LFL, first 6 months")
    ax.set_title("Synthetic data: the nearer the new store, the weaker its neighbour", loc="left", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(ROOT / "report" / "neighbour_lfl.png")
    plt.close(fig)


if __name__ == "__main__":
    eng = engine()
    f = findings(eng)
    (ROOT / "report" / "findings.json").write_text(json.dumps(f, indent=2) + "\n")
    charts(eng)
    print(json.dumps(f, indent=2))
