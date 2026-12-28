"""Recalculate Ioannidis group country medians from published aggregates and OSF inputs."""

import csv
import hashlib
import json
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/authors/ifr.json"
RAW = ROOT / "data/raw/authors/ifr"
FILES = [
    (
        "Pezzullo et al. · Table 1",
        "PMC9613797.1/PMC9613797.1.xml",
        "comparison/named-pezzullo.xml",
        "2b37804540e142fb0521cd6398b80e9ea6f178840a79df9465f5cd92fddd2e0e",
    ),
    (
        "Axfors and Ioannidis · Table 1",
        "PMC8934243.2/PMC8934243.2.xml",
        "comparison/named-axfors.xml",
        "83dedfa9085eea85a435adc046d344bc8982e092938298d066baa6b59e0e0334",
    ),
    (
        "Pezzullo · supplement",
        "PMC9613797.1/mmc1.docx",
        "authors/ifr/mmc1.docx",
        "964ec226b00adc36a29bb89db26f6fe0fa9bc15d46e7a424dbe78c2ee6b5664a",
    ),
    (
        "Axfors · appendix 5",
        "PMC8934243.2/10654_2022_853_MOESM1_ESM.docx",
        "authors/ifr/10654_2022_853_MOESM1_ESM.docx",
        "0a89c9a1797e3be3155860d10b45866195d5f52ee14b9175162b48fa1cc3e863",
    ),
    (
        "OSF · Pezzullo · sample sizes",
        "https://osf.io/download/4vzad/",
        "authors/ifr/number_tested_positive.csv",
        "cd93ccab1ae07a3e1f18ad3c08ebc5ce4c9bed2dce894bc87c46ecf16e0ed551",
    ),
    (
        "OSF · Pezzullo · population",
        "https://osf.io/download/sbq5p/",
        "authors/ifr/calculated_pop_nonelderly.csv",
        "d3161a514b9077e85367a85295084eda139e09671c06b9086c5f0b574d4b9f76",
    ),
    (
        "OSF · Pezzullo · adjustments",
        "https://osf.io/download/646bacb8e2673f26fcee9864/",
        "authors/ifr/Database1.xlsx",
        "af979cbdfc7a493be4270c16e9bb4a3b33857049e0db6255dc8ae209f0bb23dd",
    ),
    (
        "OSF · Axfors · main data",
        "https://osf.io/download/fy9hg/",
        "authors/ifr/ifr-data1.xlsx",
        "0720687b585b0ce7387c7a9635f42ea12c7d5058ae1ebc9fed6ad4590398959f",
    ),
    (
        "OSF · Pezzullo · weighting code",
        "https://osf.io/download/kvbwh/",
        "authors/ifr/1_1.R",
        "9c9c7d41b10e0e1925b68b9046a481135ac4274c01b0cf7a281ca96c63e46326",
    ),
    (
        "OSF · Axfors · denominators",
        "https://osf.io/download/myru3/",
        "authors/ifr/1-ifr-cleaning.R",
        "9b8c3a123933ee54388215744d50c055e0afb219210bb23712047a7d407e82f0",
    ),
]
GROUPS = ["0–59", "0–69", "Older · community", "Older · overall"]


def sources():
    out = []
    for label, url, file, digest in FILES:
        path = ROOT / "data/raw" / file
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected file {path}")
        if not url.startswith("https://"):
            url = "https://pmc-oa-opendata.s3.amazonaws.com/" + url
        out.append(
            {"label": label, "url": url, "file": "data/raw/" + file, "sha256": digest}
        )
    return out


def table(i):
    path = ROOT / "data/raw" / FILES[i][2]
    docx = ROOT / "data/raw" / FILES[i + 2][2]
    report = [
        ["".join(x.itertext()).replace("\xa0", " ") for x in t]
        for t in ET.parse(path).findall(".//tr")
    ]
    with zipfile.ZipFile(docx) as z:
        t = ET.fromstring(z.read("word/document.xml")).findall(".//{*}tbl")[[1, 5][i]]
        supplement = [
            ["".join(f.itertext()) for f in r.findall("{*}tc")]
            for r in t.findall("{*}tr")
        ]
    return report, supplement


def sheet(name, sheet_name):
    book = load_workbook(RAW / name, read_only=True, data_only=True)
    data = book[sheet_name].values
    header = next(data)
    result = [dict(zip(header, r, strict=True)) for r in data]
    book.close()
    return result


def csv_rows(name):
    with (RAW / name).open(encoding="utf-8-sig", newline="") as f:
        return {r["study_id"]: r for r in csv.DictReader(f)}


def pair(value, k):
    return float(re.findall(r"[0-9.]+", value.replace(",", ""))[k])


