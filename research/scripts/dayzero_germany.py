"""Reproduce the German COVID-19 death revisions audit from local public snapshots.

Python 3.10+ with lxml and openpyxl. Counts from national weekly surveillance
and the death-certificate statistics are separate series. The Munich paper's
published abstract is archived in the journal's Crossref deposit.
"""

import csv
import json
import re
from datetime import date, timedelta
from pathlib import Path

from lxml import html
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/dayzero"
DEST = ROOT / "data/dayzero/germany.json"
RKI = "https://raw.githubusercontent.com/robert-koch-institut/COVID-19-Todesfaelle_in_Deutschland/"
DE = "https://www.destatis.de/DE/"
STAT = "Federal Statistical Office of Germany · Destatis"
MON = (
    DE
    + "Themen/Gesellschaft-Umwelt/Gesundheit/Todesursachen/Publikationen/Downloads-Todesursachen/statistischer-bericht-monatliche-todesursachenstatistik-5232102.xlsx?__blob=publicationFile&v=46"
)
VINTAGES = {
    "2023-12-30": "b9cc47229597a474d6e462ab59181032a19d8dd6",
    "2024-12-30": "983ddea42230746469474c2b3c93403cc21e7cda",
    "2025-12-30": "825c9937539fcb423c8214c7745a0f3c59a84d80",
    "2026-12-18": "c3c5b6d2049626b9d5364aa02f04eb5aeb286146",
}
RELEASES = {
    "PD21_327_23211": ("2021-07-08", "Provisional causes of death in 2020"),
    "PD21_505_23211": ("2021-11-04", "Underlying causes of death in 2020"),
    "PD21_563_12": ("2021-12-09", "Final underlying and accompanying COVID-19 in 2020"),
    "PD22_544_23211": ("2022-12-16", "Underlying causes of death in 2021"),
    "PD23_441_23211": ("2023-11-15", "Underlying causes of death in 2022"),
}


def ref(key, at):
    return {"id": "de-" + key, "at": at}


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def source(sources, key, extension, url, title, issuer, when):
    file = "de-" + key + "." + extension
    sources.append(
        {
            "id": "de-" + key,
            "file": file,
            "url": url,
            "title": title,
            "issuer": issuer,
            "date": when,
        }
    )
    return RAW / file


def section(
    key,
    title,
    period,
    summary,
    method,
    limitations,
    columns,
    rows,
    refs,
    location="Germany",
):
    return {
        "id": "de-" + key,
        "title": title,
        "period": period,
        "location": location,
        "summary": summary,
        "method": method,
        "limitations": limitations,
        "columns": columns,
        "rows": rows,
        "refs": refs,
    }


def surveillance(sources):
    weeks = [
        (date.fromisocalendar(2020, 11, 1) + timedelta(weeks=i)).strftime("%G-W%V")
        for i in range(147)
    ]
    require(weeks[-1] == "2022-W52", "Wrong ISO window")
    ages = ["00-04", "05-14", "15-34", "35-59", "60-79", "80+"]
    snapshots = []
    refs = []
    for when, sha in VINTAGES.items():
        key = "rki-" + when[:4]
        path = source(
            sources,
            key,
            "csv",
            RKI + sha + "/COVID-19-Todesfaelle_Altersgruppen.csv",
            "National COVID-19 deaths by week and age · " + when,
            "Robert Koch Institute",
            when,
        )
        counts = {}
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for r in csv.DictReader(stream):
                if r["Datum"] in weeks:
                    k = (r["Datum"], r["Altersgruppe"])
                    require(k not in counts, "Duplicate RKI entry")
                    counts[k] = int(r["Todesfaelle"])
        require(
            set(counts) == {(w, g) for w in weeks for g in ages + ["00+"]},
            "Incomplete weeks",
        )
        snapshots.append(counts)
        refs.append(ref(key, "Todesfaelle · 2020-W11 to 2022-W52"))
    guide = source(
        sources,
        "rki-method",
        "md",
        RKI + VINTAGES["2026-12-18"] + "/Readme.md",
        "COVID-19 notifications · date fields and corrections",
        "Robert Koch Institute",
        "2026-12-18",
    )
    require(
        "Kalenderwoche in der die Todesfälle an das RKI übermittelt"
        in guide.read_text(encoding="utf-8"),
        "Check transmission week definition",
    )
    refs.append(ref("rki-method", "Weekly age series · Datum and Todesfaelle"))
    rows = []

    def add(label, period, age):
        values = [sum(d[w, age] for w in period) for d in snapshots]
        rows.append([label, *values, values[-1] - values[0]])

    for year in ["2020", "2021", "2022"]:
        add(year, [w for w in weeks if w.startswith(year)], "00+")
    add("All weeks", weeks, "00+")
    totals = rows[-1][1:-1]
    require(totals == [161349, 161313, 161302, 161299], "Unexpected archived series")
    diff = [snapshots[-1][w, "00+"] - snapshots[0][w, "00+"] for w in weeks]
    down = [v for v in diff if v < 0]
    up = [v for v in diff if v > 0]
    for age in ages:
        add("Age " + age.replace("-", "–"), weeks, age)
    residual = [v - sum(row[i + 1] for row in rows[4:]) for i, v in enumerate(totals)]
    require(residual == [10] * 4, "Age totals changed")
    rows.append(["Age residual", *residual, residual[-1] - residual[0]])
    return section(
        "rki",
        "Did reported COVID-19 deaths change years later?",
        "2020-W11 to 2022-W52 · four December releases",
        f"RKI reported {totals[0]:,} deaths for the same 147 weeks in December 2023 and {totals[-1]:,} in December 2026. A net fall of {totals[0] - totals[-1]} ({100 * (totals[0] - totals[-1]) / totals[0]:.3f}%) combines {len(down)} weekly decreases totalling {-sum(down)} and {len(up)} weekly increase of {sum(up)}.",
        "Sum each ISO transmission week once using the all-age row. The year rows and age rows each describe the same reporting period. The age residual is the all-age total minus the six age bands. It remains unexplained.",
        "Transmission can follow death by weeks. These surveillance revisions give no reasons or certificate histories. They cannot count deaths reassigned to another cause. The comparison starts in late 2023, so earlier revisions are outside this test.",
        [
            "Reporting year or age",
            "Dec 2023",
            "Dec 2024",
            "Dec 2025",
            "Dec 2026",
            "Net change",
        ],
        rows,
        refs,
    )


