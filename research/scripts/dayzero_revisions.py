"""Reproduce the revision audit from frozen official extracts and a validation study.
Python 3.10+ and Poppler pdftotext. No remote requests or person-level data.
"""

import csv
import io
import json
import re
import subprocess
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/dayzero"
OUT = ROOT / "data/dayzero/revisions.json"
CA = "https://www150.statcan.gc.ca/n1/"
MA = "https://www.mass.gov/"
sources = []
sections = []


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def source(key, ext, url, title, issuer, when):
    file = f"rev-{key}.{ext}"
    sources.append(
        {
            "id": "rev-" + key,
            "file": file,
            "url": url,
            "title": title,
            "issuer": issuer,
            "date": when,
        }
    )
    return RAW / file


def html(path):
    return " ".join(
        unescape(re.sub("<[^>]*>", " ", path.read_text(encoding="utf-8"))).split()
    )


def pdf(path):
    return subprocess.check_output(
        ["pdftotext", "-layout", str(path), "-"], text=True
    ).replace("\xad", "")


def numbers(pattern, string):
    m = re.search(pattern, string)
    check(m, f"Missing source row: {pattern}")
    return [int(i.replace(",", "")) for i in m.groups()]


def add(
    key, title, location, period, summary, method, limitations, columns, rows, refs
):
    check(all(len(r) == len(columns) for r in rows), "Nonrectangular data")
    sections.append(
        {
            "id": "rev-" + key,
            "title": title,
            "location": location,
            "period": period,
            "summary": summary,
            "method": method,
            "limitations": limitations,
            "columns": columns,
            "rows": rows,
            "refs": [{"id": "rev-" + k, "at": v} for k, v in refs],
        }
    )


def canada():
    def ca(key, path, title, when):
        return html(
            source(
                "ca-" + key,
                "html",
                CA + "daily-quotidien/" + path + "-eng.htm",
                title,
                "Statistics Canada",
                when,
            )
        )

    first = ca("2022", "220124/dq220124a", "Deaths, 2020", "2022-01-24")
    table = ca("2023", "231127/t001b", "Leading causes of death, 2019–22", "2023-11-27")
    method = ca("method-2023", "231127/dq231127b", "Deaths, 2022", "2023-11-27")
    check(
        all(
            "deaths having occurred in Yukon" in t and "underlying cause" in t
            for t in (first, method)
        ),
        "Check coverage",
    )
    all20, cov20 = numbers(
        r"There were ([\d,]+) deaths in Canada in 2020,.*?loss of ([\d,]+) Canadian lives attributed",
        first,
    )
    all_counts = numbers(
        r"Total, all causes of death [\d,]+ ([\d,]+) ([\d,]+) ([\d,]+)", table
    )
    covid = numbers(r"COVID-19 \.\.\. ([\d,]+) ([\d,]+) ([\d,]+)", table)
    daily = ca("2024", "241204/dq241204a", "Deaths, 2023", "2024-12-04")
    tab23 = ca("2025", "250305/t001a", "Leading causes of death in 2023", "2025-03-05")
    [all23] = numbers(r"There were ([\d,]+) total deaths in Canada in 2023", daily)
    [cov23] = numbers(r"COVID-19 \[U07.1, U07.2, U10.9\] 6 ([\d,]+)", tab23)
    note = ca(
        "method-2026",
        "260113/dq260113b",
        "Deaths, 2024 · revisions to 2016–23",
        "2026-01-13",
    )
    check(
        "Revised data covering the years 2016 to 2023" in note
        and "uncertainty surrounding death counts corresponding to residents of Yukon"
        in note,
        "Revision statement",
    )
    archive = source(
        "ca-2026",
        "zip",
        CA + "tbl/csv/13100933-eng.zip",
        "Table 13-10-0933-01 · leading causes by province",
        "Statistics Canada",
        "2026-01-13",
    )
    latest = {}
    with ZipFile(archive) as z:
        check(
            z.getinfo("13100933.csv").date_time[:3] == (2026, 1, 13),
            "Wrong Canadian vintage",
        )
        causes = [
            "COVID-19 [U07.1, U07.2, U10.9]",
            "Total, all causes of death [A00-Y89]",
        ]
        with z.open("13100933.csv") as buf:
            for row in csv.DictReader(io.TextIOWrapper(buf, encoding="utf-8-sig")):
                yr = int(row["REF_DATE"])
                geo = row["GEO"].split(",")[0]
                cause = row["Leading causes of death (ICD-10)"]
                if (
                    2020 <= yr <= 2023
                    and geo in ["Canada", "Yukon"]
                    and row["Sex"] == "Both sexes"
                    and row["Characteristics"] == "Number of deaths"
                    and cause in causes
                ):
                    key = (yr, geo, causes.index(cause))
                    check(
                        key not in latest and row["SCALAR_FACTOR"] == "units",
                        "Duplicate or scaled count",
                    )
                    latest[key] = int(row["VALUE"])
    check(len(latest) == 16, "Missing Canadian counts")
    rows = []
    releases = (
        [(2020, "Jan 2022", cov20, all20)]
        + [
            (yr, "Nov 2023", c, a)
            for yr, c, a in zip(range(2020, 2023), covid, all_counts, strict=True)
        ]
        + [(2023, "2024–25", cov23, all23)]
    )
    for yr, vintage, c, a in releases:
        nc, na = (latest[yr, "Canada", k] for k in range(2))
        rows.append([str(yr), vintage, c, nc, nc - c, a, na])
    delta = rows[0][4]
    check(delta == -352 and rows[0][6] - all20 == 1619, "Canadian 2020 contrasts")
    sensitivity = [
        latest[yr, "Canada", 0] - latest[yr, "Yukon", 0] - old
        for yr, _, old, _ in releases[1:4]
    ]
    add(
        "canada",
        "Underlying cause across releases",
        "Canada",
        "2020–23 deaths · releases to January 2026",
        f"Canada’s 2020 COVID-19 death count fell by {-delta} ({-100 * delta / cov20:.2f}%) from January 2022 to January 2026 as the all-cause total rose by 1,619. The 2021–23 COVID-19 totals rose from the earlier releases shown.",
        "Compare national counts by year of death. Each row uses the same January 2026 endpoint. The two 2020 rows overlap. The earlier 2021 count was already a revision. For 2023, the earlier all-cause total was published in December 2024 and the COVID-19 count in March 2025.",
        f"Net revisions include coverage and reporting changes. They cannot identify individual recodings or vaccination status. Earlier 2020–22 releases lacked Yukon deaths. Removing Yukon residents from the later series for sensitivity leaves 2020–22 differences versus November 2023 of {sensitivity[0]:+d}, {sensitivity[1]:+d} and {sensitivity[2]:+d}. Residence and place of death may differ. Nova Scotia had missing records in 2023.",
        [
            "Death year",
            "Earlier release",
            "COVID earlier",
            "COVID Jan 2026",
            "COVID change",
            "All earlier",
            "All Jan 2026",
        ],
        rows,
        [
            ("ca-2022", "Opening paragraph and note"),
            ("ca-2023", "Table 1 · total and COVID-19"),
            ("ca-method-2023", "Note to readers"),
            ("ca-2024", "Opening paragraph and Nova Scotia note"),
            ("ca-2025", "Table 1 · rank 6"),
            ("ca-method-2026", "Note to readers · revisions and Yukon"),
            ("ca-2026", "13100933.csv · both sexes, Canada and Yukon, counts only"),
        ],
    )


