"""Scrape Domino's India network and store-productivity KPIs into data/live/*.csv.

Sources (both public, robots.txt allows them, no login, no personal data):
1. Jubilant FoodWorks' quarterly earnings presentations and letters to shareholders, the PDFs linked from
   https://www.jubilantfoodworks.com/investors-financial-information. Text is pulled out of the PDFs with a
   small stdlib reader (no PDF library is installed), then the KPIs are read with regexes.
   The Q2 FY27 PDFs sit on api.dominos.co.in, whose robots.txt disallows them, so they are not fetched.
2. Market Research Outlook's India restaurant outlet tracker (store counts by chain, Jun and Sep 2026),
   which also supplies Domino's India stores for Q1 and Q2 FY27.

Outputs:
- data/live/dominos_india_kpis.csv: one row per (quarter, metric), long format, with the source document.
- data/live/qsr_store_counts.csv: India store counts by chain and operator, 30 Jun and 30 Sep 2026.
Run: .venv/bin/python scraper/scrape.py
"""
import csv
import re
import zlib
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup

try:
    from scraper import polite
except ImportError:  # run as a script
    import polite

OUT = Path(__file__).resolve().parent.parent / "data" / "live"
LISTING = "https://www.jubilantfoodworks.com/investors-financial-information"
TRACKER = "https://marketresearchoutlook.com/india-restaurant-foodservice-tracker/"
FILES = "https://www.jubilantfoodworks.com/Uploads/Files/"
# Oldest first, so a later document's (restated) figure wins for the same quarter and metric.
DOCS = [
    ("Q1FY26", "Q1 FY26 earnings presentation", FILES + "1223foodfile-Q1FY26_EarningsPresentation.pdf"),
    ("Q2FY26", "Q2 FY26 earnings presentation", FILES + "1264foodfile-Q2FY26_EarningsPresentation.pdf"),
    ("Q3FY26", "Q3 FY26 earnings presentation", FILES + "1301foodfile-Q3FY26_EarningsPresentation.pdf"),
    ("Q4FY26", "Q4 FY26 earnings presentation", FILES + "1344foodfile-earningspresentation_n.pdf"),
    ("Q1FY27", "Q1 FY27 letter to shareholders", FILES + "1396foodfile-q1fy27-letter-shareholders.pdf"),
]
QUARTER_END = {"Q1": "06-30", "Q2": "09-30", "Q3": "12-31", "Q4": "03-31"}
N = r"(\d[\d ,]*(?:\. ?\d+)?)"  # PDF text splits digits with stray spaces: "4 84", "2, 240", "1 1.6"
HEADLINES = {  # metric -> pattern for the quarter's own headline bullet; first match wins
    "new_cities": rf"(?:entered|expanded to|expanding to|[Ee]xpansion in|expanded in) {N} new cities",
    "cities": rf"(?:consumers across|now present across|present in|reached) {N} cities|Cities present: {N}",
    "stores_added": rf"Added {N} stores;|{N} stores added;",
    "lfl_pct": rf"LFL (?:growth of|recovers to) {N} ?%",
    "order_growth_pct": rf"order growth (?:of )?{N} ?%",
    "delivery_mix_pct": rf"(?:[Dd]elivery (?:[Cc]hannel )?mix (?:is now at|at|stood at)|channel share now at) {N} ?%",
    "mature_ads_rs": rf"(?:Mature [Ss]tore ADS came in at|ADS at) Rs\. ?{N}",
}
SERIES_LABELS = {"Domino's Mature Store ADS": "mature_ads_rs", "Domino's LFL Growth": "lfl_pct"}


def save(name: str, rows: list[dict]) -> Path:
    """Write rows to data/live/<name>.csv with a fetched_at column."""
    if not rows:
        raise SystemExit(f"{name}: no rows scraped; the page may have changed")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = OUT / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0].keys(), "fetched_at"])
        w.writeheader()
        w.writerows({**r, "fetched_at": stamp} for r in rows)
    return path


def pdf_text(data: bytes) -> str:
    """Visible text of a PDF whose fonts map to WinAnsi: the strings shown by Tj/TJ in deflated streams."""
    def unescape(s: bytes) -> bytes:
        s = re.sub(rb"\\([nrtbf])", b" ", s)
        s = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8) & 255]), s)
        return re.sub(rb"\\(.)", rb"\1", s)

    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            d = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        for op in re.finditer(rb"\[((?:[^\]\\]|\\.)*)\]\s*TJ|\(((?:[^)\\]|\\.)*)\)\s*Tj|(T\*|Td|TD|Tm|ET)", d):
            if op.group(3):
                out.append(b" ")
            elif op.group(2) is not None:
                out.append(unescape(op.group(2)))
            else:
                for s, kern in re.findall(rb"\(((?:[^)\\]|\\.)*)\)|(-?\d+\.?\d*)", op.group(1)):
                    out.append(unescape(s) if s else (b" " if kern and float(kern) < -200 else b""))
    text = b"".join(out).decode("cp1252", "replace").replace("’", "'")
    return re.sub(r"\s+", " ", text)


