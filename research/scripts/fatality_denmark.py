"""Rebuild data/fatality/denmark.json from the archived Danish tables.

Python 3.11+ and Poppler pdftotext -layout. No network or individual records.
The early supplementary tables place the no/yes columns in different orders.
Never infer or publish cell counts from suppressed mortality data.
"""

import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/fatality"
OUT = ROOT / "data/fatality/denmark.json"
PREFIX = "denmark-"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"
OUP = "https://academic.oup.com/jid/article/225/2/219/6426172"
K = "Kaspersen et al. · Journal of Infectious Diseases"
E = "Erikstrup et al. · Lancet Regional Health – Europe"
P = "Pedersen et al. · Clinical Infectious Diseases"
NO = "No recorded comorbidity"
YES = "Recorded comorbidity"
AGES = ["17–35", "36–50", "51–60", "61–69"]
# Link to the publisher's article for the supplement. The direct DOCX link expires.
R = "Reilev et al. · International Journal of Epidemiology"
ORIGINS = [
    (
        "cases-sup.docx",
        "Additional adjustment for number of conditions in early cases",
        R,
        "2020-09-05",
        S3 + "PMC7499657.2/dyaa140_supplementary_data.docx",
    ),
    (
        "cases.xml",
        "Danish case cohort · machine-readable tables",
        R,
        "2020-09-05",
        S3 + "PMC7499657.2/PMC7499657.2.xml",
    ),
    (
        "early.html",
        "Danish infection fatality by age and comorbidity",
        K,
        "2021-11-12",
        OUP,
    ),
    (
        "early-sup.docx",
        "Danish seroprevalence, IFR tables and diagnosis codes",
        K,
        "2021-11-12",
        OUP + "#327012006",
    ),
    (
        "omicron.pdf",
        "Danish Omicron serosurvey and fatality rates",
        E,
        "2022-08-05",
        S3 + "PMC9355516.2/PMC9355516.2.pdf",
    ),
    (
        "omicron-sup.docx",
        "Omicron exclusions and antibody survey methods",
        E,
        "2022-08-05",
        S3 + "PMC9355516.2/mmc1.docx",
    ),
    (
        "retired.pdf",
        "Infection fatality among older Danes using retired donor data",
        P,
        "2020-10-26",
        S3 + "PMC7665387.2/PMC7665387.2.pdf",
    ),
]
SOURCES = [
    {
        "id": PREFIX + Path(f).stem + ("-xml" if f.endswith(".xml") else ""),
        "file": PREFIX + f,
        "title": title,
        "issuer": issuer,
        "date": date,
        "url": url,
    }
    for f, title, issuer, date, url in ORIGINS
]


def check(test, why):
    if not test:
        raise ValueError(why)


def tables(name):
    with zipfile.ZipFile(RAW / (PREFIX + name + ".docx")) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    return [
        [
            [
                "".join(node.text or "" for node in c.iterfind(".//{*}t")).strip()
                for c in r.findall("{*}tc")
            ]
            for r in t.findall("{*}tr")
        ]
        for t in root.findall(".//{*}tbl")
    ]


def pages(name):
    return [
        " ".join(p.split())
        for p in subprocess.check_output(
            ["pdftotext", "-layout", RAW / (PREFIX + name + ".pdf"), "-"], text=True
        ).split("\f")
    ]


def ref(source, at, page=None):
    return dict(id=PREFIX + source, at=at, **({"page": page} if page else {}))


def row(age, sex, condition, values, at, base=None, deaths=None, note=""):
    value, low, high = values
    if low is not None:
        check(0 <= low <= value <= high <= 100, (at, values))
    return dict(
        age=age,
        sex=sex,
        condition=condition,
        value=value,
        low=low,
        high=high,
        deaths=deaths,
        base=base,
        at=at,
        **({"note": note} if note else {}),
    )


