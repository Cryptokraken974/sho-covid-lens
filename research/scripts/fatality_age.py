"""Rebuild infection fatality evidence from archived PDFs, HTML and Ward's workbook.
Requires Poppler, lxml and openpyxl. This never imputes a suppressed count.
"""

import json
import re
import subprocess
from pathlib import Path

import openpyxl
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/fatality"
OUT = ROOT / "data/fatality"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"
UK = "https://www.gov.uk/government/statistics/winter-coronavirus-covid-19-infection-study-estimates-of-epidemiological-characteristics-england-and-scotland-2023-to-2024/winter-coronavirus-covid-19-infection-study-estimates-of-infection-hospitalisation-and-fatality-risk-30-may-2024"
sources = []
series = []
findings = []


def source(key, issuer, date, title, pmc, ext="pdf", url=None):
    name = "age-" + key + "." + ext
    sources.append(
        {
            "id": "age-" + key,
            "issuer": issuer,
            "date": date,
            "title": title,
            "file": name,
            "url": url or S3 + pmc + "/" + pmc + ".pdf",
        }
    )
    return RAW / name


def ref(key, at, page=None):
    return {"id": "age-" + key, "at": at, **({"page": page} if page else {})}


def pdf(path):
    return subprocess.check_output(
        ["pdftotext", "-layout", path, "-"], stderr=subprocess.PIPE, text=True
    ).split("\f")


def record(
    age,
    value,
    at,
    low=None,
    high=None,
    base=None,
    deaths=None,
    sex="Both",
    condition="All",
    note="",
    **extra,
):
    return dict(
        age=age,
        sex=sex,
        condition=condition,
        value=value,
        low=low,
        high=high,
        base=base,
        deaths=deaths,
        at=at,
        note=note,
        **extra,
    )


def add(
    key,
    title,
    study,
    country,
    period,
    population,
    numerator,
    denominator,
    method,
    limitations,
    refs,
    rows,
    measure="IFR",
    interval="95% CI",
):
    series.append(
        {
            "id": "age-" + key,
            "title": title,
            "study": study,
            "country": country,
            "period": period,
            "population": population,
            "numerator": numerator,
            "denominator": denominator,
            "method": method,
            "limitations": limitations,
            "refs": refs,
            "rows": rows,
            "measure": measure,
            "interval": interval,
            "unit": "%",
        }
    )


def global_age():
    path = source(
        "global",
        "COVID-19 Forecasting Team · The Lancet",
        "2022-04-14",
        "Variation in the COVID-19 infection–fatality ratio by age, time, and geography during the pre-vaccine era · corrected edition",
        "PMC8871594.1",
    )
    rows = []
    for age, v, l, h in re.findall(
        r"(\d+) years?\s+([\d·]+)%\s+\(([\d·]+)–([\d·]+)\)", pdf(path)[7]
    ):
        point, lo, hi = [float(t.replace("·", ".")) for t in (v, l, h)]
        rows.append(record(age, point, "Table 1 · age " + age, lo, hi))
    rows.sort(key=lambda r: int(r["age"]))
    assert [int(r["age"]) for r in rows] == list(range(1, 101))
    assert [r["value"] for r in rows if r["age"] in ["7", "30", "60", "90"]] == [
        0.0023,
        0.0573,
        1.0035,
        20.3292,
    ]
    add(
        "global",
        "Before vaccination · single years of age",
        "COVID-19 Forecasting Team 2022",
        "Multiple countries",
        "15 Apr 2020 – 1 Jan 2021",
        "Modelled age pattern, ages 1–100. Age-specific data stop before local vaccine rollout.",
        "Estimated deaths attributable directly to COVID-19, including adjustments for incomplete reporting.",
        "Infections estimated from antibody surveys, including undiagnosed infections.",
        "Non-linear model using 3,012 age-specific observations from 718 surveys. The analysis accounts for antibody test performance and waning.",
        "Each year is a smoothed model estimate across settings. Evidence is thinner at the extremes. This curve does not isolate pre-existing conditions or reflect current immunity.",
        [
            ref("global", "Table 1 · age-specific estimates", 8),
            ref("global", "Methods and summary", 2),
        ],
        rows,
        interval="95% uncertainty interval",
    )


