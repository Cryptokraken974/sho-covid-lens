"""Extract published early post-vaccination safety estimates, retaining source windows and suppressions.

Run with Python 3.11+ and Poppler pdftotext against the archived XML, PDF and DOCX.
Patient-level data are unavailable. All model estimates come from the original authors.
"""

import json
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/comparison"
OUT = ROOT / "data/comparison/early.json"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"
MHRA = "https://assets.publishing.service.gov.uk/government/uploads/system/uploads/attachment_data/file/1093243/Coronavirus_vaccine_-_summary_of_Yellow_Card_reporting_DLP_13.07.2022.pdf"
sources = []
series = []
findings = []


def file(name):
    return RAW / ("early-" + name)


def source(key, name, title, issuer, date, url):
    assert file(name).is_file()
    sources.append(
        {
            "id": "early-" + key,
            "file": file(name).name,
            "title": title,
            "issuer": issuer,
            "date": date,
            "url": url,
        }
    )


def text(t):
    return " ".join("".join(t.itertext()).split())


def study(name, pmc, issuer, date, pdf=True):
    doc = ET.parse(file(name + ".xml"))
    assert doc.findtext('.//article-id[@pub-id-type="pmc"]') in (
        None,
        pmc.split(".")[0],
        pmc[3:].split(".")[0],
    )
    label = text(doc.find(".//article-title"))
    stem = S3 + pmc + "/" + pmc
    if pdf:
        source(name, name + ".pdf", label, issuer, date, stem + ".pdf")
    source(
        name + "-xml", name + ".xml", label + " · tables", issuer, date, stem + ".xml"
    )
    return [
        [[text(c) for c in r if c.tag in ("th", "td")] for r in t.findall(".//tr")]
        for t in doc.findall(".//table-wrap")
    ]


def supplement(name):
    with ZipFile(file(name)) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
    return [
        [
            [
                " ".join("".join(t.text or "" for t in c.findall(".//{*}t")).split())
                for c in r.findall("./{*}tc")
            ]
            for r in table.findall("./{*}tr")
        ]
        for table in doc.findall(".//{*}tbl")
    ]


def ref(id, at, page=None):
    return {"id": "early-" + id, "at": at, **({"page": page} if page else {})}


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
    assert rows
    series.append(
        {
            "id": "early-" + key,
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


def finding(key, title, summary, evidence, interpretation, limitations, ids, refs):
    findings.append(
        {
            "id": "early-" + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": ["early-" + i for i in ids],
            "refs": refs,
        }
    )


def row(
    age,
    product,
    dose,
    window,
    at,
    value,
    low=None,
    high=None,
    sex="Both",
    health="Mixed",
    prior="Mixed",
    group="",
    events=None,
    base=None,
    note="",
):
    assert low is None or 0 <= low <= value <= high, (at, value, low, high)
    return {
        "age": age,
        "sex": sex,
        "health": health,
        "prior": prior,
        "product": product,
        "dose": dose,
        "window": window,
        "group": group,
        "at": at,
        "value": value,
        "low": low,
        "high": high,
        "base": base,
        "events": events,
        "note": note,
    }


def numbers(s):
    a = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s.replace(" ", ""))]
    assert len(a) == 3, s
    return a


