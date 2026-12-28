"""Export the reviewed aggregate tables. Keep patient files outside the archive."""

import json
import sys
from pathlib import Path

from ade_archive import ROOT, decode, table, write

DATA = ["austria", "breakthrough", "ifr", "ihu", "ioannidis", "marseille"]
CONTENTS = [
    "docs/AUTHORS.md",
    "scripts/ade_archive.py",
    "scripts/authors_archive.py",
    "scripts/authors_breakthrough.py",
    "scripts/authors_ifr.py",
    "scripts/authors_ihu.py",
    "tests/test_authors.py",
    *[f"data/authors/{key}.json" for key in DATA],
]


def interval(values, name):
    estimate, low, high = values if values is not None else (None, None, None)
    return {name: estimate, name + "Low95": low, name + "High95": high}


def austria_rows(austria):
    for row in austria["rows"]:
        for endpoint, key, deaths in [
            ("All causes", "", "deaths"),
            ("COVID", "Covid", "covidDeaths"),
            ("Non-COVID", "NonCovid", "nonCovidDeaths"),
        ]:
            yield {
                "dose": row["dose"],
                "endpoint": endpoint,
                "vaccinatedDeathsFirstTwoWeeks": row[deaths],
                "allCauseDeathsPer100kVaccinatedPersonDays": row["rate"]
                if not key
                else None,
                **interval(row["original" + key], "originalHR"),
                **interval(row["corrected" + key], "correctedHR"),
            }


def outcomes(values):
    if values is None:
        values = [None] * 4
    elif 0 < values[0] < 10:
        raise ValueError("Unexpected small denominator in Marseille breakdown")
    names = ["patients", "deathsAdmissionDays0to42", "deathsAdmissionDays0to27", "icu"]
    return dict(zip(names, values, strict=True))


def marseille_tables(folder, ihu, cases):
    # The interval in the workbook ends at the positive test. Death dates are absent.
    columns = [
        "latestDoseToPositiveTestDays" if c == "delay" else c for c in cases["columns"]
    ]
    rows = list(decode(cases["labels"], columns, cases["rows"]))
    if any(row["cases"] < 10 for row in rows):
        raise ValueError("Unexpected small denominator in Marseille case filters")
    table(folder / "Marseille-14960.csv", rows)
    table(
        folder / "Marseille-30423.csv",
        [
            {
                "breakdown": r["group"],
                "category": r["label"],
                "vaccination": status,
                "suppressed": values is None,
                **outcomes(values),
            }
            for r in ihu["rows"]
            for status, values in zip(
                [*ihu["groups"], "All statuses"],
                [*r["values"], r["total"]],
                strict=True,
            )
        ],
    )
    table(
        folder / "Marseille-treatments.csv",
        [
            {"regimen": r["name"], "subset": name, **outcomes(r[k])}
            for r in ihu["treatments"]
            for k, name in [
                ("all", "All patients"),
                ("out", "Outpatient first"),
                ("direct", "Direct admission"),
                ("complete", "Complete vaccination and medical history"),
            ]
        ],
    )
    table(
        folder / "Marseille-deaths.csv",
        list(
            decode(
                [],
                ["firstDayFromAdmission", "lastDayFromAdmission", "deaths"],
                ihu["deaths"],
            )
        ),
    )
    table(
        folder / "Data-checks.csv",
        [
            *[{"study": "Fournier", **item} for item in cases["checks"]],
            *decode(
                [], ["label", "published", "observed"], ihu["checks"], study="Brouqui"
            ),
        ],
    )


def model_rows(ihu, cases):
    alpha_delta = next(r for r in cases["rows"] if r[:6] == [1, 0, 0, 0, 0, 0])
    for m in cases["models"]:
        yield {
            "study": "Fournier",
            "mortality": "Alpha and Delta cases, death interval unspecified",
            "model": m["label"],
            "term": "Any dose",
            "patients": alpha_delta[6],
            "deaths": alpha_delta[7],
            **interval([m["ratio"], m["low"], m["high"]], "refitOR"),
            **interval(
                [0.32, 0.16, 0.62] if m["label"] == "Age, sex and variant" else None,
                "publishedOR",
            ),
            **interval(None, "firthOR"),
        }
    for m in ihu["models"]:
        yield {
            "study": "Brouqui",
            "mortality": "Admission days 0–27"
            if "0–27" in m["label"]
            else "Admission days 0–42",
            "model": m["label"],
            "term": m["term"],
            "patients": m["n"],
            "deaths": m["deaths"],
            **interval(m["estimate"], "refitOR"),
            **interval(m["published"], "publishedOR"),
            **interval(m.get("firth"), "firthOR"),
        }


def source_rows(data, cards):
    def reference(topic, item):
        return {
            "topic": topic,
            "label": item.get("label") or item.get("title") or item["file"],
            "url": item["url"],
            "file": item.get("file"),
            "sha256": item.get("sha256"),
        }

    for group in [data["austria"], *cards]:
        for source in group["sources"]:
            yield reference(group["title"], source)
    for source in [*data["ihu"]["sources"], *data["ihu"]["inputs"]]:
        yield reference("Marseille · 30,423", source)
    yield reference("Marseille · 14,960", data["breakthrough"]["source"])
    for source in data["ifr"]["sources"]:
        yield reference("Pre-vaccination infection fatality", source)


def package(folder):
    folder.mkdir(exist_ok=True, parents=True)
    data = {
        key: json.loads((ROOT / f"data/authors/{key}.json").read_text()) for key in DATA
    }
    cards = [*data["ioannidis"], *data["marseille"]]
    ihu, cases = data["ihu"], data["breakthrough"]
    marseille_tables(folder, ihu, cases)
    table(folder / "Models.csv", list(model_rows(ihu, cases)))
    table(folder / "Austria.csv", list(austria_rows(data["austria"])))
    table(folder / "Survey-estimates.csv", data["ifr"]["rows"])
    table(folder / "Countries.csv", data["ifr"]["countries"])
    table(folder / "IFR-summary.csv", data["ifr"]["summary"])
    table(
        folder / "Study-counts.csv",
        [
            {"topic": card["title"], **counts}
            for card in cards
            for counts in card["counts"]
        ],
    )
    table(folder / "Sources.csv", list(source_rows(data, cards)))
    (folder / "AUTHORS.md").write_bytes((ROOT / "docs/AUTHORS.md").read_bytes())
    write(folder / "Sources-and-analysis.zip", CONTENTS)


if __name__ == "__main__":
    package(Path(sys.argv[1]))