def england():
    source(
        "england",
        "Ward et al. · Nature Communications",
        "2024-05-31",
        "The real-time infection hospitalisation and fatality risk across the COVID-19 pandemic in England",
        "PMC11143367.1",
    )
    path = source(
        "ward",
        "Ward et al. · Nature Communications",
        "2024-05-31",
        "Source data · time series by age and national estimates",
        "",
        ext="xlsx",
        url=S3 + "PMC11143367.1/41467_2024_47199_MOESM4_ESM.xlsx",
    )
    book = openpyxl.load_workbook(path, read_only=True)
    data = []
    for sheet in ["IFR_National", "IFR_facet_ages"]:
        for idx, (mid, cat, low, high, v) in enumerate(book[sheet].values, 1):
            if idx == 1:
                continue
            if sheet == "IFR_National" and cat != "combined":
                continue
            age = cat.replace("-", "–") if cat != "combined" else "National"
            data.append(
                record(
                    age,
                    round(v * 100, 12),
                    f"{sheet} · row {idx}",
                    round(low * 100, 12),
                    round(high * 100, 12),
                    date=mid.date().isoformat(),
                )
            )
    book.close()
    data.sort(
        key=lambda r: (
            r["date"],
            r["age"] != "National",
            int(r["age"].split("–")[0].rstrip("+")) if r["age"] != "National" else 0,
        )
    )
    assert len(data) == 267
    assert max(r["value"] for r in data if r["age"] == "National") == 0.9729035
    assert max(r["value"] for r in data if r["age"] == "75+") == 16.94575
    add(
        "ward",
        "England · change over time",
        "Ward et al. 2024",
        "England",
        "Aug 2020 – Feb 2023 · observation midpoints",
        "National series and six published age bands beginning at 6. The main comparison uses shared dates starting November 2020.",
        "All recorded deaths within 60 days of a positive RT-PCR test.",
        "Estimated infections from repeated community surveys.",
        "Combines ONS and REACT surveys until March 2022, then ONS. Links infections to later deaths using delay distributions. Converted source proportions to percent.",
        "The 60-day rule can include incidental deaths and miss untested infections ending in death. Survey participation, variant, immunity, testing and care changed. The time trend cannot isolate any one factor.",
        [
            ref("ward", "IFR_National · combined and IFR_facet_ages"),
            ref("england", "Table 3 · highest, lowest and latest", 6),
            ref("england", "Mortality data and definition", 9),
        ],
        data,
        interval="95% credible interval",
    )
    path = source(
        "winter",
        "UK Health Security Agency",
        "2024-05-30",
        "Winter Coronavirus Infection Study · infection hospitalisation and fatality risk",
        "",
        ext="html",
        url=UK,
    )
    doc = html.parse(str(path))
    table = doc.xpath("//table")[1]
    rows = []
    for tr in table.xpath(".//tr")[1:]:
        cells = [" ".join(x.text_content().split()) for x in tr.xpath("./td|./th")]
        age = (
            cells[1]
            .replace(" years and over", "+")
            .replace(" years", "")
            .replace(" to ", "–")
        )
        val, lo, hi = map(float, re.findall(r"(\d+\.\d+)%", cells[2]))
        rows.append(record(age, val, "Table 2 · " + age, lo, hi))
    assert len(rows) == 7 and rows[0]["value"] == 0.0000153
    para = next(
        " ".join(t.text_content().split())
        for t in doc.xpath("//p")
        if "estimated IFR for England" in t.text_content()
    )
    val, lo, hi = map(float, re.findall(r"(\d+\.\d+)%", para))
    rows.insert(0, record("3+", val, "National IFR above Table 2", lo, hi))
    add(
        "winter",
        "England · winter 2023–24",
        "UKHSA 2024",
        "England",
        "14 Nov 2023 – 3 Mar 2024",
        "Participants aged 3 years and over. No estimates for younger children.",
        "COVID-19 listed as a cause on a death certificate OR death within 43 days of a positive test.",
        "Modelled infections from community surveillance including infections missed by routine testing.",
        "Weighted for age, geography and sex. Infection incidence and infection-to-death delays feed a Bayesian model.",
        "The youngest estimate is very uncertain. This definition can include unrelated deaths. The survey, age bands and outcome definition differ from Ward et al. Do not join the curves.",
        [
            ref(
                "winter",
                "Infection fatality risk · national estimate, definition and Table 2",
            )
        ],
        rows,
        interval="95% credible interval",
    )


