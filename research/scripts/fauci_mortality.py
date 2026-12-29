"""Reproduce the archived CDC monthly comparison from two aggregate CSV exports.

From the repository root, save the two URLs below as primary.csv and mirror.csv,
then run python3 research/scripts/fauci_mortality.py primary.csv mirror.csv.
No network access or external packages are required. The exports represent the
same underlying dataset and are checked for consistency, not independence.
"""

import argparse
import csv
import json
from pathlib import Path
from statistics import fmean

SOURCE = "https://data.cdc.gov/resource/3rge-nu2a.csv?$limit=50000"
MIRROR = "https://data.cdc.gov/api/v3/views/3rge-nu2a/query.csv?$limit=50000"
OUT = Path(__file__).resolve().parents[1] / "data/fauci/cdc-deaths.json"
AGE = ("12-17", "18-29", "30-49", "50-64", "65-79", "80+", "all_ages_adj")
WEEKS = {"MAY 2021": range(202118, 202122), "JUN 2021": range(202122, 202127)}
COLUMNS = (
    "outcome month mmwr_week age_group vaccine_product vaccinated_with_outcome "
    "fully_vaccinated_population unvaccinated_with_outcome unvaccinated_population "
    "crude_vax_ir crude_unvax_ir crude_irr age_adj_vax_ir age_adj_unvax_ir "
    "age_adj_irr continuity_correction"
).split()


def read_slice(path):
    """Keep source strings, blanks and zeroes intact, dropping only API metadata."""
    rows = []
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if not set(COLUMNS) <= set(reader.fieldnames or ()):
            raise ValueError("Unexpected CDC columns")
        for r in reader:
            if (r["outcome"] == "death" and r["month"] in WEEKS
                    and r["vaccine_product"] == "all_types"):
                rows.append([r[key] for key in COLUMNS])
    return sorted(rows, key=lambda x: (x[2], x[3]))


def compute(rows):
    by_key = {}
    for row in rows:
        rec = dict(zip(COLUMNS, row, strict=True))
        key = (rec["month"], int(rec["mmwr_week"]), rec["age_group"])
        if key in by_key or rec["outcome"] != "death" or rec["vaccine_product"] != "all_types":
            raise ValueError("Repeated or out-of-scope record")
        by_key[key] = rec
    expected = {(month, week, age) for month, weeks in WEEKS.items()
                for week in weeks for age in AGE}
    if set(by_key) != expected:
        raise ValueError("Incomplete month or unexpected age band")
    result = {}
    for month, weeks in WEEKS.items():
        for week in weeks:
            for column in ("vaccinated_with_outcome", "unvaccinated_with_outcome"):
                total = int(by_key[month, week, AGE[-1]][column])
                if sum(int(by_key[month, week, a][column]) for a in AGE[:-1]) != total:
                    raise ValueError("Weekly deaths do not reconcile")
        groups = {}
        for age in AGE:
            part = [by_key[month, w, age] for w in weeks]
            # Use CDC's standardized rates directly. Pooling populations or
            # averaging weekly rate ratios would give different quantities.
            prefix = "age_adj_" if age == AGE[-1] else "crude_"
            v = sum(int(r["vaccinated_with_outcome"]) for r in part)
            u = sum(int(r["unvaccinated_with_outcome"]) for r in part)
            vr = fmean(float(r[prefix + "vax_ir"]) for r in part)
            ur = fmean(float(r[prefix + "unvax_ir"]) for r in part)
            groups[age] = dict(v_deaths=v, u_deaths=u, v_weekly=vr, u_weekly=ur,
                               u_to_v=ur / vr if vr else None)
        result[month] = groups
    return result


def build(primary, mirror):
    rows = read_slice(primary)
    if rows != read_slice(mirror):
        raise ValueError("The CDC extracts disagree")
    return dict(dataset="3rge-nu2a", revised="2023-02-22",
                metadata="https://data.cdc.gov/api/views/3rge-nu2a",
                sources=[SOURCE, MIRROR], columns=COLUMNS, rows=rows,
                months=compute(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path)
    parser.add_argument("mirror", type=Path)
    args = parser.parse_args()
    data = build(args.primary, args.mirror)
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n",
                   encoding="utf-8")