def minnesota():
    path = source(
        "mn",
        "pdf",
        "https://wwwnc.cdc.gov/eid/article/30/7/pdfs/23-1522-combined.pdf",
        "COVID-19 death determination methods, Minnesota, USA, 2020–2022 · article and appendix",
        "Fess et al. · Emerging Infectious Diseases",
        "2024",
    )
    text = pdf(path)
    main = text.split("Table 1. Patient demographic")[1].split("Median onset date")[0]
    app1 = text.split("Appendix Table 1. Death certificate")[1].split(
        "Appendix Table 2. Death certificate"
    )[0]
    app2 = text.split("Appendix Table 2. Death certificate")[1].split("Race/Ethnicity")[
        0
    ]

    def extract(table, label, n=3):
        return numbers(
            label + r"\s+" + r"\s+".join([r"([\d,]+) \([\d.]+\)"] * n), table
        )

    def derive(label, total, both, only_state, only_cert):
        check(total == both + only_state + only_cert, "Invalid Minnesota union")
        return [
            label,
            total,
            both + only_cert,
            only_cert,
            only_state,
            both + only_state,
            only_state - only_cert,
        ]

    rows = [derive("All", 14004, 13108, 483, 413)]
    check(
        "13,108 413 13,521" in " ".join(text.split())
        and "13,591 413 14,004" in " ".join(text.split()),
        "Minnesota Table 3",
    )
    # Age rows published with direction in Appendix Table 2. Other margins
    # recover the directions by intersecting the same totals from two tables.
    for age in ["0–17", "18–49", "50–59", "60–69", "70–79", "80+"]:
        label = re.escape(age).replace("–", r"\s*–\s*")
        rows.append(derive(age, *extract(app2, label, 4)))
    for label, a, b in [
        ("Male", "M", "M"),
        ("Female", "F", "F"),
        ("No reported conditions", "No", "No underlying conditions present"),
        ("Reported conditions", "Yes", "Underlying conditions present"),
        ("Unknown history", "Unknown", "Unknown if underlying conditions present"),
    ]:
        if label in ["Male", "Female"]:
            t, confirmed, excluded = extract(main, a)
            n, both, disagree = extract(app1, b)
        else:
            t, confirmed, excluded = extract(
                main.split("Underlying conditions status")[1], a
            )
            n, both, disagree = extract(app1.split(b)[1], "Yes")
        check(
            t == n == both + disagree and confirmed >= both,
            "Minnesota marginal agreement",
        )
        rows.append(derive(label, t, both, confirmed - both, excluded))
    for subset in [rows[1:7], rows[7:9], rows[9:]]:
        check(
            [sum(r[k] for r in subset) for k in range(1, 7)] == rows[0][1:],
            "Minnesota strata",
        )
    check(rows[9][1:] == [192, 191, 4, 1, 188, -3], "No underlying conditions")
    add(
        "minnesota",
        "Certificate mentions versus state review",
        "Minnesota, US",
        "19 Mar 2020 – 31 Dec 2022",
        "Of 192 candidates with no reported underlying conditions, 187 met both definitions, four had a certificate mention only and one met the state definition only. Across all ages and histories, 413 certificate mentions were ruled out and 483 deaths were identified without a mention.",
        "Candidates met either definition. The state used laboratory results and certificates, supplemented where needed by clinical or autopsy evidence. A mention includes primary or contributory COVID-19. Subtract cases meeting both criteria from the state count to recover state-only cases. Net change is state count minus certificate count.",
        "These are linked classification differences. They do not prove later amendments to the original certificates. The state used the certificate as one input. Age, sex and condition rows are separate breakdowns of the same deaths. Neither vaccine status nor the population at risk is supplied here.",
        [
            "Group",
            "Reviewed",
            "Mention",
            "Mention only",
            "State only",
            "State count",
            "Net change",
        ],
        rows,
        [
            (
                "mn",
                "Tables 1 and 3, pp. 1355 and 1357 · Appendix Tables 1–2 and case definitions",
            )
        ],
    )