def reports(sources):
    pubs = {}
    for key, (when, title) in RELEASES.items():
        url = (
            DE
            + "Presse/Pressemitteilungen/"
            + when[:7].replace("-", "/")
            + "/"
            + key
            + ".html"
        )
        path = source(sources, key, "html", url, title, STAT, when)
        pubs[key] = html.parse(str(path), html.HTMLParser(encoding="utf-8"))
    return pubs


def final_data(sources):
    path = source(
        sources,
        "destatis-2026",
        "xlsx",
        MON,
        "Monthly causes of death · final annual tables 2020–25",
        STAT,
        "2026-12-01",
    )
    book = load_workbook(path, read_only=True, data_only=True)
    records = {}
    try:
        require(
            "Cell-Key" in str(list(book["Informationen_zur_Statistik"].values)),
            "Check disclosure control",
        )
        for year in range(2020, 2026):
            ws = book[f"23211-b{2027 - year:02d}"]
            cells = list(ws.iter_rows(max_col=14, values_only=True))
            require(
                f"{year} (endgültiges Ergebnis" in cells[0][0]
                and cells[3][13] == "insgesamt",
                "Check final table",
            )
            record = {}
            for r in cells:
                label = str(r[0])
                code = label.split(":")[0]
                if code not in {"A00-U85", "U07.1", "U07.2", "U12.9"}:
                    continue
                key = ("other_" if "Begleiterkrankung" in label else "") + code
                require(key not in record and type(r[-1]) is int, "Unexpected ICD row")
                record[key] = r[1:]
            require(
                sum(record["A00-U85"][:12]) == record["A00-U85"][-1],
                "All-cause count mismatch",
            )
            records[year] = record
    finally:
        book.close()
    return records


def plain(doc):
    return " ".join(doc.getroot().text_content().split())


def number(s):
    return int("".join(s.split()))


def total(record, other=False, i=-1):
    return sum(
        record[("other_" if other else "") + code][i] for code in ("U07.1", "U07.2")
    )


