"""Only the explicit public evidence, aggregate data, tests and analysis scripts leave the workspace."""

import json
import sys
from pathlib import Path

from ade_archive import ROOT, decode, table, write
from causes_tables import SOURCES

CONTENTS = [
    "docs/CAUSES.md",
    "scripts/causes_dates.py",
    "scripts/causes_archive.py",
    "scripts/causes_tables.py",
    "scripts/dayzero_czech.py",
    "scripts/ade_inputs.py",
    "scripts/ade_days.py",
    "scripts/ade_archive.py",
    "tests/test_causes.py",
    "data/dayzero/daily.json",
    "data/raw/causes/ons.xlsx",
    *[
        f"data/causes/{k}.json"
        for k in ("tables", "dates", "cardiac", "neuro", "sudden", "thailand")
    ],
]


def package(folder):
    folder.mkdir(exist_ok=True, parents=True)

    def data(name):
        return json.loads((ROOT / f"data/causes/{name}.json").read_text())

    d, t = data("dates"), data("tables")
    for name in ("england", "us", "florida"):
        table(
            folder / (name.capitalize() + ".csv" if name != "us" else "US-VSD.csv"),
            t[name],
        )
    table(folder / "Czech-days.csv", list(decode(d["labels"], d["columns"], d["rows"])))
    table(folder / "Czech-clock.csv", list(decode([], d["clockColumns"], d["clock"])))
    table(
        folder / "Czech-checks.csv",
        list(decode(d["labels"][:1], d["checkColumns"], d["checks"])),
    )
    c, thai = data("cardiac"), data("thailand")
    cases = []
    for src, items in [
        ("South Korea T3", c["korea"]),
        ("Heidelberg T2", c["heidelberg"]),
        ("Bangkok T3", thai["cases"]),
    ]:
        for i, r in enumerate(items, 1):
            cases.append(
                {
                    "source": src,
                    "row": r.get("caseNo", i),
                    "product": r["product"],
                    "dose": r["dose"],
                    "sex": r["sex"],
                    "age": r["age"],
                    "days": r["day"],
                    "timing": r.get("timing", str(r["day"]) + " days"),
                    "within0to27": r["day"] <= 27
                    if r["day"] is not None
                    else r["timing"] == "12 hours",
                    "assessment": r.get(
                        "attribution",
                        "Association not established"
                        if "finding" in r
                        else "Attributed",
                    ),
                    "finding": r.get(
                        "finding",
                        "Heart inflammation"
                        if "timing" in r
                        else "Sudden cardiac death attributed to myocarditis",
                    ),
                }
            )
    table(folder / "Autopsies.csv", cases)
    cards = [*c["reviews"], thai["review"], *data("neuro"), *data("sudden")]
    refs = [
        {"topic": item["title"], "label": link["label"], "url": link["url"]}
        for item in cards
        for link in item["sources"]
    ]
    for s in [*SOURCES, {"label": "Czech dated records", "url": d["source"]["url"]}]:
        refs.append({"topic": "Source tables", "label": s["label"], "url": s["url"]})
    table(folder / "Sources.csv", refs)
    (folder / "CAUSES.md").write_bytes((ROOT / "docs/CAUSES.md").read_bytes())
    write(folder / "Sources-and-analysis.zip", CONTENTS)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