def ma_sheet(z, num, name, headers):
    sheets = ET.fromstring(z.read("xl/workbook.xml")).findall(".//{*}sheet")
    check(sheets[num - 1].get("name") == name, "Workbook sheet order")
    cells = ET.fromstring(z.read(f"xl/worksheets/sheet{num}.xml")).findall(".//{*}row")
    strings = [
        "".join(t.text or "" for t in s.iterfind(".//{*}t"))
        for s in ET.fromstring(z.read("xl/sharedStrings.xml"))
    ]

    def record(r):
        return {c.get("r")[0]: c.findtext("{*}v") for c in r.findall("{*}c")}

    head = record(cells[0])
    check([strings[int(head[k])] for k in "ABCDE"] == headers, "Workbook column order")
    for r in cells[1:]:
        rec = record(r)
        yield (date(1899, 12, 30) + timedelta(days=int(rec["A"])), rec)


def massachusetts():
    note = html(
        source(
            "ma",
            "html",
            MA + "info-details/archive-of-covid-19-cases-in-massachusetts-2022-2023",
            "Archive of COVID-19 cases · March 2022 change",
            "Massachusetts Department of Public Health",
            "2022",
        )
    )
    [announced] = numbers(
        r"The new definition decreased the total number of deaths reported by ([\d,]+)",
        note,
    )
    histories = []
    reports = []
    for day in [11, 14]:
        path = source(
            f"ma-{day}",
            "xlsx",
            MA + f"doc/covid-19-raw-data-march-{day}-2022/download",
            f"COVID-19 raw data · {day} March 2022",
            "Massachusetts Department of Public Health",
            f"2022-03-{day}",
        )
        with ZipFile(path) as z:
            deaths = {}
            running = 0
            for d, r in ma_sheet(
                z,
                12,
                "DateofDeath",
                [
                    "Date of Death",
                    "Confirmed Deaths",
                    "Confirmed Total",
                    "Probable Deaths",
                    "Probable Total",
                ],
            ):
                check(d not in deaths, "Duplicate date of death")
                deaths[d] = int(r["B"]) + int(r["D"])
                running += deaths[d]
                check(
                    running == int(r["C"]) + int(r["E"]), "MA cumulative death counts"
                )
            histories.append(deaths)
            d, r = list(
                ma_sheet(
                    z,
                    13,
                    "DeathsReported (Report Date)",
                    [
                        "Date",
                        "DeathsConfTotal",
                        "DeathsConfNew",
                        "DeathsProbTotal",
                        "DeathsProbNew",
                    ],
                )
            )[-1]
            check(d == date(2022, 3, day), "MA snapshot date")
            reports.append(int(r["B"]) + int(r["D"]))
    a, b = histories
    common = a.keys() & b.keys()
    check(
        common == a.keys()
        and min(common) == date(2020, 3, 10)
        and max(common) == date(2022, 3, 10)
        and len(common) == 731,
        "MA common dates",
    )

    def line(label, x, y):
        return [label, x, y, y - x, round(100 * (y - x) / x, 2)]

    rows = []
    for yr in [2020, 2021, 2022]:
        days = [d for d in common if d.year == yr]
        rows.append(
            line(
                {2020: "2020 from 10 Mar", 2021: "2021", 2022: "2022 to 10 Mar"}[yr],
                *(sum(h[d] for d in days) for h in histories),
            )
        )
    rows.append(line("Common dates", *(sum(h[d] for d in common) for h in histories)))
    rows.append(line("Report totals", *reports))
    check(
        rows[-1][3] == -announced and rows[-2][3] == -3764,
        "Massachusetts release differences",
    )
    add(
        "massachusetts",
        "Counting rule changed retrospectively",
        "Massachusetts, US",
        "11 and 14 Mar 2022 releases",
        "Reported COVID-associated deaths fell by 3,770. Recounting confirmed plus probable deaths over the same 731 dates of death yields a decrease of 3,764.",
        "Sum daily counts in both workbooks over 10 March 2020 to 10 March 2022 inclusive. Compare those sums with the separate cumulative totals by report date. Each percentage uses the earlier count.",
        "The health department changed its surveillance definition. These are net differences that may include ordinary reporting updates. No certificate transition or all-cause deletion can be inferred. The final two rows use different clocks and overlap.",
        ["Series", "11 Mar", "14 Mar", "Change", "Change (%)"],
        rows,
        [
            ("ma", "March 2022 · surveillance change notice"),
            ("ma-11", "DateofDeath cols B and D · DeathsReported row 565"),
            ("ma-14", "DateofDeath cols B and D · DeathsReported row 566"),
        ],
    )