def children():
    path = source(
        "children",
        "Bertran et al. · PLOS Medicine",
        "2022-11-08",
        "COVID-19 deaths in children and young people in England, March 2020 to December 2021",
        "PMC9642873.1",
    )
    pages = pdf(path)
    ages = ["<1", "1–4", "5–11", "12–15", "16–19", "0–19"]
    rates = [[], [], []]
    age_rows = [
        l
        for l in pages[11].splitlines()
        if l.count("/") >= 4 and re.search(r"\d+\s*/\s*[\d,]+", l)
    ][:6]
    assert len(age_rows) == 6
    for age, line in zip(ages, age_rows, strict=True):
        counts = [
            (int(d), int(b.replace(",", "")))
            for d, b in re.findall(r"(\d+)/\s*([\d,]+)", line)
        ]
        assert len(counts) == 4 and len({d for d, _ in counts}) == 1
        for i, (d, b) in enumerate(counts[1:]):
            rates[i].append(
                record(age, 100 * d / b, "Table 3 · " + age, base=b, deaths=d)
            )
    for group in rates:
        for k in ["deaths", "base"]:
            assert sum(r[k] for r in group[:-1]) == group[-1][k]
    assert [r[-1]["base"] for r in rates] == [2941166, 11629407, 13330355]
    common = [
        "Bertran et al. 2022",
        "England",
        "Mar 2020 – Dec 2021",
        "Children and young people under 20. Most were ineligible for vaccination for much of the period.",
        "Deaths within 100 days of a positive test where at least two reviewers assessed COVID-19 as contributing.",
    ]
    for i, (key, title, base, metric) in enumerate(
        [
            ("cases", "Confirmed cases", "Laboratory-confirmed infections.", "CFR"),
            (
                "ifr",
                "Estimated infections",
                "Modelled infections, including undiagnosed episodes.",
                "IFR",
            ),
            (
                "population",
                "Residents",
                "2020 mid-year resident population.",
                "Population risk",
            ),
        ]
    ):
        add(
            "child-" + key,
            "Under 20 · " + title,
            *common,
            base,
            "Recalculated percentages from Table 3. The same 81 deaths appear in each view. Classification drew on clinician reports, hospital records, certificates and post-mortem information.",
            "Sparse events. Infections can recur and are not unique people. Testing missed some infections. The population measure covers 22 months. The methods contain inconsistent variant dates, so this review uses the full study period.",
            [
                ref("children", "Table 3 · age group", 12),
                ref("children", "Case review", 4),
                ref("children", "Statistical analyses", 5),
            ],
            rates[i],
            metric,
            "Not reported",
        )
    comps = [
        ("At least one condition", 61),
        ("None recorded", 20),
        ("Immunocompromising", 12),
        ("Severe neurodisability", 27),
        ("Other non-immunocompromising", 22),
    ]
    for name, n in comps:
        assert re.search(rf"\b{n} \(\d+\.\d+%\)", pages[9])
    assert sum(n for k, n in comps[2:]) == 61
    add(
        "child-health",
        "Under 20 · conditions among deaths",
        *common[:4],
        "COVID-19 deaths by pre-existing condition category.",
        "81 reviewed deaths where infection contributed.",
        "One primary condition group per child, in hierarchical order. The three subtypes together make up the at-least-one category.",
        "There is no denominator for all infected children in each condition category. A share of deaths cannot estimate the probability of death after infection.",
        [
            ref("children", "Table 2 · comorbidity groups", 10),
            ref("children", "Classification hierarchy", 5),
        ],
        [
            record(
                "0–19", 100 * n / 81, "Table 2 · " + k, deaths=n, base=81, condition=k
            )
            for k, n in comps
        ],
        "Death share",
        "Not reported",
    )