def per100k(raw):
    # All S3/S4 and Omicron Table 3 values are per 100,000, including bounds.
    values = [
        float(Decimal(n) / 1000)
        for n in re.findall(r"\d+(?:\.\d+)?", raw.replace(",", ""))
    ]
    if raw.startswith("≤"):
        check(len(values) == 1, raw)
        return (
            None,
            None,
            values[0],
        ), "Only an upper 95% limit was disclosed for this small cell."
    check(len(values) == 3, raw)
    if values == [0.322, 0.260, 0.273]:
        return (
            (0.322, None, None),
            "The published 0.260–0.273% interval excludes the 0.322% estimate. Both bounds withheld pending clarification.",
        )
    if values == [0, 0, 0]:
        return (
            values,
            "Published as zero with zero-width bounds. Sparse deaths and denominator-based uncertainty cannot establish zero risk.",
        )
    return values, ""


def early():
    _, bases, ifr, sexes, codes = tables("early-sup")
    check(
        len(codes) == 26
        and bases[2][-2:] == ["No", "Yes"]
        and ifr[1][1:] == ["Yes", "No"] * 2
        and sexes[1][1:] == ["Women", "Men"] * 2,
        "Check early tables",
    )
    result = []
    for adjusted in (True, False):
        for wave, period in enumerate(
            ("Weeks 11–42, 2020", "Week 43, 2020 – week 6, 2021"), 1
        ):
            for days in (30, 60):
                rows = []
                variant = "Adjusted" if adjusted else "Unadjusted"
                for i, age in enumerate(AGES):
                    b = (10 if adjusted else 5) + i
                    r = (11 if adjusted else 5) + i + (13 if days == 60 else 0)
                    check(bases[b][0] == bases[b + 11][0] == ifr[r][0] == age, age)
                    for condition, base_col, ifr_col in ((NO, -2, 2), (YES, -1, 1)):
                        # Supplement 2 gives cumulative counts. Subtract the first wave
                        # estimate to recover the second wave denominator, never the CI.
                        first = int(bases[b][base_col].split()[0].replace(",", ""))
                        total = int(bases[b + 11][base_col].split()[0].replace(",", ""))
                        base = first if wave == 1 else total - first
                        values, note = per100k(ifr[r][2 * (wave - 1) + ifr_col])
                        locator = f"Tables 2–3 · {variant} · {days} days · wave {wave} · {age} · {'No' if condition == NO else 'Yes'}"
                        rows.append(
                            row(
                                age,
                                "Both",
                                condition,
                                values,
                                locator,
                                base=base,
                                note=note,
                            )
                        )
                if adjusted:
                    for i, age in enumerate(AGES[2:]):
                        r = (5 if days == 30 else 9) + i
                        check(sexes[r][0] == age, age)
                        for col, sex in enumerate(("Female", "Male"), 1):
                            values, note = per100k(sexes[r][2 * (wave - 1) + col])
                            rows.append(
                                row(
                                    age,
                                    sex,
                                    NO,
                                    values,
                                    f"Table 4 · {days} days · wave {wave} · {age} · {sex}",
                                    note=note,
                                )
                            )
                adjustment = (
                    "Rogan–Gladen correction for assay sensitivity and specificity."
                    if adjusted
                    else "Sensitivity analysis without assay correction."
                )
                result.append(
                    {
                        "id": f"denmark-wave{wave}-{days}"
                        + ("" if adjusted else "-raw"),
                        "title": f"Denmark · wave {wave} · {days} days"
                        + ("" if adjusted else " · uncorrected"),
                        "study": "Kaspersen et al. 2021",
                        "country": "Denmark",
                        "period": period,
                        "population": "Residents aged 17–69. A hospital contact for any of 25 diagnosis groups in five years qualified. Primary care alone could be missed.",
                        "numerator": f"Registered deaths with COVID-19, {days}-day definition. Cause was not individually adjudicated here.",
                        "denominator": "Rounded estimates of infections from unvaccinated donor seroprevalence applied to residents by age and region. "
                        + (
                            "Wave 1 uses the October 2020 estimate before vaccination."
                            if wave == 1
                            else "Wave 2 subtracts October 2020 from February 2021. Vaccination began during this wave."
                        ),
                        "measure": "IFR",
                        "unit": "%",
                        "interval": "95% CI",
                        "method": adjustment
                        + " The same donor prevalence was applied to both health groups within age and region. "
                        + (
                            "Sex breakdown only for ages 51–69 without recorded conditions."
                            if adjusted
                            else "Compare with the corrected estimates for the same people."
                        ),
                        "limitations": "If people with conditions avoided exposure, their infections may be overestimated and their IFR understated. The five-year lookback ends at a PCR test for deaths and at vaccination or 27 Dec 2020 for residents. Bounds reflect antibody uncertainty and may miss variation in rare deaths.",
                        "refs": [
                            ref("early-sup", "Tables 2–4 and diagnosis codes"),
                            ref("early", "Methods, Figure 2 and Discussion"),
                        ],
                        "rows": rows,
                    }
                )
    # Compare incidence estimates for both assay variants in each non-suppressed
    # older group. Their rate × estimated infection products should agree to rounding.
    for corrected, uncorrected in zip(result[:4], result[4:], strict=True):
        for a, b in zip(corrected["rows"][4:8], uncorrected["rows"][4:], strict=True):
            check(
                abs(a["base"] * a["value"] - b["base"] * b["value"]) / 100 < 0.15,
                a["at"],
            )
    for thirty, sixty in zip(result[::2], result[1::2], strict=True):
        for a, b in zip(thirty["rows"], sixty["rows"], strict=True):
            check(
                a["base"] == b["base"]
                and (
                    a["value"] is None or b["value"] is None or a["value"] <= b["value"]
                ),
                a["at"],
            )
    article = (RAW / "denmark-early.html").read_text(encoding="utf-8")
    # Rounded stratum counts are within five people of overall Table 3.
    for series, total in zip(result[::2], [82523, 197048, 97172, 189780], strict=True):
        check(
            str(total) in article
            and abs(sum(r["base"] or 0 for r in series["rows"]) - total) <= 5,
            series["id"],
        )
    check("combined IFR=3.36 per 100000 infections" in article, "Check both waves")
    combined_base = sum(
        series["rows"][i]["base"] for series in (result[0], result[2]) for i in (0, 2)
    )
    check(combined_base == 178675, "Check cumulative denominator")
    result.append(
        {
            **result[0],
            "id": "denmark-waves-30",
            "title": "Denmark · ages 17–50 · both waves",
            "period": "Week 11, 2020 – week 6, 2021",
            "population": "Residents aged 17–50 without a hospital contact for any of the 25 diagnosis groups in the five-year lookback.",
            "denominator": "Estimated infections in ages 17–35 and 36–50 combined. The sum uses published rounded counts for unvaccinated donor seroprevalence applied to residents.",
            "interval": "Not reported",
            "method": "The paper combines these younger groups across both waves and reports 3.36 deaths per 100,000 infections after correction for assay performance.",
            "limitations": "The same rate cannot be assigned to each age group or period separately. The study could miss diagnoses handled in primary care and vaccination began during the second wave.",
            "refs": [
                ref("early", "Results · combined IFR under 51"),
                ref(
                    "early-sup",
                    "Table 2 · cumulative adjusted estimates without comorbidity",
                ),
            ],
            "rows": [
                row(
                    "17–50",
                    "Both",
                    NO,
                    (0.00336, None, None),
                    "Results · combined estimate",
                    base=combined_base,
                )
            ],
        }
    )
    return result


