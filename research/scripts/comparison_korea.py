"""Recreate South Korean surveillance tables offline from archived PMC articles.

Requires Python 3.11+ and Poppler pdftotext. Source counts are never linked across
different cohorts. Case timing is retained as onset or death, as published.
"""

import json
import math
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/comparison"
OUT = ROOT / "data/comparison/korea.json"
HOST = "https://pmc-oa-opendata.s3.amazonaws.com/"
data = {"sources": [], "series": [], "findings": []}
studies = {}
products = ["Pfizer", "Moderna", "AstraZeneca"]
product = dict(
    zip(
        ["BNT162b2", "mRNA-1273", "ChAdOx1", "Ad26", "Total"],
        [*products, "Janssen", "Pooled"],
        strict=True,
    )
)


def extract(key, pmcid, study, journal, date, sup=None):
    slug = "korea-" + key
    pmc = f"PMC{pmcid}.1"
    xml = ET.parse(RAW / (slug + ".xml"))
    title = " ".join("".join(xml.find(".//article-title").itertext()).split())
    studies[key] = study + " " + date[:4]
    paths = {
        "": (slug + ".pdf", pmc + ".pdf", ""),
        "-xml": (slug + ".xml", pmc + ".xml", " · machine-readable tables"),
    }
    if sup:
        paths["-sup"] = (slug + "-sup." + sup.split(".")[-1], sup, " · supplement")
    for suffix, (filename, orig, label) in paths.items():
        assert (RAW / filename).stat().st_size > 10000
        data["sources"].append(
            {
                "id": slug + suffix,
                "title": title + label,
                "issuer": study + " · " + journal,
                "date": date,
                "file": filename,
                "url": HOST + pmc + "/" + orig,
            }
        )
    tables = [
        [
            [" ".join("".join(c.itertext()).split()) for c in r]
            for r in t.findall(".//tr")
        ]
        for t in xml.findall(".//table-wrap")
    ]
    return xml, tables


def ref(key, at, page=None):
    return {"id": "korea-" + key, "at": at, **({"page": page} if page else {})}


def add(
    key,
    title,
    outcome,
    denominator,
    measure,
    unit,
    interval,
    method,
    limitations,
    refs,
    rows,
):
    data["series"].append(
        {
            "id": "korea-" + key,
            "title": title,
            "study": studies[study],
            "country": "South Korea",
            "period": period,
            "population": population,
            "outcome": outcome,
            "denominator": denominator,
            "measure": measure,
            "unit": unit,
            "interval": interval,
            "method": method,
            "limitations": limitations,
            "refs": refs,
            "rows": rows,
        }
    )


def finding(key, title, summary, evidence, interpretation, limitations, ids, refs):
    data["findings"].append(
        {
            "id": "korea-" + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": ["korea-" + k for k in ids],
            "refs": refs,
        }
    )


def row(
    at,
    value,
    events=None,
    base=None,
    low=None,
    high=None,
    age="All ages",
    sex="Both",
    health="Mixed",
    prior="Unknown",
    product="Pooled",
    dose="Any",
    window="0–42",
    group="",
    note="",
):
    return locals()


def n(t):
    return int(t.split("(")[0].replace(",", "").replace(" ", ""))


def bounds(d, b):
    # Descriptive Wilson interval for the count, conditional on the published base.
    z = 1.959963984540054
    p = d / b
    mid = p + z * z / (2 * b)
    shift = z * math.sqrt(p * (1 - p) / b + z * z / (4 * b * b))
    low = 0 if not d else (mid - shift) / (1 + z * z / b)
    return 1e6 * low, 1e6 * (mid + shift) / (1 + z * z / b)


def reported(t):
    return [float(x) * 10 for x in re.findall(r"\d+(?:\.\d+)?", t)]