def cases():
    path = source(
        "cases",
        "Reilev et al. · International Journal of Epidemiology",
        "2020-09-05",
        "Characteristics and predictors of hospitalization and death in the first 11,122 cases with a positive RT-PCR test for SARS-CoV-2 in Denmark",
        "PMC7499657.2",
    )
    # Figure 3 is a raster. Double-checked integer transcriptions with no assumption that 0 means no deaths.
    matrix = [[0] * 5 for _ in range(5)] + [
        [0, 1, 0, 3, 8],
        [1, 5, 5, 7, 11],
        [4, 14, 14, 17, 29],
        [24, 23, 24, 27, 36],
        [37, 44, 51, 54, 51],
    ]
    rows = []
    for i, counts in enumerate(matrix):
        age = f"{i * 10}–{i * 10 + 9}" if i < 9 else "90+"
        for v, k in zip(
            counts,
            [
                "None recorded",
                "1 condition",
                "2 conditions",
                "3 conditions",
                "4+ conditions",
            ],
            strict=True,
        ):
            rows.append(
                record(
                    age,
                    v or None,
                    "Figure 3 · " + age + " · " + k,
                    condition=k,
                    reported=v,
                    note="Printed 0% means below 0.5% or an empty cell."
                    if v == 0
                    else "Rounded whole percentage. Cell denominators were not published in the figure.",
                )
            )
    assert "n ¼ 577 (5.2%)" in pdf(path)[4]
    add(
        "matrix",
        "Danish cases · age × condition count",
        "Reilev et al. 2020",
        "Denmark",
        "27 Feb – 19 May 2020",
        "First 11,122 diagnosed cases, including outpatients. Ages 0–9 through 90+.",
        "Deaths from any cause from two days before to 30 days after the first positive test.",
        "PCR-positive cases in each age and condition group.",
        "Published whole percentages transcribed from Figure 3. The authors counted 17 specified conditions including hypertension and obesity.",
        "Testing criteria changed and initially favoured severe disease. Some cells may be small. A printed 0% means below 0.5% or no observations. The counts do not measure fatality among all infections.",
        [
            ref("cases", "Figure 3 and condition list", 10),
            ref("cases", "Table 1 · 577 deaths among 11,122 cases", 5),
        ],
        rows,
        "30-day case mortality",
        "Not reported",
    )


def spain():
    path = source(
        "spain",
        "Pastor-Barriuso et al. · BMJ",
        "2020-11-27",
        "Infection fatality risk for SARS-CoV-2 in community dwelling population of Spain",
        "PMC7690290.1",
    )
    rows = [[], []]
    sex = "Both"
    for line in pdf(path)[3].splitlines():
        if not re.match(r"^\s*(Overall|Male:|Female:|\d+-\d+|≥80)\s+", line):
            continue
        label, _, _, infected, d1, d2, e1, e2 = re.split(r"\s{2,}", line.strip())
        if label in ["Male:", "Female:"]:
            sex = label[:-1]
        age = (
            "All ages"
            if label in ["Overall", "Male:", "Female:"]
            else label.replace("-", "–").replace("≥80", "80+")
        )
        n = round(float(infected.split()[0]) * 1000)
        for i, (d, e) in enumerate([(d1, e1), (d2, e2)]):
            deaths = int(d.replace(" ", ""))
            v, l, h = map(float, re.findall(r"\d+\.\d+", e))
            # Coarse published IF rates may round nonzero events to zero. Preserve both figures.
            rows[i].append(
                record(
                    age,
                    v,
                    "Table 1 · " + sex + " · " + age,
                    l,
                    h,
                    n,
                    deaths,
                    sex,
                    note="Published rate rounds to 0.00% despite nonzero events."
                    if v == 0 and deaths
                    else "Estimated infections rounded to hundreds.",
                    recalculated=100 * deaths / n,
                )
            )
    for i, r in enumerate(rows):
        assert len(r) == 21
        assert r[0]["deaths"] == [19228, 24778][i] and r[0]["base"] == 2305800
        assert r[1]["deaths"] + r[11]["deaths"] == r[0]["deaths"]
        add(
            "spain-" + ["confirmed", "excess"][i],
            ["Spain · confirmed deaths", "Spain · excess mortality sensitivity"][i],
            "Pastor-Barriuso et al. 2020",
            "Spain",
            "First wave through 15 Jul 2020",
            "Community residents of Spain. Nursing home deaths were subtracted from the counts.",
            [
                "Laboratory-confirmed COVID-19 deaths.",
                "Estimated deaths above the expected all-cause baseline.",
            ][i],
            "Estimated infections from the national ENE-COVID antibody survey, Apr–Jun 2020.",
            "Study estimates, confidence limits and approximate infected counts from the same table. Rounding can hide rare events.",
            [
                "Infections or deaths may have been missed. The study excludes institutionalised populations.",
                "Excess deaths can include indirect effects of the pandemic and unrelated changes. This sensitivity calculation cannot identify individual causes.",
            ][i],
            [
                ref("spain", "Table 1, all age and sex rows", 4),
                ref("spain", "Mortality sources and nursing homes", 3),
            ],
            r,
            ["IFR", "Excess deaths / infections"][i],
        )


