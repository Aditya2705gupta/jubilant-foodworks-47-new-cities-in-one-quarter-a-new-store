"""Ramp-shape clusters for slow new stores: which look like past recoveries and which look flat.

Only stores that have not ramped by month 6 are clustered: KMeans (k=2) on the sales level in months 5-6, the
rise from months 2-3 to months 5-6, and the average delivery time in the first three months. Fit on slow stores
opened Q2 FY25 to Q1 FY26 (all have 12+ months), tested on the Q2 FY26 cohort.
Question: will a store that has not ramped by month 6 ramp by month 12?
Baseline rule: yes if its month 5-6 level is 0.65 or more. Model: yes if most past slow stores of its shape did.
Writes data/store_segments.csv and model/metrics.json.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent.parent
THRESHOLD = 0.8
TEST_COHORT = "Q2FY26"
FEATURES = ["level_m6", "rise", "delivery_min_first3"]


def features(stores: pd.DataFrame, months: pd.DataFrame) -> pd.DataFrame:
    m = months.pivot(index="store_id", columns="month_since_open", values="ratio_to_benchmark")
    f = stores.set_index("store_id")[["open_quarter", "months_open", "delivery_min_first3"]].copy()
    f = f[f.months_open >= 6]
    m = m.loc[f.index]
    f["level_m3"] = m[[2, 3]].mean(axis=1)
    f["level_m6"] = m[[5, 6]].mean(axis=1)
    f["rise"] = f.level_m6 - f.level_m3
    f["ramped_m6"] = (m[list(range(1, 7))] >= THRESHOLD).any(axis=1)
    by_m12 = (m[[c for c in m.columns if c <= 12]] >= THRESHOLD).any(axis=1)
    f["ramped_m12"] = np.where(f.months_open >= 12, by_m12, np.nan)
    return f


def name_clusters(centres: pd.DataFrame) -> dict:
    rising = int(centres.rise.idxmax())
    return {rising: "Rising", 1 - rising: "Flat"}


def run() -> dict:
    stores = pd.read_csv(ROOT / "data" / "stores.csv")
    months = pd.read_csv(ROOT / "data" / "store_months.csv")
    f = features(stores, months)
    f = f[~f.ramped_m6].copy()  # the stores that need a decision: not ramped by month 6
    known = f[f.ramped_m12.notna()]
    train = known[known.open_quarter != TEST_COHORT].index
    test = known[known.open_quarter == TEST_COHORT].index

    scaler = StandardScaler().fit(f.loc[train, FEATURES])
    km = KMeans(n_clusters=2, n_init=10, random_state=42).fit(scaler.transform(f.loc[train, FEATURES]))
    centres = pd.DataFrame(scaler.inverse_transform(km.cluster_centers_), columns=FEATURES)
    names = name_clusters(centres)
    f["ramp_shape"] = [names[c] for c in km.predict(scaler.transform(f[FEATURES]))]
    rate = f.loc[train].groupby("ramp_shape").ramped_m12.mean()
    f["shape_recovery_pct"] = (100 * f.ramp_shape.map(rate)).round(0)

    t = f.loc[test]
    truth = t.ramped_m12.astype(bool)
    baseline = t.level_m6 >= 0.65
    model = t.shape_recovery_pct >= 50
    metrics = {
        "train_slow_stores": int(len(train)), "test_cohort": TEST_COHORT, "test_slow_stores": int(len(test)),
        "test_recovered": int(truth.sum()),
        "baseline_accuracy_pct": round(100 * float((baseline == truth).mean()), 1),
        "model_accuracy_pct": round(100 * float((model == truth).mean()), 1),
        "recovery_pct_by_shape": {k: round(100 * v) for k, v in rate.items()},
        "train_by_shape": f.loc[train].ramp_shape.value_counts().to_dict(),
        "centres": {names[i]: {c: round(float(v), 3) for c, v in row.items()} for i, row in centres.iterrows()},
    }
    out = f.reset_index()[["store_id", "ramp_shape", "shape_recovery_pct"]]
    out.to_csv(ROOT / "data" / "store_segments.csv", index=False)
    (ROOT / "model" / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