study = "myocarditis"
period = "26 Feb – 31 Dec 2021"
population = "Vaccinated people in the Korean registry, age bands starting at 12. Prior immunity and the population without underlying disease were unavailable. Reports with a positive COVID-19 test were excluded."
myo, tables = extract(
    study,
    10290868,
    "Cho et al.",
    "European Heart Journal",
    "2023-06-02",
    "ehad339_supplementary_data.docx",
)
main = ref(study, "Case definitions and denominators", 4)
tab3 = ref(study, "Table 3 and clinical course", 7)
supp = ref(study + "-sup", "Table S2 · fulminant cases")
machine = ref(study + "-xml", "Tables 2, 3 and 5")
age_ref = ref(study, "Table 2 · population by age and sex", 5)
method = "The expert committee reviewed suspected myocarditis within 42 days of vaccination, including day 0. Published incidence and intervals converted from per 100,000 to per million."
lim = "Reporting may miss events. Reviews did not always exclude every other cause. No background comparison or estimate restricted to people without conditions."
rows = []
for i, (k, b, d, t) in enumerate(tables[1][1:]):
    sex = ["Both", "Male", "Female"][i // 8]
    age = k.replace(" years", "").replace("≥ 70", "70+") if i % 8 else "All ages"
    v, l, h = reported(t)
    rows.append(
        row(
            f"Table 2 · {sex} · {age}",
            v,
            n(d),
            n(b),
            l,
            h,
            age=age,
            sex=sex,
            note="Sex-specific denominators conflict with the combined age row. Rates as printed."
            if i % 8
            else "",
        )
    )
assert len(rows) == 24
for i in [0, 8, 16]:
    for k in ["events", "base"]:
        assert sum(r[k] for r in rows[i + 1 : i + 8]) == rows[i][k]
for i in range(8):
    assert rows[i]["events"] == rows[i + 8]["events"] + rows[i + 16]["events"]
    assert (rows[i]["base"] == rows[i + 8]["base"] + rows[i + 16]["base"]) == (i == 0)
assert rows[9]["base"] + rows[17]["base"] == 2276726 and rows[1]["base"] == 2076259
add(
    "age",
    "Myocarditis by age and sex",
    "Expert-adjudicated vaccine-related myocarditis, fatal and nonfatal.",
    "Vaccinated people. All products and doses combined.",
    "Reported incidence",
    "per million",
    "95% CI",
    method,
    lim + " Male and female denominators do not reconcile within any age band.",
    [age_ref, main, machine],
    rows,
)

paragraphs = [
    " ".join("".join(p.itertext()).split()) for p in myo.findall(".//body//p")
]
text = next(s for s in paragraphs if s.startswith("From 26 February"))
den = {}
for i, x in enumerate(re.split(r"The second dose|A third dose", text), 1):
    for k, b in re.findall(
        r"(ChAdOx1|BNT162b2|mRNA-1273|Ad26)(?:\.COV2\.S)? \(n = ([\d ]+)\)", x
    ):
        den[product[k], str(i)] = n(b)
    den["Pooled", str(i)] = sum(v for (k, z), v in den.items() if z == str(i))
    assert f"{den['Pooled', str(i)]:,}".replace(",", " ") in x
assert [den["Pooled", str(i)] for i in range(1, 4)] == [44276704, 41084830, 18411821]
mix = next(s for s in paragraphs if "heterologous vaccination schemes" in s)
assert "ChAdOx1 followed by BNT162b2 (n = 1 789 915)" in mix
assert den["AstraZeneca", "2"] + 1789915 - den["AstraZeneca", "1"] == 1726797
conflict = "Second-dose product totals are ambiguous because the published counts and mixed schedules do not reconcile. Interpret as provisional."
rows = []
for t in tables[4][-5:]:
    brand = product[t[0]]
    assert n(t[1]) == sum(n(t[i]) for i in [3, 5, 7] if t[i] != "-")
    for idx, dose in enumerate(["Any", "1", "2", "3"]):
        d, rate = t[1 + 2 * idx : 3 + 2 * idx]
        if d == "-" or brand == "Janssen":
            continue
        v, l, h = reported(rate)
        b = den[brand, "1" if dose == "Any" else dose]
        note = (
            conflict
            if dose == "2" and brand != "Pooled"
            else "Overall rates use first-dose recipients as the published base. Schedules can mix products."
            if dose == "Any"
            else ""
        )
        rows.append(
            row(
                f"Table 5 · {t[0]} · dose {dose}",
                v,
                n(d),
                b,
                l,
                h,
                product=brand,
                dose=dose,
                note=note,
            )
        )
assert len(rows) == 15
add(
    "cases",
    "Myocarditis by product and dose",
    "Expert-adjudicated vaccine-related myocarditis, fatal and nonfatal.",
    "Dose recipients in Methods. The overall base is the first-dose count. Pooled rows include Janssen.",
    "Reported incidence",
    "per million",
    "95% CI",
    method
    + " The paper used Kaplan–Meier estimates, so rates can differ from simple count ratios.",
    lim + " " + conflict,
    [main, ref(study, "Table 5", 9), age_ref, machine],
    rows,
)


def describe(i, age, s, brand, dose, days, group, where, note):
    return row(
        f"{where} · case {i}",
        1,
        events=1,
        age=age,
        sex={"M": "Male", "F": "Female"}[s],
        product=product[brand],
        health="Unknown",
        dose=dose,
        window=str(days),
        group=group + " · case " + i,
        note=note,
    )


sudden = [
    describe(
        i,
        age,
        s,
        k,
        dose,
        days,
        "Sudden death",
        "Table 3",
        "Days from vaccination to death confirmed by autopsy review.",
    )
    for i, age, s, days, k, dose, _ in tables[2][1:]
]
assert len(sudden) == 8 and max(int(r["window"]) for r in sudden) == 6
assert [r["age"] for r in sudden].count("45") == 2
assert any("under 45 years" in p for p in paragraphs)
add(
    "sudden",
    "Sudden cardiac deaths · day of death",
    "Autopsy-confirmed myocarditis in sudden deaths attributed to vaccination by investigators. Window is the exact day of death.",
    "One reported case per row. No corresponding product × age × sex exposure totals.",
    "Count",
    "events",
    "Not reported",
    "Autopsies revealed eight cases that had not been clinically suspected. The age and day values come directly from Table 3.",
    "Unknown conditions or immunity cannot be assigned from the absence of details. These eight deaths are already included in the total of 21.",
    [tab3, ref(study, "Autopsy discussion", 9), machine],
    sudden,
)
with zipfile.ZipFile(RAW / "korea-myocarditis-sup.docx") as z:
    doc = ET.fromstring(z.read("word/document.xml"))
tr = doc.findall(".//{*}tbl")[1].findall(".//{*}tr")
fmdata = [
    [
        "".join(t.text or "" for t in c.findall(".//{*}t")).strip()
        for c in r.findall("{*}tc")
    ]
    for r in tr
]
assert "symptom" in fmdata[0][5].lower()
fulminant = [
    describe(
        i,
        age,
        s,
        k,
        dose,
        days,
        {
            "Dead": "Fatal",
            "Recovered discharge": "Recovered",
            "Heart Transplantation": "Transplant",
        }[outcome],
        "Table S2",
        f"Symptom onset on day {days}. Outcome at discharge: {outcome.lower()}. Exact death day unavailable.",
    )
    for i, age, s, k, dose, days, _, _, outcome in fmdata[1:]
]
dead = [r for r in fulminant if r["group"].startswith("Fatal")]
assert len(fulminant) == 36 and len(dead) == 13 and len(dead) + len(sudden) == 21
assert (
    sum(r["window"] == "0" for r in fulminant) == 5
    and sum(r["window"] == "0" for r in dead) == 2
)
assert sum(int(r["window"]) <= 13 for r in dead) == 10
add(
    "fulminant",
    "Fulminant myocarditis · day of symptom onset",
    "Rapidly progressive myocarditis, including death in hospital, recovery or transplant. Window is symptom onset in days.",
    "One case per row. The total of 36 includes all 13 in-hospital deaths in this subtype.",
    "Count",
    "events",
    "Not reported",
    "The supplement reports onset and discharge outcomes. Five cases began on day 0 and two of those patients died later in hospital.",
    "It is impossible to date these deaths from onset. Characteristics of the vaccinated population by health status were unavailable.",
    [supp, tab3, main],
    fulminant,
)
allfatal = dead + sudden
counter = Counter((r["product"], r["dose"]) for r in allfatal)
assert [[counter[k, str(d)] for d in range(1, 4)] for k in products] == [
    [4, 5, 1],
    [2, 3, 1],
    [2, 3, 0],
]
fatal = []
for k in ["Pooled", *products]:
    for d in ["Any", "1", "2", "3"] if k == "Pooled" else ["1", "2", "3"]:
        if (k, d) not in den and d != "Any":
            continue
        matched = [
            r
            for r in allfatal
            if k in ["Pooled", r["product"]] and d in ["Any", r["dose"]]
        ]
        total = len(matched)
        base = den[k, "1" if d == "Any" else d]
        label = "Table 3 and supplement S2 · " + k + " · dose " + d
        note = f"{sum(r in sudden for r in matched)} sudden deaths and {sum(r in dead for r in matched)} fulminant hospital deaths."
        if d == "2" and k != "Pooled":
            note += " " + conflict
        if d == "Any":
            note += " Per person with at least one dose, all products."
        fatal.append(
            row(
                label,
                1e6 * total / base,
                total,
                base,
                *bounds(total, base),
                product=k,
                dose=d,
                note=note,
            )
        )
assert len(fatal) == 12
add(
    "deaths",
    "Deaths among adjudicated myocarditis cases",
    "Eight sudden deaths confirmed by autopsy and 13 deaths in patients with fulminant myocarditis. The 42-day window applies to onset. The death date is unknown for the 13 hospital deaths.",
    "Recipients of the specified dose in Methods. The pooled any-dose row divides by 44,276,704 recipients of at least one dose, including Janssen.",
    "Observed rate",
    "per million",
    "95% Wilson CI",
    "Reconstructed counts from Table 3 and Table S2 sum to the article’s 21 deaths. We calculated crude rates and descriptive Wilson bounds using published dose totals. The intervals reflect sampling variation only.",
    "These are deaths in adjudicated cases. Neither excess deaths nor total vaccine-attributable mortality can be inferred. No healthy-only denominator. "
    + conflict,
    [main, tab3, supp, age_ref],
    fatal,
)

finding(
    "timing",
    "What happened in the first two weeks?",
    "Korean investigators identified 21 deaths among 480 adjudicated myocarditis cases in 44,276,704 vaccine recipients.",
    "Eight sudden deaths occurred 1–6 days after vaccination, five after Pfizer and three after Moderna. In 10 of the other 13 fatal cases symptoms began on days 0–13, including two on day 0.",
    "The 21 deaths include 10 Pfizer, 6 Moderna and 5 AstraZeneca cases. The overall observed rate was 0.47 per million people who received at least one dose.",
    "The hospital series records onset and discharge status only. The number of deaths on days 0–13 cannot be recovered. The study also lacks separate denominators by comorbidity and prior infection.",
    ["sudden", "fulminant", "deaths", "cases"],
    [tab3, supp, main],
)
finding(
    "age-check",
    "The age labels and denominators disagree",
    "The abstract describes all eight sudden deaths as occurring below age 45. Two Table 3 entries give age 45.",
    "Cases 3 and 5 both list age 45. In Table 2, the male and female denominators for ages 12–17 sum to 2,276,726, exceeding the combined row of 2,076,259 by 200,467. Every age band has a mismatch.",
    "The age-specific case counts and grand population totals reconcile. We preserved both published breakdowns and did not redistribute people.",
    "Different age cutoffs, reference dates or transcription errors are possible. The aggregate publication cannot resolve these differences.",
    ["age", "sudden"],
    [ref(study, "Abstract", 1), age_ref, tab3],
)
finding(
    "schedule",
    "Can the second-dose totals refer to actual products?",
    "The reported AstraZeneca dose totals and mixed schedules cannot all describe the same recipients under a simple product-by-dose interpretation.",
    "Methods gives 11,156,646 first and 11,093,528 second AstraZeneca doses. Results gives 1,789,915 AstraZeneca-to-Pfizer switches. The last two figures sum to 12,883,443, exceeding first doses by 1,726,797.",
    "Second doses might be grouped by initial product. The analysis flags the resulting product-specific second-dose rates as provisional.",
    "Resolving this requires counts by actual product sequence and a definition of how cases were assigned to products.",
    ["deaths", "cases"],
    [main, ref(study, "Mixed schedules", 5), ref(study, "Table 5", 9)],
)


study = "reports"
period = "26 Feb – 31 Oct 2021"
population = "South Korean vaccine safety reports covering 78,416,802 administered doses. The table includes people with underlying illnesses and lacks prior-infection strata."
paper, table = extract(
    study,
    8721273,
    "Hwang et al.",
    "Osong Public Health and Research Perspectives",
    "2021-12-21",
    "j-phrp-2021-0310-suppl1.pdf",
)
base_ref = ref(study, "Table 1 and death reviews", 3)
ana_ref = ref(study, "Table 3", 6)
s1 = ref(study + "-sup", "Table S1 · doses by age", 1)
rxml = ref(study + "-xml", "Tables 1–3")
brands = {
    "AstraZeneca vaccine": "AstraZeneca",
    "Pfizer-BioNTech": "Pfizer",
    "Moderna": "Moderna",
    "Janssen": "Janssen",
}
reports = []
dosecounts = {}
brand = "Pooled"
for i, t in enumerate(table[0]):
    if i < 3 or not t[1]:
        continue
    label = t[0]
    if label in brands:
        brand = brands[label]
    dose = label[0] if "dose" in label else "Any"
    age = label if 8 <= i <= 12 else "All ages"
    sex = label if i in (5, 6) else "Both"
    d, b = n(t[4]), n(t[1])
    dosecounts[brand, dose, age, sex] = b
    reports.append(
        row(
            f"Table 1 · {brand} · {label}",
            d * 1e6 / b,
            d,
            b,
            age=age,
            sex=sex,
            product=brand,
            dose=dose,
            window="Unspecified",
            note="Fatal reports from routine surveillance. Causality cannot be assumed.",
        )
    )
assert reports[0]["events"] == 835 and reports[0]["base"] == 78416802
for field in ("events", "base"):
    assert (
        sum(
            r[field] for r in reports if r["product"] != "Pooled" and r["dose"] == "Any"
        )
        == reports[0][field]
    )
    for k in products:
        assert sum(
            r[field] for r in reports if r["product"] == k and r["dose"] != "Any"
        ) == next(r[field] for r in reports if r["product"] == k and r["dose"] == "Any")
assert "2 cases of confirmed causality" in " ".join(paper.getroot().itertext())
add(
    "reports",
    "Suspected fatal adverse event reports",
    "Deaths reported as suspected adverse events by clinicians. These reports do not establish attribution.",
    "Administered doses through the cutoff. Pooled, sex and age rows include Janssen.",
    "Reporting rate",
    "per million",
    "Not reported",
    "Calculated reports per million doses. The report states no fixed lag or early-day exclusion for this table. Investigators reported two deaths judged causal at the time, one after Pfizer (myocarditis) and one after AstraZeneca (thrombosis with thrombocytopenia).",
    "These are neither complete counts of deaths after vaccination nor estimates of excess mortality. Follow-up and ascertainment differ. Reports can overlap with the later Korean myocarditis series. Do not combine counts.",
    [base_ref, rxml, ref(study, "Discussion · reporting limitations", 5)],
    reports,
)
admin = subprocess.check_output(
    ["pdftotext", "-layout", RAW / "korea-reports-sup.pdf", "-"], text=True
)
a = table[2]
ages = [t[0] for t in a[2:7]]
for label, k in brands.items():
    line = next(l for l in admin.splitlines() if l.strip().startswith(label))
    by_age = [n(x) for x in re.findall("[0-9,]+", line)]
    assert len(by_age) == 5 and sum(by_age) == dosecounts[k, "Any", "All ages", "Both"]
    for age, b in zip(ages, by_age, strict=True):
        dosecounts[k, "Any", age, "Both"] = b
rows = []
for j, k in enumerate(["AstraZeneca", "Pfizer", "Janssen", "Moderna", "Pooled"], 1):
    for idx in [0, *range(2, 7)] + ([8, 9] if k == "Pooled" else []):
        age = a[idx][0] if 2 <= idx <= 6 else "All ages"
        sex = a[idx][0] if idx in [8, 9] else "Both"
        b = dosecounts[k, "Any", age, sex]
        x = a[idx][j]
        d = (
            int(re.search(r"n=(\d+)", x)[1])
            if idx == 0
            else None
            if x == "NR"
            else n(x)
        )
        text = (
            "Table 3 gives NR. No numerical rate assigned."
            if d is None
            else "Denominator follows Table 1. The discussion reverses the sex-specific denominators."
            if sex != "Both"
            else ""
        )
        rows.append(
            row(
                f"Table 3 · {k} · {age} · {sex}",
                None if d is None else d * 1e6 / b,
                d,
                b,
                age=age,
                sex=sex,
                product=k,
                window="0",
                note=text,
            )
        )
    assert n(a[8][j]) + n(a[9][j]) == sum(
        n(a[z][j]) for z in range(2, 7) if a[z][j] != "NR"
    )
assert a[10][5] == "10 (0–1,200)" and n(a[11][5]) == 309
assert rows[-2]["base"] == 40018486 and rows[-2]["events"] == 320
assert rows[-1]["base"] == 38398316 and rows[-1]["events"] == 134
assert "38,398,316) compared" in " ".join(paper.getroot().itertext())
add(
    "anaphylaxis",
    "Confirmed anaphylaxis within 20 hours",
    "Brighton levels 1–3 among 1,278 evaluated reports of 1,400 suspected anaphylactic reactions. All 454 confirmed cases began in the first 1,200 minutes.",
    "All administered doses in each subgroup. Pooled totals include Janssen.",
    "Reporting rate",
    "per million",
    "Not reported",
    "Matched Table 3 counts to age-by-product doses from Table S1 and totals from Table 1. Day 0 means the first 24 elapsed hours. Median onset was 10 minutes, with 309 of 454 cases within 15 minutes.",
    "The tables cannot establish absolute rates for people with no prior medical conditions. Missing evaluations and incomplete reporting can affect estimates. This outcome measures anaphylaxis, irrespective of survival.",
    [base_ref, ana_ref, s1, rxml, ref(study, "Discussion · denominators by sex", 5)],
    rows,
)
finding(
    "rapid",
    "Anaphylaxis within minutes is visible in the Korean register",
    "Of 454 confirmed reactions, 309 began within 15 minutes. The paper’s discussion appears to swap the denominators for men and women.",
    "The discussion gives 8.3 per million for women and 3.3 for men. Using Table 1 and Table 3 gives 320 / 40,018,486 = 8.00 per million for women and 134 / 38,398,316 = 3.49 per million for men.",
    "Both calculations identify more reports per million doses among women. We retained the denominators from Table 1.",
    "The counts reflect reviewed reports. They cannot establish a causal difference between sexes or the frequency of fatal reactions.",
    ["anaphylaxis", "reports"],
    [base_ref, ana_ref, ref(study, "Sex-specific narrative", 5)],
)


study = "all"
period = "2021"
population = "Whole population, including vaccinated and unvaccinated people. No vaccination timing or underlying-disease restriction."
paper, table = extract(study, 10881009, "Jeong et al.", "PLOS ONE", "2024-02-21")
rows = []
for i, t in enumerate(table[5]):
    if i < 2 or not t[1]:
        continue
    k, obs, exp, ratio, ci = t
    o, e, v = [float(a.replace(",", "")) for a in [obs, exp, ratio]]
    assert abs(o / e - v) < 0.005
    sex = {"Men": "Male", "Women": "Female"}.get(k, "Both")
    age = k if i >= 7 else "All ages"
    low, high = map(float, re.findall(r"\d+\.\d+", ci))
    rows.append(
        row(
            "Table 6 · " + k,
            v,
            low=low,
            high=high,
            sex=sex,
            age=age,
            window="Calendar year",
            product="Unlinked",
            dose="Unknown",
            note=f"Observed {o:,.2f} vs expected {e:,.2f} deaths per 100,000 residents.",
        )
    )
assert len(rows) == 11 and rows[0]["value"] == 1.08 and rows[4]["age"] == "20–29"
assert "317,655" in " ".join(paper.getroot().itertext())
allref = ref(study, "Table 6", 8)
add(
    "all",
    "All-cause deaths compared with forecasts",
    "Observed deaths from any cause during 2021 compared with the projected background rate.",
    "Expected mortality projected from 2009–2019. The source compares calendar periods across the entire population.",
    "Observed / expected",
    "ratio",
    "95% CI",
    "The authors fitted time series models to pre-pandemic data. National mortality statistics for 2021 supplied the observed rates.",
    "The analysis has no individual vaccine exposure data or prior-infection strata. It cannot distinguish vaccination, infection, changes in care, demographics or forecast error.",
    [
        allref,
        ref(study, "Projection methods", 3),
        ref(study, "Limitations", 10),
        ref(study + "-xml", "Table 6"),
    ],
    rows,
)
finding(
    "forecast",
    "National mortality exceeded a forecast",
    "Korea recorded 317,655 deaths in 2021. Jeong and colleagues compared national mortality against a pre-pandemic projection.",
    "There were 618.81 deaths per 100,000 residents compared with 574.84 expected. The observed to expected ratio was 1.08 (95% CI 1.07–1.08). The ratio was 1.07 at ages 20–29, 0.93 at 40–49 and 1.16 at 80+.",
    "This is a population-wide deviation from a forecast. The authors did not link individual deaths to doses.",
    "The comparison cannot measure post-vaccination excess mortality, enhancement of COVID-19 or differences by product.",
    ["all"],
    [allref, ref(study, "Mortality interpretation", 9)],
)

study = "covid"
period = "Jan 2020 – Aug 2023"
population = "Reported deaths among confirmed COVID-19 cases during mandatory surveillance across South Korea, including pre-vaccine and later periods."
paper, table = extract(
    study, 12479710, "Choi et al.", "Public Health Weekly Report", "2024-05-16"
)
t1, t2, t3 = table[:3]
rows = []
assert t2[10][0] == t3[9][0] == "No"
for i, k in enumerate(["All ages", *[x[0].replace("≥80", "80+") for x in t1[8:17]]], 1):
    b = n(t3[1][i])
    d = n(t3[9][i])
    assert b == d + n(t3[8][i])
    if i > 1:
        assert b == n(t1[6 + i][1])
    rows.append(
        row(
            "Table 3 · No · " + k,
            100 * d / b,
            d,
            b,
            age=k,
            health="None recorded",
            product="Unlinked",
            dose="Unknown",
            window="Unspecified",
            note="Share of COVID-19 deaths. Condition-specific infection totals unavailable.",
        )
    )
assert (
    len(rows) == 10 and sum(r["events"] for r in rows[1:]) == rows[0]["events"] == 1521
)
assert sum(r["base"] for r in rows[1:]) == rows[0]["base"] == 35605
for i, k in enumerate(["2020", "2021", "2022", "Jan–Aug 2023"], 2):
    b, d = n(t2[2][i]), n(t2[10][i])
    assert b == d + n(t2[9][i])
    rows.append(
        row(
            "Table 2 · No · " + k,
            100 * d / b,
            d,
            b,
            health="None recorded",
            product="Unlinked",
            dose="Unknown",
            window="Unspecified",
            group=k,
            note="Year by press date. Age bands are separate pooled estimates.",
        )
    )
assert sum(r["events"] for r in rows[-4:]) == 1521
add(
    "covid-history",
    "COVID-19 deaths with no recorded condition",
    "Deaths among confirmed cases with no recorded underlying disease, after expert review excluding deaths judged unrelated.",
    "All recorded COVID-19 deaths in each age group or period, including people with underlying conditions.",
    "Death share",
    "%",
    "Not reported",
    "Reviewed deaths divided by all COVID-19 deaths within each stratum. Age and calendar periods are separate breakdowns. The period is labelled by month because the title ends 30 August and the tables end 31 August.",
    "No infection counts by comorbidity. A percentage of deaths cannot estimate fatality among infected people without conditions. The report does not publish health × vaccine × timing denominators.",
    [
        ref(study, "Table 1 · age totals", 15),
        ref(study, "Table 2 · by year", 16),
        ref(study, "Table 3 · by age", 17),
        ref(study, "Cause review and limitations", 20),
        ref(study + "-xml", "Tables 1–3"),
    ],
    rows,
)

for items in data.values():
    assert len({r["id"] for r in items}) == len(items)
for s in data["series"]:
    for r in s["rows"]:
        assert r["base"] is None or r["base"] > 0
        if r["low"] is not None:
            assert r["low"] <= r["value"] <= r["high"]
OUT.parent.mkdir(exist_ok=True, parents=True)
OUT.write_text(
    json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
    encoding="utf-8",
)
print(
    len(data["sources"]),
    len(data["series"]),
    sum(len(s["rows"]) for s in data["series"]),
    len(data["findings"]),
)
