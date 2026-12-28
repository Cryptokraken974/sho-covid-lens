"""Rebuild the linked mortality, clinical enhancement and early time-window review.
Requires Poppler, published aggregates only. Page numbers refer to the archived files.
"""

import json
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/comparison"
OUT = ROOT / "data/comparison"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"
sources = []
series = []
findings = []


def file(key, ext="pdf"):
    return RAW / ("review-" + key + "." + ext)


def pdf(key, page):
    text = subprocess.check_output(
        ["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(file(key)), "-"],
        stderr=subprocess.PIPE,
        text=True,
    )
    return (
        text.replace("\xad", "")
        .replace("\x07", "")
        .replace("−", "-")
        .replace("ﬁ", "fi")
        .replace("ﬂ", "fl")
    )


def src(key, issuer, date, title, pmc, ext="pdf", resource=None):
    sources.append(
        {
            "id": "review-" + key,
            "issuer": issuer,
            "date": date,
            "title": title,
            "file": file(key, ext).name,
            "url": S3 + pmc + "/" + (resource or pmc + "." + ext),
        }
    )


def ref(key, at, page=None):
    return dict(id="review-" + key, at=at, **({"page": page} if page else {}))


def add(
    key,
    title,
    study,
    country,
    period,
    population,
    outcome,
    denominator,
    measure,
    unit,
    method,
    limitations,
    refs,
    rows,
    interval="95% CI",
):
    series.append(
        {
            "id": "review-" + key,
            "title": title,
            "study": study,
            "country": country,
            "period": period,
            "population": population,
            "outcome": outcome,
            "denominator": denominator,
            "measure": measure,
            "unit": unit,
            "method": method,
            "limitations": limitations,
            "refs": refs,
            "rows": rows,
            "interval": interval,
        }
    )


def row(
    age,
    product,
    dose,
    window,
    v,
    l,
    h,
    at,
    events=None,
    base=None,
    group="",
    prior="Mixed",
    health="Mixed",
    sex="Both",
    note="",
    **extra,
):
    return dict(
        age=age,
        product=product,
        sex=sex,
        dose=str(dose),
        window=window,
        prior=prior,
        health=health,
        group=group,
        value=v,
        low=l,
        high=h,
        at=at,
        events=events,
        base=base,
        note=note,
        **extra,
    )


def find(key, title, summary, evidence, interpretation, limitations, ids, refs):
    findings.append(
        {
            "id": "review-" + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": ["review-" + i for i in ids],
            "refs": refs,
        }
    )


def baseline():
    # Frozen snapshots from the independently reproducible mortality module.
    for country, keys in [
        (
            "denmark",
            [
                "wave1-30",
                "wave2-30",
                "wave1-60",
                "wave2-60",
                "omicron-30",
                "omicron-60",
            ],
        ),
        ("germany", ["children"]),
    ]:
        data = json.loads(file(country, "json").read_text())
        refs = set()
        for k in keys:
            s = next(i for i in data["series"] if i["id"] == country + "-" + k)
            rows = []
            for r in s["rows"]:
                if r["condition"] != "No recorded comorbidity":
                    continue
                values = [
                    None if r[x] is None else round(r[x] * 10000, 7)
                    for x in ("value", "low", "high")
                ]
                rows.append(
                    row(
                        r["age"],
                        "Infection",
                        "—",
                        "Not dose-based",
                        *values,
                        r["at"],
                        r["deaths"],
                        r["base"],
                        health="None recorded",
                        sex=r["sex"],
                        prior="Unknown",
                        note=r.get("note", ""),
                    )
                )
            refs.update(r["id"] for r in s["refs"])
            add(
                "ifr-" + k,
                s["title"] + " · no recorded condition",
                s["study"],
                s["country"],
                s["period"],
                s["population"],
                s["numerator"],
                s["denominator"],
                "IFR",
                "per million",
                s["method"] + " Published percentages multiplied by 10,000.",
                s["limitations"],
                [ref(r["id"], r["at"], r.get("page")) for r in s["refs"]],
                rows,
            )
        for s in data["sources"]:
            if s["id"] in refs:
                sources.append(
                    dict(s, id="review-" + s["id"], file="review-" + s["file"])
                )


def france():
    src(
        "france",
        "Bouillon et al. · BMJ Medicine",
        "2022-06-13",
        "Nationwide French cohort · COVID-19 admissions and deaths",
        "PMC9978755.1",
    )
    for page, title, metric in [
        (9, "COVID-19 deaths in hospital", "death"),
        (8, "COVID-19 hospital admissions", "admit"),
    ]:
        txt = pdf("france", page)
        # Extract consecutive paired rows, including windows beginning on the vaccination date.
        raw = re.findall(
            r"(\d[\d ]*/\d[\d ]*)\s+\(\d+\.?\d*%?\)\s+\d+\s+\([^)]*\)([^\n]+)", txt
        )
        assert len(raw) == 42, len(raw)
        rows = []
        for j in range(21):
            k = j // 3
            product = ["Pfizer", "Moderna", "AstraZeneca"][j % 3]
            window = [
                "0+",
                "0–6",
                "7–13",
                "14–84" if j % 3 == 2 else "14–28",
                "0+",
                "7+",
                "14+",
            ][k]
            a, b = raw[2 * j : 2 * j + 2]
            (control, n), (events, denom) = [
                map(int, c.replace(" ", "").split("/")) for c, _ in [a, b]
            ]
            assert n == denom
            estimates = re.findall(r"(\d+\.\d+)\s*\((\d+\.\d+) to (\d+\.\d+)\)", b[1])
            v, l, h = map(float, estimates[1])
            rows.append(
                row(
                    "50+",
                    product,
                    1 if k <= 3 else 2,
                    window,
                    v,
                    l,
                    h,
                    f"Table {page - 6} · model 2 · {product} · {window}",
                    events,
                    n,
                    controlEvents=control,
                    controlBase=n,
                    note="Matched control events "
                    + str(control)
                    + " of "
                    + str(n)
                    + ".",
                )
            )
        assert (
            sum(r["events"] + r["controlEvents"] for r in rows[:3])
            == {9: 7957, 8: 43158}[page]
        )
        add(
            "fr-" + metric,
            "France · " + title,
            "Bouillon et al. 2022",
            "France",
            "27 Dec 2020 – 20 Aug 2021",
            "Age 50+, mixed health. Enrolment through 30 Apr 2021. Vaccination day is day 0.",
            title + " in the specified follow-up window.",
            "Pairs at risk at the start of each window. Control was unvaccinated on the index date.",
            "Adjusted HR",
            "ratio",
            "Matched by age, sex, region and older-adult care residence. Adjusted for prior COVID-19, influenza vaccination, deprivation, frailty and medical history. Pairs left follow-up at an event, death, control vaccination or study end.",
            "Day 0+ includes later doses. Overlapping windows must not be added. Healthy vaccinee selection, deferral during illness and infections already underway can distort early comparisons. The study excluded dose intervals below 15 days.",
            [
                ref("france", "Table " + str(page - 6), page),
                ref("france", "Methods", 3),
                ref("france", "Selection bias", 11),
            ],
            rows,
        )
    find(
        "fr-early",
        "The first week signals selection",
        "The apparent reduction in hospital deaths begins unusually early for all three products.",
        "Days 0–6 adjusted HRs were 0.32 for Pfizer, 0.28 for Moderna and 0.27 for AstraZeneca. On days 7–13 Moderna was 1.04 (0.69–1.57), with 49 vs 51 deaths.",
        "The week-one result is consistent with illness deferring vaccination. An estimate above 1 in week two is compatible with both lower and higher hazards.",
        "The denominator changes between weeks. The study measured in-hospital COVID-19 deaths in adults aged 50+ of mixed health.",
        ["fr-death", "fr-admit"],
        [ref("france", "Table 3", 9), ref("france", "Limitations", 11)],
    )


def french_long():
    author = "Semenzato et al. · JAMA Network Open"
    for suffix, title, ext, resource in [
        ("", "Four-year all-cause mortality in adults aged 18–59", "xml", None),
        (
            "-figure",
            "Weighted models · subgroup counts",
            "jpg",
            "jamanetwopen-e2546822-g001.jpg",
        ),
        (
            "-sup",
            "Early mortality · supplementary methods and eTables",
            "pdf",
            "jamanetwopen-e2546822-s001.pdf",
        ),
    ]:
        src(
            "long" + suffix, author, "2025-12-04", title, "PMC12679329.1", ext, resource
        )
    common = ["Semenzato et al. 2025", "France"]
    # Figure 1 transcribed independently of the HTML. Check that each complete partition adds to both arm totals.
    data = [
        ["All", 98429, 22767546, 32662, 5932443, 0.75, 0.75, 0.76],
        ["18–29", 6604, 6553907, 2769, 1777782, 0.65, 0.62, 0.68],
        ["30–39", 11254, 5535008, 4488, 1737069, 0.79, 0.76, 0.82],
        ["40–49", 27771, 5889066, 8333, 1322270, 0.79, 0.76, 0.80],
        ["50–59", 52800, 4789565, 17080, 1095322, 0.78, 0.77, 0.80],
        ["Male", 64946, 11078943, 22062, 3056404, 0.76, 0.75, 0.77],
        ["Female", 33483, 11688603, 10600, 2876039, 0.74, 0.73, 0.76],
        ["Recorded", 61560, 4827460, 19631, 1144761, 0.78, 0.77, 0.79],
        ["None recorded", 36869, 17940086, 13031, 4787682, 0.70, 0.69, 0.72],
        ["Pfizer", 76467, 19697751, 32662, 5932443, 0.73, 0.72, 0.74],
        ["Moderna", 21962, 3069795, 32662, 5932443, 0.88, 0.87, 0.90],
        [
            "Previous COVID-19 hospitalisation",
            1577,
            82269,
            657,
            38713,
            0.77,
            0.69,
            0.85,
        ],
        [
            "No previous COVID-19 hospitalisation",
            96852,
            22685277,
            32005,
            5893730,
            0.75,
            0.74,
            0.76,
        ],
    ]
    for start, end in [(1, 5), (5, 7), (7, 9), (9, 11), (11, 13)]:
        for i in range(1, 3 if start == 9 else 5):
            assert sum(d[i] for d in data[start:end]) == data[0][i] + (
                8 if (start, i) == (1, 3) else 0
            ), (start, i)
    rows = []
    for group, events, n, ce, cn, v, l, h in data:
        rows.append(
            row(
                group if group[0].isdigit() else "18–59",
                group if group in ["Pfizer", "Moderna"] else "Pooled mRNA",
                1,
                "From month 6",
                v,
                l,
                h,
                "Figure · " + group,
                events,
                n,
                group,
                health=group if group in ["Recorded", "None recorded"] else "Mixed",
                sex=group if group in ["Male", "Female"] else "Both",
                controlEvents=ce,
                controlBase=cn,
            )
        )
    add(
        "long",
        "All-cause death · survivors at six months",
        *common,
        "May–Oct 2021 entry, follow-up through 31 Mar 2025",
        "French adults aged 18–59. Comorbidity history includes psychiatric illness and psycholeptic drugs.",
        "All-cause death beginning six months after the index date.",
        "First mRNA dose vs people unvaccinated as of 1 Nov 2021. Controls censored at vaccination.",
        "Weighted HR",
        "ratio",
        "Propensity weighting. Index for controls sampled from vaccinated dates. Each subgroup is a separate marginal analysis.",
        "Both groups must survive six months for this comparison. Unmeasured health and behaviour can differ. The product, age and sex rows are not restricted to the group with no recorded condition.",
        [
            ref("long-figure", "Main figure · arm counts and weighted HR"),
            ref("long", "Study population, Figure and limitations"),
        ],
        rows,
    )
    body = " ".join(ET.parse(file("long", "xml")).getroot().itertext())
    assert (
        "60 997" in " ".join(body.split()) and "6 months after the index date" in body
    )
    counts = [21693, 2894, 1047, 635, 6634, 7957, 5329, 5398, 6308, 2699, 198, 140, 47]
    tbl = pdf("long-sup", 22)
    lines = [
        re.sub(r"\s", "", l)
        for l in tbl.splitlines()
        if re.search(r"Unvaccinated|Risk period|Control period", l)
    ]
    assert len(lines) == 13 and all(
        re.search(r"(?:Unvaccinated|months)" + str(n), line)
        for n, line in zip(counts, lines, strict=True)
    )
    assert 60997 - sum(counts) == 18
    txt = pdf("long-sup", 23)
    vals = [
        tuple(map(float, m))
        for m in re.findall(r"months\s+([0-9.]+) \[([0-9.]+)-([0-9.]+)\]", txt)
    ]
    assert len(vals) == 8
    early = []
    for i, (l, v, h) in enumerate(vals):
        early.append(
            row(
                "18–59",
                "Pooled mRNA",
                ["1", "2", "3", "Any"][i // 2],
                ["Months 0–3, day 0 separate", "Months 3–6"][i % 2],
                l,
                v,
                h,
                "eTables 5–6 · all-cause",
                counts[1 + i // 2 * 3 + i % 2] if i < 6 else None,
            )
        )
    add(
        "short",
        "All-cause death · first six months",
        *common,
        "May 2021 – Jul 2022",
        "Adults 18–59 at death. Separate study from the long-term cohort.",
        "Registered all-cause deaths. Day of injection handled separately.",
        "Within-person comparison to baseline time. Unvaccinated deaths inform calendar effects.",
        "Relative incidence",
        "ratio",
        "Adapted self-controlled case series accounting for death preventing further doses. Three-month windows reported separately.",
        "Day 0 has no published dose-specific estimate here. Early deferral during illness can lower short-term associations across many causes. Later doses complicate interpretation.",
        [
            ref("long-sup", "eMethods 3", 5),
            ref("long-sup", "eTable 5", 22),
            ref("long-sup", "eTable 6", 23),
        ],
        early,
    )
    find(
        "long-clock",
        "Where did the first six months go?",
        "The French four-year analysis starts at month six. The authors analysed earlier mortality separately.",
        "Among those without recorded conditions the later all-cause HR was 0.70 (0.69–0.72), pooling both mRNA products. In the separate short-term study, the displayed groups in eTable 5 sum to 60,979 of 60,997 deaths.",
        "The 18-death remainder is consistent with the authors handling day 0 separately. They do not give enough information here to assign it to products, doses or causes.",
        "The two designs have different populations and reference periods. Joining their ratios would produce an invalid day-zero estimate.",
        ["long", "short"],
        [
            ref("long", "Time zero and independent short-term study"),
            ref("long-figure", "Comorbidities · No"),
            ref("long-sup", "eTable 5 and footnote", 22),
        ],
    )

    find(
        "long-eight",
        "Eight extra deaths in the printed age rows",
        "Death counts in one figure do not reconcile.",
        "For unvaccinated controls, 2,769 + 4,488 + 8,333 + 17,080 = 32,670. The overall row says 32,662. The four age denominators sum to the published total.",
        "The sex and comorbidity partitions match the headline count. The discrepancy is small but reproducible.",
        "Retain the printed counts. The figure alone cannot identify the cause of the mismatch or a corrected age cell.",
        ["long"],
        [ref("long-figure", "Overall and first four age rows")],
    )


def clinical():
    src(
        "bright",
        "Brighton Collaboration · Vaccine",
        "2021-02-23",
        "Vaccine-associated enhanced disease · definition and assessment",
        "PMC7901381.1",
    )
    src(
        "vsd",
        "Boyce et al. · Pharmacoepidemiology and Drug Safety",
        "2024-08-19",
        "Vaccine-associated enhanced disease in the Vaccine Safety Datalink",
        "PMC11377022.1",
        "xml",
    )
    data = [
        ("Severe illness", 28, 59, 0.46, 0.25, 0.76),
        ("ICU admission", 10, 21, 0.36, 0.15, 0.94),
        ("In-hospital death", 6, 17, 0.22, 0.03, 0.56),
        ("ICU or death", 11, 27, 0.32, 0.14, 0.78),
    ]
    body = " ".join(" ".join(ET.parse(file("vsd", "xml")).getroot().itertext()).split())
    for label, e, c, v, l, h in data:
        assert f"{v:.2f} [95% CI, {l:.2f}–{h:.2f}]" in body
    assert "92 vaccinated" in body and "123 unvaccinated" in body
    refs = [
        ref("vsd", "Exposures, Results and Figure 1"),
        ref("bright", "Mechanisms", 4),
        ref("bright", "Case definition", 12),
    ]
    add(
        "vaed",
        "Severity among COVID-19 admissions",
        "Boyce et al. 2024",
        "United States",
        "Mar–Oct 2021",
        "215 hospitalised adults after chart review. 50 Pfizer, 19 Moderna and 23 Janssen recipients pooled, 123 unvaccinated.",
        "WHO severity score ≥6 and intensive care were primary. Death and the composite were post hoc.",
        "Completed series ≥14 days before admission vs unvaccinated. Hospitalised COVID-19 patients only.",
        "Adjusted RR",
        "ratio",
        "Age, month and site sampling. Adjusted for prior infection and clinical factors. The study specified an adjusted ratio above 1 with a 95% interval excluding 1 as a possible enhancement signal.",
        "Partial vaccination was excluded, including the first 14 days after completion. Exclusions removed 185 of 400 sampled records. Selection on hospitalisation, small numbers and pooled products limit inference. No AstraZeneca arm.",
        refs,
        [
            row(
                "18+",
                "Pooled",
                "Primary",
                "14+",
                v,
                l,
                h,
                "Figure 1 · " + label,
                e,
                92,
                label,
                controlEvents=c,
                controlBase=123,
            )
            for label, e, c, v, l, h in data
        ],
    )
    find(
        "vaed",
        "Did vaccination make subsequent disease more severe?",
        "Antibody-dependent enhancement (ADE) is one possible mechanism for vaccine-associated enhanced disease (VAED). The clinical study tested increased severity.",
        "Among admitted patients, 28/92 vaccinated and 59/123 unvaccinated reached WHO score 6 or higher. Adjusted risk ratio 0.46 (0.25–0.76).",
        "The estimates did not meet the study’s signal criterion. Infection alone, myocarditis and an early positive test do not establish enhancement.",
        "This is a severity comparison conditional on hospital admission. It cannot quantify ADE incidence, rule out rare cases, or evaluate the first fortnight.",
        ["vaed"],
        refs,
    )
    author = "Altarawneh et al. · NEJM"
    for key, res in [("qatar", None), ("qatar-sup", "NEJMoa2203965_appendix.pdf")]:
        src(
            key,
            author,
            "2022-06-15",
            "Prior infection and hybrid immunity · "
            + ("supplement" if res else "main paper"),
            "PMC9258753.1",
            "pdf",
            res,
        )
    rows = []
    for product, key, page, table, values in [
        (
            "Pfizer",
            "qatar",
            9,
            "Table 2",
            [
                (71.6, 15.7, 90.4, 4),
                (73.5, 60.5, 82.2, 63),
                (94.3, 81.3, 98.3, 3),
                (92.5, 84.4, 96.3, 12),
                (100, 91.8, 100, 0),
            ],
        ),
        (
            "Moderna",
            "qatar-sup",
            16,
            "Table S5",
            [
                (91, 60.8, 97.9, 2),
                (66.3, 38.3, 81.6, 19),
                (100, 82.6, 100, 0),
                (82.7, -80.2, 98.3, 1),
                (100, -51.5, 100, 0),
            ],
        ),
    ]:
        text = (
            " ".join(pdf(key, page).split()).lower().split("any omicron infection")[-1]
        )
        for i, (v, l, h, e) in enumerate(values):
            assert f"{l:.1f} to {h:.1f}" in text, (i, text[:50])
            dose = [0, 2, 2, 3, 3][i]
            rows.append(
                row(
                    "All ages",
                    product if dose else "Unvaccinated",
                    dose,
                    {0: "No dose", 2: "14+", 3: "7+"}[dose],
                    v,
                    l,
                    h,
                    table + " · any Omicron",
                    e,
                    group=product + " study",
                    prior="Previous infection" if i % 2 == 0 else "No known infection",
                )
            )
    add(
        "hybrid",
        "Omicron · infection history and vaccination",
        "Altarawneh et al. 2022",
        "Qatar",
        "23 Dec 2021 – 21 Feb 2022",
        "National testing cohort. Previous positive test at least 90 days earlier.",
        "Severe, critical or fatal COVID-19 combined. Events are matched exposed cases, not deaths alone.",
        "Each exposure versus no documented prior infection and no vaccination in the respective product analysis.",
        "Effectiveness",
        "%",
        "Test-negative design matched on age, sex, nationality and week. No pooling of the two prior-infection-only estimates.",
        "Dose two days 0–13 and dose three days 0–6 excluded. Sparse events give broad intervals. This cannot measure early harm or the incremental effect of a dose among recovered people.",
        [
            ref("qatar", "Table 2", 9),
            ref("qatar-sup", "Table S5", 16),
            ref("qatar", "Timing exclusions", 3),
        ],
        rows,
    )


def youth():
    pmc = "PMC10043280.1"
    publisher = "Nafilyan et al. · Nature Communications"
    src(
        "death",
        publisher,
        "2023-03-27",
        "Death after vaccination or positive SARS-CoV-2 test ages 12–29",
        pmc,
    )
    src(
        "death-sup",
        publisher,
        "2023-03-27",
        "Mortality ages 12–29 · supplement",
        pmc,
        "pdf",
        "41467_2023_36494_MOESM1_ESM.pdf",
    )
    assert "3.52" in pdf("death", 3) and "0.47" in pdf("death", 2)
    refs = [
        ref("death", "Results", 2),
        ref("death", "Figure 1", 4),
        ref("death", "Subgroups", 3),
        ref("death-sup", "Supplementary Fig 5", 5),
        ref("death", "Methods", 9),
    ]
    common = ["Nafilyan et al. 2023", "England"]
    rows = []
    for product, dose, sex, group, window, v, l, h in [
        ("Pooled", "Any", "Both", "All-cause", "Week 1", 0.47, 0.34, 0.64),
        ("Pooled", "Any", "Both", "All-cause", "Week 2", 0.77, 0.60, 0.99),
        ("Pooled", "Any", "Both", "All-cause", "Weeks 1–12", 0.88, 0.80, 0.97),
        ("Pooled", "Any", "Both", "Cardiac", "Weeks 1–12", 1.11, 0.87, 1.42),
        ("Non-mRNA or unknown", 1, "Female", "Cardiac", "Weeks 1–12", 3.52, 1.71, 7.26),
        (
            "Non-mRNA or unknown",
            1,
            "Female",
            "All-cause",
            "Weeks 1–12",
            1.13,
            0.85,
            1.49,
        ),
        ("mRNA", 1, "Female", "Cardiac", "Weeks 1–12", 0.87, 0.41, 1.85),
        ("mRNA", 2, "Male", "Cardiac", "Weeks 1–12", 1.7, 0.98, 2.97),
    ]:
        rows.append(
            row(
                "12–29",
                product,
                dose,
                window,
                v,
                l,
                h,
                "Fig 1a" if sex == "Both" else "Supplementary Fig 5",
                group=group,
                sex=sex,
            )
        )
    add(
        "youth",
        "Young people · deaths after vaccination",
        *common,
        "8 Dec 2020 – 25 May 2022",
        "Ages 12–29, mixed health.",
        "Registered all-cause or cardiac deaths.",
        "Within-person comparison with time beyond 12 weeks.",
        "IRR",
        "ratio",
        "Modified self-controlled case series. Published weeks retained. Doses numbered within type in vector analyses. Exact vaccination-day treatment unclear.",
        "Deferral during acute illness and clinical vulnerability can bias these estimates. Multiple subgroups. The non-mRNA category includes unknowns and is largely AstraZeneca.",
        refs,
        rows,
    )
    add(
        "youth-test",
        "Young people · deaths after a positive test",
        *common,
        "8 Dec 2020 – 31 Dec 2021",
        "Ages 12–29, vaccinated only if dosed strictly before the test day.",
        "Registered deaths after a positive test.",
        "Within-person comparison with time beyond 12 weeks.",
        "IRR",
        "ratio",
        "Separate self-controlled models after a positive SARS-CoV-2 test.",
        "Testing around hospital admission can inflate associations. Follow-up dates and eligibility differ from the vaccination series. Do not divide these estimates.",
        [
            ref("death", "Results", 3),
            ref("death", "Figure 3", 6),
            ref("death", "Methods", 9),
        ],
        [
            row("12–29", p, "—", "Weeks 1–12", v, l, h, "Fig 3", group=g)
            for p, g, v, l, h in [
                ("Unvaccinated", "All-cause", 2.50, 1.93, 3.23),
                ("Unvaccinated", "Cardiac", 2.35, 1.09, 5.06),
                ("Vaccinated", "All-cause", 1.94, 1.03, 3.67),
            ]
        ],
    )
    find(
        "youth",
        "A cardiac mortality signal in young women",
        "The pooled 12-week cardiac estimate obscures a subgroup signal.",
        "For females aged 12–29 after dose one, the non-mRNA or unknown group had a cardiac death IRR of 3.52 (1.71–7.26). All-cause registered death IRR was 1.13 (0.85–1.49).",
        "The authors estimate one additional cardiac death per 16,486 such women if causal. Earlier eligibility preferentially selected higher-risk patients.",
        "The estimate cannot be assigned to healthy women or to a single product. For males after mRNA dose two the estimate of 1.70 (0.98–2.97) was sensitive to the risk window.",
        ["youth", "youth-test"],
        refs,
    )


def opensafely():
    pmc = "PMC12643559.1"
    publisher = "Andrews et al. · Epidemiology"
    src("open", publisher, "2025-09-22", "OpenSAFELY · children and adolescents", pmc)
    src(
        "open-sup",
        publisher,
        "2025-09-22",
        "OpenSAFELY · prior infection supplement",
        pmc,
        "pdf",
        "ede-37-141-s001.pdf",
    )
    refs = [
        ref("open", "Eligibility", 2),
        ref("open", "Matching and follow-up", 3),
        ref("open", "Table 2", 6),
        ref("open", "Table 3", 8),
    ]
    rows = []
    none = (0, 0, None, None, None)
    groups = [
        "COVID-19 hospitalisation",
        "COVID-19 critical care",
        "COVID-19 death",
        "Non-COVID death",
        "Pericarditis",
        "Myocarditis",
    ]
    for age, d, n, results in [
        (
            "12–15",
            1,
            410463,
            [
                (33, 57, -114, -302, 74),
                (0, 3, -24, -52, 3),
                none,
                (3, 0, 51, -7, 109),
                (9, 0, 31, 11, 52),
                (3, 0, 8, -1, 17),
            ],
        ),
        (
            "12–15",
            2,
            220929,
            [(9, 15, -145, -269, -21), none, none, none, (3, 0, 21, -3, 45), none],
        ),
        (
            "5–11",
            1,
            141711,
            [(3, 3, -2, -44, 41), none, none, none, (3, 0, 22, -3, 46), none],
        ),
        ("5–11", 2, 66231, [none] * 6),
    ]:
        text = " ".join(pdf("open", 6 if age == "12–15" else 8).split()).split(
            f"{n:,} per Group)"
        )[1]
        for g, (e, c, v, l, h) in zip(groups, results, strict=True):
            if v is not None:
                assert f"{v / 100:.2f} ({l / 100:.2f}, {h / 100:.2f})" in text
            rows.append(
                row(
                    age,
                    "Pfizer",
                    d,
                    "0–20 weeks",
                    v,
                    l,
                    h,
                    "Table 2" if age == "12–15" else "Table 3",
                    e,
                    n,
                    g,
                    health="Not clinically vulnerable",
                    controlEvents=c,
                    controlBase=n,
                    note="Disclosure-rounded counts. "
                    + (
                        "No events recorded in either group. Difference unreported."
                        if v is None
                        else ""
                    ),
                )
            )
    common = [
        "Andrews et al. 2026",
        "England",
        "Rollout from Sep 2021 (12–15) or Apr 2022 (5–11)",
        "Excludes clinical vulnerability and recorded infection in the 30 days before vaccination. Other diagnoses possible.",
    ]
    method = "Follow-up from assignment. Matched on age, sex, infection history and other variables. Published time-to-event differences per 10,000 multiplied by 100. Negative values mean fewer events with vaccination."
    limits = "Counts include privacy rounding (3, 9, 15, …). Censoring and rounding prevent reconstructing differences from counts. Sparse outcomes and short follow-up limit inference."
    add(
        "open",
        "Pfizer · benefits and harms in the same cohorts",
        *common,
        "20-week risk differences by outcome.",
        "First dose versus unvaccinated, including later doses, or second versus first dose only.",
        "Risk difference",
        "per million",
        method,
        limits,
        refs,
        rows,
    )
    text = " ".join(pdf("open-sup", 1).split())
    assert all(
        x in text
        for x in ["717 (974 to 1,087)", "780 (841 to 887)", "100 (105 to 123)"]
    )
    extra = [ref("open-sup", "Supplementary Table 1", 1)]
    add(
        "open-prior",
        "Adolescent admissions by prior infection",
        *common,
        "COVID-19 hospitalisation over 20 weeks.",
        "First dose versus unvaccinated.",
        "Risk difference",
        "per million",
        method,
        limits
        + " Estimates use subgroup-specific risk sets. Do not average or infer a subgroup effect.",
        refs[:3] + extra,
        [
            row(
                "12–15",
                "Pfizer",
                1,
                "0–20 weeks",
                v,
                l,
                h,
                "Supplementary Table 1",
                e,
                n,
                groups[0],
                prior=prior,
                health="Not clinically vulnerable",
                controlEvents=c,
                controlBase=n,
            )
            for prior, n, e, c, v, l, h in [
                ("No known infection", 328323, 33, 51, 142, -141, 425),
                ("Previous infection", 82137, 3, 3, 2, -84, 87),
            ]
        ],
    )
    find(
        "open",
        "A point estimate outside its own interval",
        "An adolescent test result fails an interval check.",
        "The supplement prints 717 positive tests per 10,000 for vaccinated adolescents with prior infection, followed by a 95% CI of 974 to 1,087. The same interval appears for the control estimate of 1,029. In those without prior infection, vaccinated emergency attendance (780) and unplanned admission (100) also fall below printed lower limits (841 and 105).",
        "A copied interval is plausible. Verify against original analysis output. Do not substitute an invented interval.",
        "These discrepancies concern tests and healthcare use. They do not establish a problem with the death counts or evidence of intent.",
        ["open", "open-prior"],
        extra,
    )


if __name__ == "__main__":
    baseline()
    france()
    french_long()
    clinical()
    youth()
    opensafely()
    (OUT / "review.json").write_text(
        json.dumps(
            {"sources": sources, "series": series, "findings": findings},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