def published_vs_final(pubs, records):
    rows = []
    refs = []
    for year, key in [
        (2020, "PD21_505_23211"),
        (2021, "PD22_544_23211"),
        (2022, "PD23_441_23211"),
    ]:
        t = plain(pubs[key])
        m = re.search(
            r"Grundleiden setzt sich zusammen aus (\d+ \d{3}) Fällen,.*?ICD-U07\.1\), und aus ([\d ]+) nicht durch Labortest",
            t,
        )
        require(m, f"No comparable counts for {year}")
        lab, suspect = map(number, m.groups())
        first = lab + suspect
        require(f"{first:,}".replace(",", " ") in t, "Annual total mismatch")
        if year == 2021:
            require("73 215 COVID-19-Todesfälle" in t, "Check RKI comparison")
        later = total(records[year])
        rows.append(
            [str(year), RELEASES[key][0], lab, suspect, first, later, later - first]
        )
        refs.append(ref(key, "Annual total and method note · U07.1 and U07.2"))
    refs.append(ref("destatis-2026", "23211-b07 · N38:N39, b06 and b05 · N39:N40"))
    require(all(r[-1] == 0 for r in rows), "Review discrepancies in annual totals")
    return section(
        "final",
        "Did the final German certificate totals change?",
        "Deaths in 2020–22 · original final releases vs December 2026",
        "All three national underlying-cause totals match their later republication. Destatis separately cites 73,215 RKI surveillance deaths for 2021 alongside 71,331 death certificates with COVID-19 as the underlying cause. These are different definitions.",
        "Add lab-confirmed U07.1 and clinically identified U07.2 deaths in each original annual release. Repeat with the final annual columns in the December 2026 workbook. Destatis uses the death certificate to select one underlying cause under WHO rules.",
        "The later tables retain the original final reference dates. This checks republication, without independently recoding records. Equal totals can hide offsetting changes. No certificate version histories were supplied.",
        [
            "Death year",
            "First final release",
            "Lab confirmed",
            "Clinical",
            "Original sum",
            "2026 sum",
            "Change",
        ],
        rows,
        refs,
    )


def provisional(pubs, record):
    key = "PD21_327_23211"
    t = plain(pubs[key])
    codes = {}
    for tr in pubs[key].xpath("//tr"):
        cells = [" ".join(z.text_content().split()) for z in tr]
        if cells[0] == "Prozentsatz der verarbeiteten Daten":
            coverage = [float(v.replace(",", ".")) for v in cells[1:]]
        if len(cells) == 16 and cells[1] in ("U07.1", "U07.2", "A00-Y98"):
            name = ("other_" if "Begleiterkrankung" in cells[2] else "") + cells[1]
            codes[name] = [number(x) if x else None for x in cells[3:]]
    require(
        "drei Bundesländer" in t and coverage[-1] == 91.83,
        "Review provisional coverage",
    )
    require(
        (total(codes), total(codes, True)) == (30136, 6155), "First provisional counts"
    )
    require(
        "39 758 Menschen an COVID-19 als Grundleiden und 8 102 Menschen mit COVID-19 als Begleiterkrankung"
        in plain(pubs["PD21_563_12"]),
        "Final certificate counts",
    )
    rows = []
    for i, month in enumerate(
        ["Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Year"],
        2,
    ):
        a, b = total(codes, i=i), total(record, i=i)
        rows.append(
            [
                month,
                coverage[i],
                a,
                b,
                b - a,
                total(codes, True, i),
                total(record, True, i),
            ]
        )
    require(
        rows[-1][2:] == [30136, 39758, 9622, 6155, 8102], "Annual comparison mismatch"
    )
    return section(
        "provisional",
        "What happened between provisional and final coding?",
        "Deaths in 2020 · 8 July vs 9 December 2021",
        "The provisional count rose by 9,622 when finalised. November and December alone gained 9,287 underlying COVID-19 deaths. May through August each fell. The provisional annual file covered 905,075 deaths across all causes, compared with 985,572 when complete.",
        "Compare U07.1 plus U07.2 in both releases by month of death. Coverage is the provisional share processed across all causes. The final count of 8,102 accompanying cases describes certificates on which a different cause was selected as underlying.",
        "Three states initially lacked secondary COVID-19 reporting. Late submissions and coding changes cannot be separated. January and February have non-numeric entries and are omitted from monthly comparisons. The annual line uses all published annual totals.",
        [
            "2020",
            "Processed %",
            "Initial underlying",
            "Final underlying",
            "Change",
            "Initial secondary",
            "Final secondary",
        ],
        rows,
        [
            ref(
                key,
                "Opening, coverage note and table · U07.1, U07.2 and processing percentages",
            ),
            ref("PD21_563_12", "Final COVID-19 figures for 2020"),
            ref("destatis-2026", "23211-b07 · B5:N5, B38:N39, B42:N43"),
        ],
    )