def finding(key, title, summary, evidence, interpretation, limitations, ids, refs):
    findings.append(
        {
            "id": "age-" + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": ["age-" + k for k in ids],
            "refs": refs,
        }
    )


def analyse():
    finding(
        "gradient",
        "Age changes the scale of infection fatality",
        "Before vaccination, estimated risk reached its minimum near age seven and rose steeply in later life.",
        "At age 7 the model estimated 0.0023% (0.0015–0.0039%). At 60 it estimated 1.0035%, at 80 8.0093% and at 90 20.3292%.",
        "An average over all infections depends heavily on which ages were infected.",
        "A fitted international curve cannot establish an individual risk or isolate one disease.",
        ["global"],
        [ref("global", "Table 1", 8)],
    )
    finding(
        "era",
        "Risk changed within age bands",
        "The English national estimate fell from its peak in January 2021 to February 2023.",
        "About 0.973% on 3 Jan 2021 and 0.100% on 12 Feb 2023. Among those aged 75+ the peak was about 16.95%, with a final estimate around 0.684%.",
        "Compare the same series over time before comparing countries or products.",
        "Deaths within 60 days can include unrelated deaths. The later winter survey used a different rule. These data cannot separate treatment, immunity, testing and variant effects.",
        ["ward", "winter"],
        [
            ref("england", "Table 3", 6),
            ref("ward", "IFR_National and IFR_facet_ages"),
            ref("winter", "Table 2 and outcome definition"),
        ],
    )
    finding(
        "review",
        "A positive test alone missed the distinction between causes",
        "Reviewers judged COVID-19 to have contributed to 81 of 185 deaths within 100 days of a positive test among people under 20 in England.",
        "The same 81 deaths give 6.97 per million estimated infections and 27.54 per million confirmed cases. Of the 81, 61 had a pre-existing condition and 20 had none recorded.",
        "The denominator and the death review each alter what can be concluded. A pre-existing condition can coexist with a death caused by infection.",
        "The 100-day review can miss fatal infections never tested. Condition-specific infection totals are unavailable here.",
        ["child-ifr", "child-cases", "child-population", "child-health"],
        [
            ref("children", "Case reviews and Table 2", 10),
            ref("children", "Table 3", 12),
        ],
    )
    finding(
        "dates",
        "The variant cutoffs disagree within the paper",
        "The English paediatric paper gives an impossible Alpha date range in Methods.",
        "Methods starts Alpha in December 2020 and ends it in May 2020, placing Delta in June 2020. Table 3 uses May and June 2021 for the transition.",
        "A transcription error is plausible. Full-period counts reconcile across age groups.",
        "We cannot verify which cutoffs the code applied. Variant-specific comparisons are withheld.",
        ["child-ifr"],
        [
            ref("children", "Variant period definitions", 5),
            ref("children", "Table 3 · variant rows", 12),
        ],
    )
    finding(
        "multiple",
        "A condition count captures only part of the age gradient",
        "In early Danish diagnosed cases, mortality rose across age groups even among people with no listed condition.",
        "At ages 70–79, 4% died with none recorded versus 29% with at least four. At ages 80–89 the corresponding figures were 24% and 36%.",
        "This is a descriptive comparison among detected cases, affected by early testing priorities.",
        "Groups may differ in frailty and age within each decade. No cell sizes or uncertainty estimates appear in the figure.",
        ["matrix"],
        [ref("cases", "Figure 3", 10)],
    )
    finding(
        "definition",
        "Death definitions change the Spanish estimate",
        "Spain’s first-wave study used the same estimated 2.306 million infections with two mortality measures.",
        "19,228 confirmed deaths gave 0.83% (0.78–0.89%). Replacing them with 24,778 excess deaths gave 1.07% (1.00–1.15%).",
        "Excess mortality captures changes missed by confirmed-death surveillance, including indirect effects.",
        "Neither calculation determines the exact number caused by the virus. Both concern people living outside institutions.",
        ["spain-confirmed", "spain-excess"],
        [ref("spain", "Table 1", 4)],
    )


if __name__ == "__main__":
    global_age()
    england()
    children()
    cases()
    spain()
    analyse()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "age.json").write_text(
        json.dumps(
            {"sources": sources, "series": series, "findings": findings},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    print(len(sources), len(series), sum(len(s["rows"]) for s in series), len(findings))