def omicron():
    check(len(tables("omicron-sup")[0]) == 13, "Check exclusions")
    table = pages("omicron")[6].split("Administrative Region")[0]
    table = table.rsplit("30-Day mortality (per 100,000)", 1)[1]
    matches = re.findall(
        r"(Total|Women|Men|\d+−\d+ years)\s+((?:\d+\.\d+ \(\d+\.\d+−\d+\.\d+\)\s*){4})",
        table,
    )
    labels = [
        "Total",
        "Women",
        "Men",
        "17−35 years",
        "36−50 years",
        "51−60 years",
        "61−72 years",
    ]
    check([label for label, _ in matches] == labels, "Check Table 3")
    result = []
    for col, days, measure in [
        (1, 30, "IFR"),
        (3, 60, "IFR"),
        (0, 30, "CFR"),
        (2, 60, "CFR"),
    ]:
        rows = []
        for label, block in matches:
            sex = {"Men": "Male", "Women": "Female"}.get(label, "Both")
            age = label[:5].replace("−", "–") if label.endswith("years") else "17–72"
            values, _ = per100k(block.split(")")[col])
            rows.append(
                row(age, sex, NO, values, f"Table 3 · {label} · {days}-day {measure}")
            )
        result.append(
            {
                "id": f"denmark-omicron-{days}" + ("-cfr" if measure == "CFR" else ""),
                "title": f"Denmark · Omicron · {days}-day {measure}",
                "study": "Erikstrup et al. 2022",
                "country": "Denmark",
                "period": "5 Jan – 15 Mar 2022",
                "population": "Residents aged 17–72 with no recorded condition from 12 diagnosis groups. At least one PCR test was needed for diagnosis history. Vaccination was widespread.",
                "numerator": f"Deaths within {days} days of a positive PCR, including potentially unrelated causes.",
                "denominator": "Estimated infections from the increase in anti-nucleocapsid antibodies in blood donors."
                if measure == "IFR"
                else "PCR-confirmed infections during the same reference period.",
                "measure": measure,
                "unit": "%",
                "interval": "95% CI",
                "method": "The two measures use the same deaths. Donor estimates were weighted to the population by age, sex and region. Sex and age are separate breakdowns.",
                "limitations": "160,603 residents lacked comorbidity information. Donors had higher vaccine coverage than residents. Testing, antibody response and immunity can affect the comparison. The earlier Danish study used a different condition list.",
                "refs": [
                    ref("omicron", "Table 3", 7),
                    ref("omicron", "Fatality calculations and exclusions", 4),
                    ref("omicron-sup", "Table 1 · diagnosis codes"),
                ],
                "rows": rows,
            }
        )
    return result