def causes(records):
    rows = []
    for year, record in records.items():
        total_deaths = record["A00-U85"][-1]
        rows.append(
            [
                str(year),
                total_deaths,
                total(record),
                round(100 * total(record) / total_deaths, 2),
                total(record, True),
                record.get("U12.9", [None])[-1],
            ]
        )
    require(
        sum(records[2025]["U07.1"][:12]) == 4532 and records[2025]["U07.1"][-1] == 4534,
        "Inspect 2025 cell-key effect",
    )
    return section(
        "causes",
        "Which cause was recorded on death certificates?",
        "Deaths in 2020–25 · final annual totals",
        "In 2022, Germany listed COVID-19 as the underlying cause in 52,357 deaths. Another 21,375 secondary U07 code entries appear in the accompanying-condition rows. Those entries are not evidence of deaths later reclassified.",
        "Use the annual column. Combine U07.1 and U07.2 separately in the underlying and secondary rows. Exclude post-COVID U09.9 and inflammatory syndrome U10.9. U12.9 is the separate external-cause code for an adverse effect of a COVID-19 vaccine. Blanks mean no separate figure in this table.",
        "These counts have no vaccination denominators. U12.9 cannot measure overall mortality after vaccination. Cause recoding alone leaves all-cause deaths unchanged. Disclosure controls can alter small counts. For example, 2025 underlying U07.1 monthly counts sum to 4,532 versus 4,534 in the annual column.",
        [
            "Death year",
            "All deaths",
            "Underlying COVID",
            "% of deaths",
            "Secondary U07",
            "U12.9",
        ],
        rows,
        [
            ref(
                "destatis-2026",
                "23211-b02 to b07 · N5 and U07 rows, b03 to b06 · N35, method note 6",
            )
        ],
    )


def munich(sources):
    doi = "10.1007/s00194-026-00828-1"
    path = source(
        sources,
        "munich",
        "json",
        "https://link.springer.com/article/" + doi,
        "Death certificates and autopsies in Munich · Crossref abstract",
        "Gleich et al. · Rechtsmedizin",
        "2026-05-08",
    )
    # Crossref deposit from https://api.crossref.org/works/10.1007/s00194-026-00828-1
    m = json.loads(path.read_text(encoding="utf-8"))["message"]
    require(m["DOI"] == doi, "Unexpected Munich article")
    abstract = " ".join(m["abstract"].split())

    def extract(regex):
        hit = re.search(regex, abstract)
        require(hit, "Missing autopsy number")
        return int(hit[1].replace(".", ""))

    all_deaths = extract(r"verstarben ([\d.]+) Personen")
    mentions = extract(r"davon waren (\d+)")
    n = extract(r"wurden (\d+) \(")
    original = extract(r"vor Obduktion war COVID-19 bei (\d+)")
    reviewed = extract(r"Bei (\d+) Obduktionen")
    sole = extract(r"jedoch nur bei (\d+)")
    # The abstract gives the margins. The full article's Results, Table 3
    # and accompanying paragraphs divide the other 50 into 39 and 11.
    other, unclear = 39, 11
    require(
        (all_deaths, mentions, n) == (48125, 3502, 182)
        and reviewed + other + unclear == n,
        "Unexpected autopsy counts",
    )

    def row(label, count):
        return [label, count, round(100 * count / n, 1)]

    return section(
        "munich",
        "Did autopsy change the clinical assessment?",
        "17 Mar 2020 – 31 May 2023 · published May 2026",
        f"Of {all_deaths:,} deaths screened, {mentions:,} certificates mentioned COVID-19 and {n} of those cases underwent autopsy. The number assessed as caused by COVID-19 fell from {original} to {reviewed} in this selected group. One case initially attributed to COVID-19 was linked to mitral valve endocarditis at autopsy.",
        "Compare the same 182 cases before and after autopsy. The last four rows partition the autopsy conclusions. The archived publisher abstract provides totals. The split between other and unresolved causes and the endocarditis example were read in the linked article.",
        "Only 5.2% of the COVID-associated deaths underwent autopsy. Six fewer causal assessments is a net difference. These data cannot identify how many national certificates changed years later. Publication in 2026 does not date a coding change.",
        ["Assessment", "Cases", "% of 182"],
        [
            row("Initial · COVID causal", original),
            row("Autopsy · COVID causal", reviewed),
            row("Autopsy · COVID alone", sole),
            row("Autopsy · joint cause", reviewed - sole),
            row("Autopsy · other cause", other),
            row("Autopsy · unresolved", unclear),
        ],
        [ref("munich", "Results, Tables 2–3 and Discussion · autopsy findings")],
        "Munich, Germany",
    )


def main():
    sources = []
    first = surveillance(sources)
    pubs = reports(sources)
    data = final_data(sources)
    sections = [
        first,
        published_vs_final(pubs, data),
        provisional(pubs, data[2020]),
        causes(data),
        munich(sources),
    ]
    require(
        all(len(s["columns"]) == len(r) for s in sections for r in s["rows"]),
        "Column mismatch",
    )
    require(
        {s["id"] for s in sources}
        == {ref["id"] for s in sections for ref in s["refs"]},
        "Missing sources",
    )
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(
        json.dumps(
            {"sources": sources, "sections": sections}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        len(sources),
        "sources,",
        len(sections),
        "sections,",
        sum(len(s["rows"]) for s in sections),
        "rows",
    )


if __name__ == "__main__":
    main()