def num(s: str) -> float:
    return float(re.sub(r"[ ,]", "", s))


def quarter_end(q: str) -> str:
    fy = 2000 + int(q[4:])
    return f"{fy if q[:2] == 'Q4' else fy - 1}-{QUARTER_END[q[:2]]}"


def series(text: str):
    """Charts print as 'v1 v2 ... vk Q1FY25 ... QkFYxx <label>'. Yield (quarters, values, start, label)."""
    for m in re.finditer(r"((?:Q[1-4]FY\d\d ){3,})", text + " "):
        quarters = m.group(1).split()
        before = text[: m.start()].split()[-len(quarters):]
        if len(before) == len(quarters) and all(re.fullmatch(r"-?[\d,]+(?:\.\d+)?%?", v) for v in before):
            yield quarters, [num(v.rstrip("%")) for v in before], m.start(), text[m.end(): m.end() + 40]


def kpis_from(quarter: str, doc: str, url: str, text: str) -> dict:
    found = {}
    for metric, pat in HEADLINES.items():
        m = re.search(pat, text)
        if m:
            found[(quarter, metric)] = num(next(g for g in m.groups() if g))
    taken = set()
    for quarters, values, start, label in series(text):
        metric = next((v for k, v in SERIES_LABELS.items() if label.startswith(k)), None)
        if metric is None and "India Network" in text[max(0, start - 400): start + 400]:
            # The India network slide's cities and stores charts come first; international store charts
            # (Sri Lanka, Turkey) follow, so keep only the first chart of each kind.
            metric = "cities" if max(values) < 1000 else "stores"
        if metric and metric not in taken:
            taken.add(metric)
            found.update({(q, metric): v for q, v in zip(quarters, values)})
    return {k: {"value": v, "source": doc, "source_url": url} for k, v in found.items()}


def tracker() -> tuple[list[dict], dict]:
    soup = BeautifulSoup(polite.get(TRACKER).text, "html.parser")
    table = next(t for t in soup.select("table") if "India operator" in t.get_text())
    rows = []
    for tr in table.select("tr")[1:]:
        cells = [c.get_text(" ", strip=True) for c in tr.select("td")]
        if len(cells) < 8 or not cells[0]:
            continue
        rows.append({
            "chain": cells[0].replace("’", "'"), "format": cells[1], "india_operator": cells[2],
            "stores_2026_06_30": int(num(cells[3])), "stores_2026_09_30": int(num(cells[4])),
            "net_change": int(num(cells[4])) - int(num(cells[3])), "source": cells[7], "source_url": TRACKER,
        })
    dominos = next(r for r in rows if r["chain"] == "Domino's")
    src = {"source": f"MRO outlet tracker (from {dominos['source']})", "source_url": TRACKER}
    return rows, {("Q1FY27", "stores"): {"value": dominos["stores_2026_06_30"], **src},
                  ("Q2FY27", "stores"): {"value": dominos["stores_2026_09_30"], **src}}


def main() -> None:
    linked = polite.get(LISTING).text
    kpis: dict = {}
    for quarter, doc, url in DOCS:
        if url.rsplit("/", 1)[1] not in linked:
            raise SystemExit(f"{doc} is no longer linked from {LISTING}; update DOCS")
        found = kpis_from(quarter, doc, url, pdf_text(polite.get(url).content))
        print(f"{doc}: {len(found)} values")
        for k, v in found.items():
            old = kpis.get(k)
            if old and abs(old["value"] - v["value"]) > 0.05:
                print(f"  restated {k}: {old['value']} ({old['source']}) -> {v['value']}")
        kpis.update(found)
    chains, mro = tracker()
    kpis.update(mro)
    order = {q: i for i, q in enumerate(sorted({q for q, _ in kpis}, key=lambda q: (q[4:], q[:2])))}
    rows = [{"quarter": q, "quarter_end": quarter_end(q), "metric": m,
             "value": int(v["value"]) if float(v["value"]).is_integer() else v["value"],
             "source": v["source"], "source_url": v["source_url"]}
            for (q, m), v in sorted(kpis.items(), key=lambda kv: (order[kv[0][0]], kv[0][1]))]
    print(save("dominos_india_kpis", rows), len(rows), "rows")
    print(save("qsr_store_counts", chains), len(chains), "rows")


if __name__ == "__main__":
    main()