def retired():
    article = pages("retired")
    check(
        "5.4% (95% CI, 2.7–6.4%)" in article[0]
        and "5.4% (95% CI, 2.7–64.0%)" in article[4],
        "Check conflicting intervals",
    )
    check(
        "71 and 542" in article[3]
        and ".81% (95% CI, .52–2.2%)" in article[4]
        and ".083% (95% CI, .054–.18%)" in article[0],
        "Check national estimates",
    )
    # National extrapolations in the text and three-region totals in Table 4
    # refer to overlapping but geographically distinct populations.
    national = [
        row(
            "17–69",
            "Both",
            "All",
            (0.083, 0.054, 0.18),
            "Results · 17–69",
            note="The 71 national deaths are described as under 70, a broader age label than the denominator.",
        ),
        row(
            "70+",
            "Both",
            "All",
            (5.4, None, None),
            "Abstract and Results · 70+",
            deaths=542,
            note="Conflicting 95% intervals of 2.7–6.4% in the abstract and 2.7–64.0% in the results. Bounds withheld.",
        ),
        row("17+", "Both", "All", (0.81, 0.52, 2.2), "Results · all adults"),
    ]
    check(
        "5.3% (95% CI" in article[3] and "3.9 (2.1–6.0)" in article[5],
        "Check Capital Region",
    )
    regional = []
    for age, deaths, base, point, low, high in [
        ("17–69", 71, 67525, 0.11, 0.07, 0.2),
        ("70+", 478, 7782, 6.1, 3.4, 28.6),
    ]:
        check(
            str(base) in article[5].replace(" ", "")
            and f"{deaths} IFR, %" in article[5]
            and f"{point} ({low}–{high})" in article[5],
            age,
        )
        check(round(deaths / base * 100, 2 if age == "17–69" else 1) == point, age)
        regional.append(
            row(
                age,
                "Both",
                "All",
                (point, low, high),
                f"Table 4 · {age} · Total",
                base=base,
                deaths=deaths,
                note="The Capital Region’s adjusted donor prevalence is 5.3% in the text and 3.9% in Table 4. The table’s Capital counts support 3.9% (49,472 of 1,268,536)."
                if age == "17–69"
                else "",
            )
        )
    common = {
        "study": "Pedersen et al. 2020",
        "country": "Denmark",
        "period": "Through 22 Jun 2020",
        "numerator": "Registered COVID-19 deaths by the study cutoff.",
        "denominator": "Estimated infections based on antibodies in retired and active blood donors. The study tested 1,201 retired and 1,110 active donors.",
        "measure": "IFR",
        "unit": "%",
        "interval": "95% CI",
        "limitations": "Only 22 retired donors tested positive. Those able to attend may differ from frail residents. No comorbidity split. National and regional populations overlap.",
    }
    return [
        dict(
            **common,
            id="denmark-retired",
            title="Denmark · older adults",
            population="Danish residents aged 17+ before vaccination.",
            method="The authors applied Central Denmark seroprevalence to the two unsampled regions.",
            refs=[
                ref("retired", "Abstract", 1),
                ref("retired", "National seroprevalence and deaths", 4),
                ref("retired", "Results and Discussion", 5),
            ],
            rows=national,
        ),
        dict(
            **common,
            id="denmark-retired-regional",
            title="Denmark · three regions",
            population="Residents aged 17+ in the Capital, Zealand and Central Denmark regions before vaccination.",
            method="Published three-region totals. Dividing deaths by estimated infections reproduces both rounded rates.",
            refs=[
                ref("retired", "Table 4 · Total", 6),
                ref("retired", "Capital Region prevalence", 4),
            ],
            rows=regional,
        ),
    ]