def records():
    population = csv_rows("calculated_pop_nonelderly.csv")
    tested = csv_rows("number_tested_positive.csv")
    younger = {
        r["first_author_lastname"].strip(): r for r in sheet("Database1.xlsx", "Sheet2")
    }
    older = {
        r["location"].strip(): r
        for r in sheet("ifr-data1.xlsx", "seroprevalence")
        if r["filter_main_analysis"] == "Yes"
    }
    for study in (0, 1):
        report, supplement = table(study)
        for i in range(2, 15) if study else range(1, 32):
            r, t = report[i], supplement[i]
            name = r[0].rstrip("*")
            location, author = name.split(" (", 1)
            country = location.split(", ")[-1]
            assert t[0].rstrip("*") == name
            if study:
                ref = older[location]
                sid = ref["study"]
                n = ref["number_tested"]
                size = int(n) if str(n).isdigit() else None
                lag = float(t[4])
                assert float(t[5]) == pair(r[-1], 0)
            else:
                ref = younger["Pérez-Olmeda" if location == "Spain" else author[:-1]]
                sid = ref["study_id"]
                assert population[sid]["location"] == country
                n = tested.get(sid, {})
                size = next(
                    (
                        int(n["n_tested_" + s])
                        for s in ("60", "65", "70")
                        if n.get("n_tested_" + s, "NA") != "NA"
                    ),
                    None,
                )
                lag = (
                    0
                    if t[3].startswith("NA") or ref["adj_seroreversion"] == "Yes"
                    else max(0, float(t[3]))
                )
            for k in (0, 1):
                group = GROUPS[study * 2 + k]
                pop = int(pair(r[-2], k))
                deaths = int(pair(r[-3], k))
                reported = pair(r[-1], k)
                if study:
                    sero = pair(r[6], 0)
                    without = reported
                    five = reported * 0.95**lag
                else:
                    assert (
                        int(population[sid]["pop_nonelderly_" + ("60", "70")[k]]) == pop
                    )
                    sero = pair(r[4], k)
                    without = pair(t[4], k)
                    five = pair(t[6], k)
                    assert reported == five
                # A separate arithmetic check on the displayed age-band cells.
                # Apply the two study-specific denominator overrides in 1-ifr-cleaning.R.
                infected = pop * sero / 100
                if sid == "S11":
                    infected = float(ref["infected_elderly"]) - (0 if k else 5)
                if sid == "S41":
                    infected += [215447, 455585][k]
                raw = 100 * deaths / infected
                yield {
                    "group": group,
                    "location": name,
                    "country": country,
                    "studyID": sid,
                    "tableRow": i,
                    "deaths": deaths,
                    "population": pop,
                    "seroprevalence": sero,
                    "reported": reported,
                    "raw": round(raw, 8),
                    "estimatedInfections": round(infected, 3),
                    "months": lag,
                    "fromCounts": round(raw * (1 if study else 0.95**lag), 8),
                    "withoutWaning": without,
                    "withFive": round(five, 8),
                    "sampleSize": size,
                    "ageCutoff": r[4] if study else ("<60", "<70")[k],
                }


def main():
    src = sources()
    rows = list(records())
    summary = []
    countries = []
    for i, group in enumerate(GROUPS):
        band = [r for r in rows if r["group"] == group]
        by_country = []
        for country in sorted({r["country"] for r in band}):
            sub = [r for r in band if r["country"] == country]
            for r in sub:
                r["weight"] = (
                    1
                    if len(sub) == 1
                    else r["sampleSize"] / sum(x["sampleSize"] for x in sub)
                )

            def avg(key, sub=sub):
                return round(sum(r[key] * r["weight"] for r in sub), 8)

            by_country.append(
                {
                    "group": group,
                    "country": country,
                    "surveys": len(sub),
                    "ifr": avg("reported"),
                    "withoutWaning": avg("withoutWaning"),
                    "withFive": avg("withFive"),
                    "fromCounts": avg("fromCounts"),
                }
            )
        countries.extend(by_country)

        def med(key, items=by_country):
            return round(statistics.median(r[key] for r in items), 8)

        published = [0.034, 0.095, 2.9, 4.5][i]
        assert round(med("ifr"), 3 if i < 2 else 1) == published
        central = next(s for s in by_country if s["ifr"] == med("ifr"))
        summary.append(
            {
                "group": group,
                "study": ["Pezzullo et al.", "Axfors & Ioannidis"][i // 2],
                "surveys": len(band),
                "countries": len(by_country),
                "published": published,
                "recomputed": med("ifr"),
                "withoutWaning": med("withoutWaning"),
                "withFive": med("withFive"),
                "perMillion": round(published * 10000),
                "fromCounts": med("fromCounts"),
                "medianCountry": central["country"],
            }
        )
    assert len(rows) == 88 and len(countries) == 80
    result = {
        "summary": summary,
        "rows": rows,
        "countries": countries,
        "sources": src,
        "limits": [
            "IFR is the percentage of estimated infections ending in a COVID-19 death. Neither study measures deaths in the weeks after vaccination.",
            "The 31 younger surveys span 29 countries. The 13 older surveys span 11 high-income countries. We weighted multiple surveys within a country by the authors’ sample sizes and gave each country equal weight in the median.",
            "The two younger groups overlap. Older cutoffs vary between 65 and 70 in the primary data. Community residents are included in the overall group. None of these groups is restricted to people without comorbidities.",
            "We reweighted the printed survey IFRs. A separate check uses displayed deaths, population and seroprevalence, with a monthly correction for younger groups where applicable and the authors’ special denominators for Iceland and the USA in older groups. It cannot reproduce every adjustment from individual records.",
            "The younger study uses an additional 5% monthly antibody loss where applicable. The older primary study uses no additional correction. The 5% sensitivity for older groups uses rounded IFRs and elapsed months, so it is approximate.",
            "In France (Carrat) under age 60, 1,306 deaths divided by 47,753,753 × 6.71% gives 0.04076%. Multiplying by 0.95 raised to 3.71 months gives 0.03370%. The supplement reports 0.029%. This difference needs reconciliation with the original analysis and does not establish misconduct.",
        ],
    }
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    )
    print(summary)


if __name__ == "__main__":
    main()