def new_zealand():
    path = source(
        "nz",
        "pdf",
        "https://www.health.govt.nz/system/files/2023-03/h2023019972_response.pdf",
        "Official information response H2023019972 · timing and attribution",
        "New Zealand Ministry of Health",
        "2023-03-09",
    )
    text = " ".join(pdf(path).split())
    check(
        "4010 in the table above" in text
        and "28 days of a positive test" in text
        and "removed from this total" in text,
        "NZ table provenance",
    )
    # The page 2 table is an embedded image. Transcribe the four mutually
    # exclusive rows and verify both margins against its printed totals.
    rows = [
        ["Underlying", 1575, 36, 1611],
        ["Contributory", 907, 30, 937],
        ["Unrelated", 969, 0, 969],
        ["Not yet coded", 471, 22, 493],
    ]
    check(all(a + b == total for _, a, b, total in rows), "NZ time margins")
    check(
        [sum(r[k] for r in rows) for k in (1, 2, 3)] == [3922, 88, 4010],
        "NZ coding margins",
    )
    check(
        [sum(r[k] for r in rows[:2]) for k in (1, 2, 3)] == [2482, 66, 2548],
        "NZ attribution margins",
    )
    rows.append(["All announced", 3922, 88, 4010])
    add(
        "new-zealand",
        "Positive test versus coded cause",
        "New Zealand",
        "March 2023 snapshot",
        f"Of 3,922 deaths within 28 days of a positive test, 969 ({100 * 969 / 3922:.1f}%) were coded unrelated and 471 were awaiting coding. Another 66 deaths outside 28 days had COVID-19 as an underlying or contributory cause.",
        "The ministry distinguished announced deaths among people with COVID-19 from deaths attributed to COVID-19. Its 2021 reporting focused on positive tests. Attribution reporting began in 2022. Counts were transcribed from the embedded table and checked against both sets of totals.",
        "A snapshot cannot show how many certificates were amended. Beyond 28 days, the ministry removed unrelated deaths from the announced total. Zero in that cell reflects this reporting rule. No complete revision timeline is provided.",
        ["Coding", "Within 28 days", "After 28 days", "Total"],
        rows,
        [("nz", "Pages 1–2 · Deaths with COVID-19 and removal rule")],
    )


if __name__ == "__main__":
    canada()
    minnesota()
    massachusetts()
    new_zealand()
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(
            {"sources": sources, "sections": sections}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