def cases():
    xml = ET.parse(RAW / "denmark-cases.xml")
    counts, models = [
        [
            [" ".join("".join(c.itertext()).split()) for c in r.findall("td")]
            for r in t.findall(".//tbody/tr")
        ]
        for t in xml.findall(".//table-wrap")[:2]
    ]
    check(len(counts) == 74 and len(models) == 56, "Check cohort tables")
    burden = [
        "None recorded",
        "1 condition",
        "2 conditions",
        "3 conditions",
        "4+ conditions",
    ]
    common = {
        "study": "Reilev et al. 2020",
        "country": "Denmark",
        "period": "27 Feb – 19 May 2020",
        "population": "11,122 PCR-positive people of all ages before vaccination. The study counted 17 conditions using prior hospital diagnoses and, for selected conditions, prescriptions.",
        "numerator": "All deaths from two days before through 30 days after the first positive PCR, regardless of cause.",
    }
    denominator = "PCR-positive people in the selected subgroup. Testing initially prioritized severe illness and expanded over time."
    # Marginal rates come from counts, not percentages of the fatal cases.
    # The numerator for ages 30–59 is published only as a combined cell.
    rates = [
        row(
            "All ages",
            "Both",
            "All",
            (100 * 577 / 11122, None, None),
            "Table 1 · column totals",
            11122,
            577,
        )
    ]

    def computed(i, age="All ages", sex="Both", condition="All"):
        base = int(counts[i][2].split()[0])
        deaths = int(counts[i][7].split()[0])
        if i == 4:
            check(len(counts[5]) == len(counts[6]) == 7, "30–59 aggregation changed")
            base += sum(int(counts[j][2].split()[0]) for j in (5, 6))
        label = condition if i >= 20 else (age if i < 11 else sex)
        rates.append(
            row(
                age,
                sex,
                condition,
                (100 * deaths / base, None, None),
                "Table 1 · " + label,
                base,
                deaths,
            )
        )

    for i in [1, 2, 3, 4, 7, 8, 9, 10]:
        computed(i, age="30–59" if i == 4 else counts[i][0])
    for i in (12, 13):
        computed(i, sex=counts[i][0])
    adjusted = []

    def odds(source, label):
        values = [float(v) for v in re.findall(r"\d+\.\d+", source[5])]
        check(len(values) == 3, label)
        adjusted.append(
            row(
                "All ages",
                "Both",
                label,
                values,
                "Table 2 · death · age and sex adjusted · " + label,
            )
        )

    for i, label in enumerate(burden, 20):
        computed(i, condition=label)
        if i != 20:
            odds(models[i], label)
    models_by_label = {m[0]: m for m in models[32:]}
    sensitivity = []

    def normalize(name):
        return name.lower().replace("ischaemic", "ischemic").replace("-", " ")

    extra = {normalize(r[0]): r[-1] for r in tables("cases-sup")[3][3:]}
    for i in range(57, 74):
        name = counts[i][0]
        computed(i, condition=name.rstrip("*"))
        odds(models_by_label[name], name.rstrip("*"))
        values = [float(v) for v in re.findall(r"\d+\.\d+", extra[normalize(name)])]
        sensitivity.append(
            row(
                "All ages",
                "Both",
                name.rstrip("*"),
                values,
                "Supplementary Table 4 · death · " + name.rstrip("*"),
            )
        )
    for subset in (rates[1:9], rates[9:11], rates[11:16]):
        check(
            sum(r["base"] for r in subset) == 11122
            and sum(r["deaths"] for r in subset) == 577,
            "Totals do not match",
        )
    refs = [
        ref("cases-xml", "Methods · identification of deaths"),
        ref("cases-xml", "Tables 1–2 and footnotes"),
    ]
    return [
        dict(
            **common,
            id="denmark-cases",
            title="Denmark · first detected cases",
            denominator=denominator,
            measure="CFR",
            unit="%",
            interval="Not reported",
            method="Deaths divided by cases within each group. Age, sex, number of conditions and individual diagnoses are separate breakdowns. Ages 30–59 were pooled for privacy.",
            limitations="Crude rates reflect age, health, case selection and other factors. Diagnoses overlap. Some conditions may have been missed in the registers.",
            refs=refs,
            rows=rates,
        ),
        dict(
            **common,
            id="denmark-cases-odds",
            title="Denmark · adjusted odds of death",
            denominator="Reference groups are cases with no recorded conditions for the count analysis and cases without each specific diagnosis for individual comparisons.",
            measure="OR",
            unit="ratio",
            interval="95% CI",
            method="Age- and sex-adjusted odds ratios for death among PCR-positive cases.",
            limitations="Odds ratios can differ substantially from risk ratios. Other conditions, testing patterns and unmeasured differences may confound these associations.",
            refs=refs,
            rows=adjusted,
        ),
        dict(
            **common,
            id="denmark-cases-adjustment",
            title="Denmark · adjustment for condition count",
            denominator="Reference group for each diagnosis includes PCR-positive people without that diagnosis.",
            measure="OR",
            unit="ratio",
            interval="95% CI",
            method="Exploratory odds ratios adjusted for age, sex and total number of conditions in the same early cases.",
            limitations="The total count includes the diagnosis under study. At a fixed count, cases without it have different other conditions. A ratio below one does not establish protection.",
            refs=[
                ref(
                    "cases-sup",
                    "Tables 1 and 4 · diagnosis definitions and additional adjustment",
                ),
                ref("cases-xml", "Table 2 · adjustment footnote"),
                refs[0],
            ],
            rows=sensitivity,
        ),
    ]