def deaths():
    t = study("xu", "PMC11238073.1", "Xu et al. · Vaccine", "2024-02-22")[4]
    assert len(t) == 20
    groups = [
        (
            "noncovid",
            "Non-COVID deaths",
            "Death without U07.1 as a recorded cause and outside 30 days of a diagnosis or positive test.",
        ),
        ("allcause", "All-cause deaths", "Death from any cause."),
        (
            "cardiac",
            "Cardiac deaths",
            "Underlying cardiac cause at six sites with cause-of-death information.",
        ),
        (
            "cardiac-restricted",
            "Cardiac deaths · restricted history",
            "Underlying cardiac cause at six sites, excluding those with pre-existing cancer or heart disease.",
        ),
        (
            "cardiac-other",
            "Non-COVID cardiac deaths",
            "Underlying cardiac cause at six sites excluding recorded COVID-19 deaths and deaths within 30 days of a diagnosis or positive test.",
        ),
        (
            "cardiac-other-restricted",
            "Non-COVID cardiac deaths · restricted history",
            "Underlying cardiac cause at six sites, excluding pre-existing cancer or heart disease, recorded COVID-19 deaths and deaths within 30 days of a diagnosis or positive test.",
        ),
    ]
    refs = [
        ref("xu", "Table 5", 16),
        ref("xu", "Death definitions", 4),
        ref("xu", "Risk intervals and deaths on vaccination day", 5),
        ref("xu-xml", "Table 5 · first two products"),
    ]
    for j, (key, label, end) in enumerate(groups):
        cells = []
        for start, product in [(2, "Pfizer"), (8, "Moderna")]:
            a = t[start + j]
            assert (
                a[1]
                .removesuffix("§")
                .startswith(
                    [
                        "non-COVID-19 mortality",
                        "all-cause mortality",
                        "cardiac-related mortality",
                        "cardiac-related mortality without",
                        "non-COVID-19 cardiac-related mortality",
                        "non-COVID-19 cardiac-related mortality without",
                    ][j]
                )
            )
            for i, v in enumerate(a[2:]):
                dose = str(i % 2 + 1)
                window = ("0–13", "0–27")[i // 2]
                cells.append(
                    row(
                        "12+",
                        product,
                        dose,
                        window,
                        f"Table 5 · {a[1]} · {product} dose {dose} · {window}",
                        *numbers(v),
                        health="No recorded cancer or heart disease"
                        if j in (3, 5)
                        else "Mixed",
                        prior="Unknown",
                    )
                )
        add(
            key,
            label + " · US mRNA",
            "Xu et al. 2024",
            "United States",
            "14 Dec 2020 – 11 Aug 2021",
            "Deaths at eight Vaccine Safety Datalink sites. Ages 12–15 entered from May 2021. Age and sex are pooled. Restricted analyses require at least one year of prior enrolment.",
            end,
            "Other time for the same people outside the specified risk interval. Unvaccinated deaths helped estimate calendar effects.",
            "IRR",
            "ratio",
            "Modified self-controlled case series accounting for death interrupting later vaccination, adjusted for month. Vaccination day counts. Dose 1 ends at dose 2 if earlier. The 14-day estimate is nested within the 28-day analysis.",
            "Acutely ill people may delay vaccination. This can lower the observed relative incidence without any immediate protective effect. Older adults dominate the deaths. Excluding two diagnoses leaves other comorbidities possible.",
            refs,
            cells,
        )
    assert series[1]["rows"][0]["value"] == 0.31
    finding(
        "selection",
        "Day zero counted in US mortality estimates",
        "The analysis included every day from vaccination through day 13 in its two-week exposure period.",
        "All-cause relative incidence after dose 1 was 0.31 (0.28–0.34) for Pfizer and 0.23 (0.20–0.26) for Moderna. After dose 2 it was 0.36 (0.32–0.40) and 0.39 (0.35–0.44).",
        "Deferral around severe illness can produce a short-term dip. The model found no aggregate increase but cannot rule out rare fatal events or determine how many deaths a vaccine caused.",
        "No age-by-sex estimates for the first two weeks. The restricted cardiac analysis excludes only cancer and heart disease.",
        ["allcause", "cardiac", "cardiac-restricted"],
        refs,
    )


def stowe():
    tables = study(
        "stowe", "PMC10286992.1", "Stowe et al. · PLOS Medicine", "2023-06-07"
    )
    source(
        "stowe-s2",
        "stowe-s2.docx",
        "S2 Appendix · supplementary tables A to H",
        "Stowe et al. · PLOS Medicine",
        "2023-06-07",
        S3 + "PMC10286992.1/pmed.1004245.s004.docx",
    )
    supp = supplement("stowe-s2.docx")
    assert "prior confirmed infection" in supp[6][0][3]
    assert "16-39 and male" in supp[0][21][3]

    def block(t, idx, age, sex, prior, side, address):
        data = []
        layout = [
            ("AstraZeneca", ["1", "2"]),
            ("Pfizer", ["1", "2", "Booster"]),
            ("Moderna", ["1", "2", "Booster"]),
        ]
        for p, doses in layout:
            assert t[idx][0].startswith(
                {"Pfizer": "BNT", "Moderna": "mRNA", "AstraZeneca": "ChAd"}[p]
            )
            for dose in doses:
                assert t[idx][-10].endswith(dose)
                for window in ["0–6", "7–13"]:
                    a = t[idx]
                    idx += 1
                    assert a[-9].replace(" to ", "–") == window
                    n, _py, v, _ = a[-8:][side * 4 : side * 4 + 4]
                    assert (v == "" and n.replace(" ", "") == "n<2") or (
                        v and int(n) >= 2
                    )
                    x = numbers(v) if v else (None, None, None)
                    data.append(
                        row(
                            age,
                            p,
                            dose,
                            window,
                            f"{address} · {age} · {sex} · {prior} · {p} dose {dose} · {window}",
                            *x,
                            sex=sex,
                            prior=prior,
                            events=int(n) if v else None,
                            note=""
                            if v
                            else "Fewer than two events. No estimate published.",
                        )
                    )
        return data

    myo = []
    prior = []
    for j in [0, 1]:
        sex = ["Male", "Female"][j]
        myo += block(tables[1], 4, ["16–39", "40+"][j], "Both", "Mixed", j, "Table 2")
        myo += block(tables[1], 25, "16+", sex, "Mixed", j, "Table 2")
        myo += block(
            supp[0], 3, ["16–24", "25–39"][j], "Both", "Mixed", j, "S2 Appendix · A"
        )
        myo += block(supp[0], 24, "16–39", sex, "Mixed", j, "S2 Appendix · A")
        prior += block(
            supp[6],
            3,
            "16–39",
            "Both",
            ["Previous infection", "No known infection"][j],
            j,
            "S2 Appendix · G",
        )
    common = ("Stowe et al. 2023", "England", "22 Feb 2021 – 6 Feb 2022")
    refs = [
        ref("stowe", "Methods · analysis periods", 6),
        ref("stowe", "Table 2 · age and sex", 10),
        ref("stowe-xml", "Table 2"),
        ref("stowe-s2", "S2 Appendix · Table A · younger adults"),
    ]
    method = "Self-controlled case series adjusted for four-week calendar periods and infection. Days 0–6 and 7–13 include the first two weeks exactly as tabled. The abstract says 7–14. The study specified p < 0.001 across multiple comparisons."
    den = "Other time for the same vaccinated individual outside risk windows. The authors modelled the 21 days before vaccination separately."
    pop = "Vaccinated people with a hospital admission. Each breakdown is a separate analysis. No restriction to people without comorbidities."
    add(
        "myocarditis",
        "Myocarditis admissions · age and sex",
        *common,
        pop,
        "Admission for myocarditis. Includes day of vaccination.",
        den,
        "IRR",
        "ratio",
        method,
        "Age and sex analyses overlap. Some are exploratory. Changes in testing and care-seeking can affect estimates. Very small numbers yield wide bounds. These are admissions, with no fatality estimate.",
        refs,
        myo,
    )
    rp = [
        ref("stowe-s2", "S2 Appendix · Table G"),
        ref("stowe", "Exploratory analysis", 6),
        ref("stowe", "Table G description", 17),
    ]
    add(
        "prior",
        "Heart inflammation admissions · prior infection",
        *common,
        pop,
        "Admission for myocarditis or pericarditis combined at ages 16–39.",
        den,
        "IRR",
        "ratio",
        method
        + " The exposure history uses previously confirmed SARS-CoV-2 infection.",
        "Infections missed by testing can enter the group with no known infection. Previous infection does not establish a particular level of immunity. These exploratory strata pool sexes. A difference between point estimates alone cannot establish an interaction.",
        rp,
        prior,
    )
    rates = []
    for idx in [*range(2, 9), *range(11, 16)]:
        label, n, ri, af, ca, doses, r = tables[3][idx]
        p = (
            "AstraZeneca"
            if "ChAd" in label
            else "Pfizer"
            if "BNT" in label
            else "Moderna"
        )
        sex = "Both" if idx < 9 else "Female" if "females" in label else "Male"
        age = "16–39" if idx < 9 else "16+"
        dose = label[5] if label.startswith("Dose") else "Booster"
        b = int(doses.replace(",", ""))
        v, lo, hi = numbers(r)
        # Reconstruct the rate and its printed bounds independently from Table 2
        # and the observed counts in Table 4. These intervals condition on n.
        match = next(
            x
            for x in myo
            if (x["age"], x["sex"], x["product"], x["dose"], x["window"])
            == (age, sex, p, dose, "0–6")
        )
        assert match["events"] == int(n) and match["value"] == float(ri)
        assert abs(1 - 1 / float(ri) - float(af)) < 0.001
        for field, printed in [("value", v), ("low", lo), ("high", hi)]:
            derived = (1 - 1 / match[field]) * int(n) * 1e6 / b
            assert abs(derived - printed) < 0.051, (label, field, derived, printed)
        rates.append(
            row(
                age,
                p,
                dose,
                "0–6",
                f"Table 4 · {label} · age {age}",
                v,
                lo,
                hi,
                sex=sex,
                events=int(n),
                base=b,
                note=f"{n} admissions observed. Estimated excess {ca} above baseline.",
            )
        )
    ar = [
        ref("stowe", "Table 4 · selected exposures", 13),
        ref("stowe", "Attributable risk method", 7),
        ref("stowe-xml", "Table 4"),
    ]
    add(
        "excess",
        "Estimated excess myocarditis admissions",
        *common,
        "Vaccinated residents in selected age and sex groups. All ages 16+ by sex overlap ages 16–39.",
        "Hospital admission for myocarditis in days 0–6.",
        "Per million administered doses, relative to the background model for the same cases.",
        "Excess risk",
        "per million",
        "Observed cases multiplied by the modelled attributable fraction and divided by doses. Only exposures with a raised relative incidence at p < 0.001 were tabulated.",
        "Observed event counts include expected cases. Published bounds vary the attributable fraction and leave the case count fixed, so they omit uncertainty in event counts. Unlisted strata have no estimate here.",
        ar,
        rates,
    )
    ir = []
    for idx in range(17, 21):
        label, n, _ri, af, ca, base, r = tables[3][idx]
        v, l, h = numbers(r)
        note = f"{n} observed, estimated excess {ca}."
        if idx == 18:
            assert (v, l, h) == (5.4, 5.6, 5.5)
            note += " Printed bounds 5.6 to 5.5 conflict with each other and the point estimate. Interval withheld."
            l = h = None
        ir.append(
            row(
                "16–39" if idx % 2 else "40+",
                "Infection",
                "N/A",
                "0" if idx <= 18 else "1–27",
                "Table 4 · " + label,
                v,
                l,
                h,
                events=int(n),
                base=int(base.replace(",", "")),
                note=note,
            )
        )
    add(
        "infection",
        "Estimated excess myocarditis admissions after a positive test",
        *common,
        "Residents with recorded positive tests, across vaccination histories.",
        "Myocarditis admission on the positive test date or 1–27 days later.",
        "Per million confirmed infections, relative to the self-controlled model baseline.",
        "Excess risk",
        "per million",
        "The authors estimated each attributable fraction separately, including unvaccinated people and separating the positive test date from later days.",
        "Routine testing on admission can generate a same-day association. The infection denominator misses undetected infections. Windows differ from the vaccine analyses. One confidence interval is internally inconsistent.",
        ar,
        ir,
    )
    finding(
        "prior",
        "What changes after a previous infection?",
        "In England, hospital admissions for myocarditis or pericarditis rose in the first week after dose 2 in both infection-history groups aged 16–39.",
        "Relative incidence with versus without prior confirmed infection was 2.47 (1.32–4.63) versus 4.45 (3.12–6.34) for Pfizer and 19.07 (8.62–42.19) versus 37.2 (22.18–62.38) for Moderna.",
        "The estimates compare each group with its own baseline. This outcome concerns heart inflammation. Evaluating enhanced COVID-19 would require infection severity outcomes.",
        "Sex and comorbidity were not jointly stratified. These estimates do not establish that prior infection modified the effect.",
        ["prior"],
        rp,
    )
    finding(
        "bounds",
        "Two inconsistencies in the English report",
        "Stowe’s abstract describes days 7–14. The methods and tables use 7–13. A separate infection result has impossible confidence bounds.",
        "Table 4 prints 5.4 excess myocarditis admissions per million on the test date at ages 40+, with bounds 5.6 to 5.5.",
        "We use 0–6 and 7–13 as tabulated and retain the infection point estimate without the invalid bounds.",
        "The paper alone cannot determine what caused the discrepancies.",
        ["myocarditis", "infection"],
        [ref("stowe", "Abstract", 1), *refs[:2], ar[0]],
    )


def vsd():
    t = study(
        "vax",
        "PMC9578536.2",
        "Goddard et al. · Annals of Internal Medicine",
        "2022-10-04",
        pdf=False,
    )[0]
    assert len(t) == 22
    cells = []
    for line in t[2:]:
        if line[0].startswith(("Moderna", "Pfizer")):
            product = line[0].split()[0]
        elif ", age" in line[0]:
            sex = line[0].split(",")[0]
        else:
            age = line[0].split()[0]
            for j, dose in enumerate(["1", "2", "Booster"]):
                n, b = map(int, line[1 + 2 * j].replace(" ", "").split("/"))
                v, lo, hi = numbers(line[2 + 2 * j])
                diff = abs(v - n * 1e6 / b)
                # The source rounds two values just above a single-rounding boundary.
                assert diff < 0.05 or (n, b, v) in {(5, 207073, 24.2), (1, 259780, 3.9)}
                note = (
                    f"Printed point estimate retained. Direct division gives {n * 1e6 / b:.4f} per million."
                    if diff > 0.05
                    else ""
                )
                cells.append(
                    row(
                        age,
                        product,
                        dose,
                        "0–7",
                        f"Table · {product} · {sex} · {age} · dose {dose}",
                        v,
                        lo,
                        hi,
                        events=n,
                        base=b,
                        sex=sex,
                        note="A zero count cannot establish zero risk."
                        if not n
                        else note,
                    )
                )
    for d, b, n in [("1", 3562311, 18), ("2", 3430029, 119), ("Booster", 1848723, 39)]:
        assert sum(r["base"] for r in cells if r["dose"] == d) == b
        assert sum(r["events"] for r in cells if r["dose"] == d) == n
    refs = [
        ref(
            "vax-xml",
            "Table · all age, sex, dose and product rows, footnotes and Results",
        )
    ]
    add(
        "vsd",
        "Verified heart inflammation · age and sex",
        "Goddard et al. 2022",
        "United States",
        "14 Dec 2020 – 20 Aug 2022",
        "Eight Vaccine Safety Datalink sites. Adult primary series through May 2022, ages 5–17 through August 2022. First boosters from September 2021. Cases with infection identified in the preceding 30 days were excluded. Earlier infections were allowed.",
        "Physician-confirmed or probable myocarditis, pericarditis or myopericarditis with onset on days 0–7, identified in emergency and inpatient care.",
        "Per million doses in that product, sex, age and dose group. No unvaccinated comparison arm.",
        "Observed rate",
        "per million",
        "Verified using medical records and CDC definitions. Codes screened on days 1–98. Review could move symptom onset to vaccination day. Doses and events reconcile to the published totals.",
        "Day-zero-only care could be missed, as could outpatient diagnoses. The eight-day symptom window includes background events. These are observed events, not causal excess or deaths. The VSD network also contributed to the US mortality analysis.",
        refs,
        cells,
    )


def canada():
    tabs = study("can", "PMC9130641.1", "Abraham et al. · Vaccine", "2022-05-25")
    cells = []
    for t, sex, table in [(tabs[1], "Male", "2a"), (tabs[2], "Female", "2b")]:
        for age, p, dose, n, b, observed, expected, excess, rate, fraction in t[1:]:
            n = int(n)
            b = int(b.replace(",", ""))
            product = {"BNT162b2": "Pfizer", "mRNA-1273": "Moderna"}[p]
            v, lo, hi = [round(q * 10, 3) for q in numbers(rate)]
            assert abs(n - float(expected) - float(excess)) < 0.011
            assert abs(v - float(excess) * 1e6 / b) < 0.055
            cells.append(
                row(
                    age,
                    product,
                    dose,
                    "≤7",
                    f"Table {table} · {age} · {p} · dose {dose}",
                    v,
                    lo,
                    hi,
                    sex=sex,
                    prior="Unknown",
                    events=n,
                    base=b,
                    note=f"{n} reports, {expected} expected cases from historical data.",
                )
            )
    assert sum(r["events"] for r in cells) == 372
    for product, total in [("Pfizer", 13682793), ("Moderna", 5658322)]:
        assert sum(r["base"] for r in cells if r["product"] == product) == total
    refs = [
        ref("can", "Doses by vaccine · Results", 5),
        ref("can", "Table 2a · men", 7),
        ref("can", "Table 2b · women", 8),
        ref("can-xml", "Tables 2a–2b"),
    ]
    add(
        "canada",
        "Heart inflammation reports above historical baseline",
        "Abraham et al. 2022",
        "Canada",
        "Dec 2020 – Mar 2022",
        "Age 18–39, reports completed by 18 March, doses counted through 13 March. First and second doses.",
        "Reported myocarditis or pericarditis meeting Brighton levels 1–3. Onsets beyond 7 days or without known timing were excluded.",
        "Per million administered doses minus expected cases per million based on age- and sex-specific 2015–19 background rates.",
        "Excess risk",
        "per million",
        "Tables 2a–b rates converted from per 100,000 by multiplying by 10. The paper describes seven days of person-time and excludes reports with onset beyond day 7. It gives no separate same-day count.",
        "Passive reports and historical hospital diagnoses use different ascertainment. Canadian background coverage was incomplete. These estimates depend on historical comparability. Do not equate reports with fatal outcomes or combine this window with days 0–6.",
        refs,
        cells,
    )
    finding(
        "canada",
        "Canadian dose totals differ across tables and text",
        "The 372 reports reconcile across the sex and age tables, while 28,932 doses are unallocated.",
        "Tables 2a–b sum to 13,682,793 Pfizer and 5,658,322 Moderna doses compared with 13,702,140 and 5,667,907 in Results. The respective differences are 19,347 and 9,585.",
        "We use the table denominators for each stratum. Missing demographic information is one possible explanation.",
        "The paper alone cannot identify the records behind this gap or determine the direction of any bias.",
        ["canada"],
        refs,
    )


def wales():
    t = study(
        "wales", "PMC9524320.1", "Torabi et al. · Scientific Reports", "2022-09-30"
    )[1]
    assert len(t) == 163
    cells = []
    for i in range(7):
        a = t[2 + i * 23 : 2 + (i + 1) * 23]
        name = a[0][0]
        assert "Moderna Half dose booster" in a[17]
        for d, start in [("1", 3), ("2", 8), ("3", 13), ("Booster", 19)]:
            for j, w in enumerate(["0–7", "8–14", "15–21", "22–28"]):
                x = a[start + j]
                assert x[0].startswith(w)
                for k, p in [
                    (1, "Moderna" if d == "Booster" else "AstraZeneca"),
                    (3, "Pfizer"),
                ]:
                    n, v = x[k : k + 2]
                    note = []
                    if n.startswith("<"):
                        note.append(f"Count suppressed ({n}).")
                    if v == "–" or "Inf" in v:
                        nums = (None, None, None)
                        note.append("No finite estimate published.")
                    else:
                        nums = numbers(v)
                    if p == "Moderna":
                        note.append("Half dose booster.")
                    cells.append(
                        row(
                            "16+",
                            p,
                            d,
                            w,
                            f"Table 2 · {name} · {p} · {d} · {w}",
                            *nums,
                            events=int(n) if n.isdigit() else None,
                            group=name,
                            note=" ".join(note),
                        )
                    )
    add(
        "wales",
        "Clotting and bleeding diagnoses · four intervals",
        "Torabi et al. 2022",
        "Wales",
        "7 Dec 2020 – 31 Dec 2021",
        "People aged 16+ with a first event in linked Welsh records. People with a recorded event the previous year were excluded.",
        "First diagnosis of each listed outcome in primary or hospital data. Third doses and boosters are distinct.",
        "Baseline time for the same cases before vaccination, with a 14-day pre-dose clearance period modelled separately, or ≥29 days after dosing.",
        "IRR",
        "ratio",
        "Self-controlled case series using conditional logistic regression and duration offsets. The first interval is labelled days 0–7 and the next 8–14. We retain all four published labels through day 28.",
        "Time-varying health can influence vaccination dates. Multiple outcomes and sparse groups raise uncertainty. A broad clotting or bleeding diagnosis differs from thrombosis with low platelets. The study describes 28 days of follow-up but its printed intervals span 29 inclusive days.",
        [
            ref("wales", "Methods and exposure", 2),
            ref("wales", "Table 2 · first page", 7),
            ref("wales-xml", "Table 2 · vaccine intervals"),
        ],
        cells,
    )


def yellow_card():
    source(
        "uk",
        "uk.pdf",
        "Summary of Yellow Card reporting · December 2022 edition",
        "UK MHRA",
        "2022-12-01",
        MHRA,
    )
    pages = subprocess.check_output(
        ["pdftotext", "-layout", file("uk.pdf"), "-"], text=True
    ).split("\f")
    assert "Published 1 December 2022" in pages[0]
    body = " ".join(pages[26].split())
    assert all(
        i in body
        for i in (
            "445 cases",
            "Fifty-one",
            "81 deaths, six",
            "24.9 million",
            "24.1 million",
            "15.9 per million",
            "21.8 per million",
            "11.3 per million",
            "2.1 cases per million",
            "1.0 per million",
        )
    )
    refs = [
        ref(
            "uk",
            "Thrombosis with concurrent thrombocytopenia · denominators and second-dose counts",
            27,
        ),
        ref("uk", "Table 6 · age", 28),
        ref("uk", "Tables 6–7 · age, sex and other products", 29),
    ]
    common = (
        "MHRA 2022",
        "United Kingdom",
        "9 Dec 2020 – 23 Nov 2022",
        "UK Yellow Card reports of major clots with low platelets. No restriction by comorbidity or infection history.",
    )
    limits = "Passive reports can miss events and include unrelated cases. Follow-up differed by dose and age. There is no fixed time-to-onset window. Do not compare these reporting rates directly to infection fatality."

    def cell(a, d, v, n, b, note=""):
        return row(
            a,
            "AstraZeneca",
            d,
            "All reports",
            f"Page 27 · {a} · dose {d}",
            v,
            base=b,
            events=n,
            health="Unknown",
            prior="Unknown",
            note=note,
        )

    rates = [
        cell(
            "All ages",
            "1 or unknown",
            15.9,
            394,
            24900000,
            "Published rate. Rounded doses give 15.82 per million by direct division.",
        ),
        cell("All ages", "2", 2.1, 51, 24100000),
        cell("18–49", "1 or unknown", 21.8, None, 8500000),
        cell("50+", "1 or unknown", 11.3, None, 16400000),
        cell("18–49", "2", 1.0, None, 8000000),
        cell("50+", "2", 2.1, None, 16100000),
    ]
    add(
        "tts",
        "Clots with low platelets · AstraZeneca",
        *common,
        "Suspected thrombosis with thrombocytopenia (TTS), including both cerebral and other major clots.",
        "Per million estimated UK doses by age and dose group. Unknown dose was grouped with first dose.",
        "Reporting rate",
        "per million",
        "Published MHRA rates. Of 445 reports, 51 followed dose 2. Denominators in the paper are rounded to the nearest 100,000.",
        limits,
        refs,
        rates,
        "Not reported",
    )
    fatal = [
        cell(
            "All ages",
            r["dose"],
            n * 1e6 / r["base"],
            n,
            r["base"],
            "Calculated from fatal reports and rounded dose totals. This is not an all-cause mortality rate.",
        )
        for r, n in zip(rates[:2], (75, 6), strict=True)
    ]
    add(
        "tts-fatal",
        "Fatal clot reports per dose · AstraZeneca",
        *common,
        "Reports of thrombosis with low platelets and a fatal outcome. Individual attribution is not established by this table.",
        "Per million estimated UK doses, using first doses for first or unknown reports and second doses for second-dose reports.",
        "Reporting rate",
        "per million",
        "Of 81 fatal TTS reports, six followed dose 2. We grouped the remaining 75 with first or unknown doses as in the regulator’s reporting convention. Dose totals are rounded.",
        limits,
        refs,
        fatal,
        "Not reported",
    )
    reports = []
    for k, raw, dim in [
        (6, pages[27] + pages[28].split("Table 7:")[0], "Age"),
        (7, pages[28].split("Table 7:")[1], "Sex"),
    ]:
        cells = re.findall(
            r"^\s*(\d+-\d+|Male|Female|Unknown|Total)\s+(\d+)\s+(\d+)\s*$",
            raw,
            re.MULTILINE,
        )
        assert cells[-1] == ("Total", "445", "81")
        assert sum(int(x[1]) for x in cells[:-1]) == 445
        assert sum(int(x[2]) for x in cells[:-1]) == 81
        for s, b, n in cells[:-1]:
            b, n = int(b), int(n)
            age = s.replace("-", "–") if k == 6 else "All ages"
            sex = s if k == 7 and s != "Unknown" else "Both"
            reports.append(
                row(
                    age,
                    "AstraZeneca",
                    "Any",
                    "All reports",
                    f"Table {k} · {s}",
                    100 * n / b,
                    sex=sex,
                    base=b,
                    events=n,
                    prior="Unknown",
                    health="Unknown",
                    group=dim if s != "Unknown" else "Unknown " + dim.lower(),
                )
            )
    assert (
        "33 cases" in pages[28]
        and "four deaths" in pages[28]
        and "8 cases" in pages[28]
        and "one death" in pages[28]
    )
    for p, n, b in [("AstraZeneca", 81, 445), ("Pfizer", 4, 33), ("Moderna", 1, 8)]:
        reports.append(
            row(
                "All ages",
                p,
                "Any",
                "All reports",
                f"Page 29 · {p} total",
                100 * n / b,
                base=b,
                events=n,
                health="Unknown",
                prior="Unknown",
                group="Total",
            )
        )
    add(
        "tts-reports",
        "Fatal fraction among suspected clot reports",
        *common,
        "Fatal outcomes among reports of clots with low platelets.",
        "Reports for that product or subgroup. The denominator here is the number of submitted TTS reports, not the number of vaccine recipients.",
        "Report fatality",
        "%",
        "Recalculated percentages. Age, sex and product totals are overlapping views. Unknown data are retained separately. The sex and age breakdowns are available only for AstraZeneca.",
        "These proportions cannot quantify risk per dose, determine attribution or rank vaccines. Reporting thresholds may change after a safety warning.",
        refs,
        reports,
        "Not reported",
    )
    finding(
        "clots",
        "Fatal clot reports after AstraZeneca",
        "The UK regulator received 445 reports of major clots with low platelets after AstraZeneca. Of these, 81 had a fatal outcome.",
        "Six fatal reports followed dose 2. The remaining 75 divided by 24.9 million first doses give about 3.01 fatal reports per million first or unknown doses. Six reports over 24.1 million second doses give about 0.25 per million.",
        "These crude reporting rates preserve fatal outcomes, with the denominator and dose assignment visible. The 81 of 445 share describes reported cases.",
        "Reporting is incomplete. Vaccination-to-onset days and health history are unavailable for these age and sex breakdowns. A death in a report need not have been caused by vaccination.",
        ["tts", "tts-fatal", "tts-reports"],
        refs,
    )


if __name__ == "__main__":
    deaths()
    stowe()
    vsd()
    canada()
    wales()
    yellow_card()
    for field, items in [
        ("sources", sources),
        ("series", series),
        ("findings", findings),
    ]:
        assert len({i["id"] for i in items}) == len(items), field
    ids = {s["id"] for s in sources}
    assert ids == {r["id"] for s in series for r in s["refs"]}
    for d in series:
        assert len(d["rows"]) == len(
            {
                tuple(
                    r[k]
                    for k in (
                        "age",
                        "sex",
                        "health",
                        "prior",
                        "product",
                        "dose",
                        "window",
                        "group",
                    )
                )
                for r in d["rows"]
            }
        ), d["id"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {"sources": sources, "series": series, "findings": findings},
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        )
        + "\n"
    )
    print(len(sources), len(series), sum(len(s["rows"]) for s in series), len(findings))