FINDINGS = [
    {
        "id": "denmark-health",
        "title": "Fatality differed within the same age group",
        "summary": "In Denmark’s second wave, estimated 30-day fatality at ages 61–69 was nearly ten times as high with a recorded comorbidity.",
        "evidence": "With a recorded condition the IFR was 1.527% (95% CI 1.110–2.224%). Without one it was 0.156% (0.114–0.228%). At 51–60 the corresponding estimates were 0.412% and 0.0503%.",
        "interpretation": "Within ages 61–69 without recorded conditions, estimates also differed by sex at 0.251% for men and 0.0868% for women.",
        "limitations": "The study assumed similar rates of infection within age and region. Less exposure among people with conditions could make their estimated fatality too low. Recorded hospital contacts miss some illnesses.",
        "seriesIds": ["denmark-wave2-30", "denmark-wave1-30", "denmark-wave2-60"],
        "refs": [
            ref("early-sup", "Tables 2–4 · second wave, adjusted"),
            ref("early", "Methods and Discussion"),
        ],
    },
    {
        "id": "denmark-denominators",
        "title": "Changing the denominator changes the answer",
        "summary": "During Denmark’s early Omicron wave, fatality among PCR-confirmed cases exceeded fatality per estimated infection.",
        "evidence": "At ages 61–72 without known comorbidity, the same 30-day deaths gave 0.0407% per detected case and 0.0151% per estimated infection. Across ages 17–72 the figures were 0.0083% and 0.0062%.",
        "interpretation": "Serology can capture infections missed by PCR testing. Extending follow-up to 60 days raised the IFR estimate for ages 17–72 to 0.0102%.",
        "limitations": "Deaths following a positive test may have unrelated causes. Testing, immunization, prior infection and the list of conditions differ from earlier waves.",
        "seriesIds": [
            "denmark-omicron-30",
            "denmark-omicron-30-cfr",
            "denmark-omicron-60",
        ],
        "refs": [ref("omicron", "Table 3", 7), ref("omicron", "Methods", 4)],
    },
    {
        "id": "denmark-case-history",
        "title": "Why the adjustment for other conditions matters",
        "summary": "The association between hypertension and mortality reversed when the authors also adjusted for the total number of conditions.",
        "evidence": "Among all 11,122 cases there were 577 deaths. The odds ratio for hypertension was 1.3 (95% CI 1.1–1.6) after age and sex adjustment and 0.6 (0.5–0.8) when the model also held the total condition count fixed.",
        "interpretation": "At the same condition count, people without hypertension can have other diagnoses instead. The two models answer different questions. Neither establishes that hypertension protects against death.",
        "limitations": "Early testing favored severe illness. This cohort counted all causes around a positive test.",
        "seriesIds": [
            "denmark-cases",
            "denmark-cases-odds",
            "denmark-cases-adjustment",
        ],
        "refs": [
            ref("cases-xml", "Tables 1–2"),
            ref("cases-sup", "Table 4 · hypertension"),
        ],
    },
    {
        "id": "denmark-intervals",
        "title": "Two published intervals need clarification",
        "summary": "An older-adult study gives conflicting upper limits. A separate study reports a point estimate outside its own interval.",
        "evidence": "For Denmark’s 70+ group in June 2020, the 5.4% IFR has a 95% upper limit of 6.4% in the abstract and 64.0% in the results. At 51–60 with a condition, an uncorrected first-wave estimate of 0.322% exceeds its printed 0.260–0.273% interval.",
        "interpretation": "Both point estimates are retained with the disputed intervals flagged. In the separate three-region analysis, 478 deaths divided by 7,782 estimated infections reproduces the reported 6.1% for ages 70+.",
        "limitations": "Regional data cannot resolve the national interval. These discrepancies alone establish neither the intended bounds nor fabrication.",
        "seriesIds": [
            "denmark-retired",
            "denmark-retired-regional",
            "denmark-wave1-30-raw",
        ],
        "refs": [
            ref("retired", "Abstract", 1),
            ref("retired", "Results and Discussion", 5),
            ref("retired", "Table 4", 6),
            ref("early-sup", "Table 3 · unadjusted, wave 1, 30 days, 51–60, Yes"),
        ],
    },
]


def main():
    series = early() + omicron() + retired() + cases()
    ids = {s["id"] for s in SOURCES}
    keys = {s["id"] for s in series}
    check(len(ids) == len(SOURCES) and len(keys) == len(series), "Duplicate IDs")
    for s in SOURCES:
        check((RAW / s["file"]).stat().st_size > 0, s["file"])
    for item in series + FINDINGS:
        check(all(r["id"] in ids for r in item["refs"]), item["id"])
        check(set(item.get("seriesIds", [])) <= keys, item["id"])
        rows = item.get("rows", [])
        check(
            len({(r["age"], r["sex"], r["condition"]) for r in rows}) == len(rows),
            item["id"],
        )
    payload = {"sources": SOURCES, "series": series, "findings": FINDINGS}
    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"{len(series)} series · {sum(len(s['rows']) for s in series)} rows · {len(FINDINGS)} findings"
    )


if __name__ == "__main__":
    main()
