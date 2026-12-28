"""Reproduce the two English cohort extracts from the archived PMC editions.

Requires Python 3.11+ and Poppler pdftotext -layout. No patient data.
The extraction assumes these specific table layouts and rejects changed shapes.
"""

import json
import math
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/fatality"
OUT = ROOT / "data/fatality/conditions.json"
PREFIX = "conditions-"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com/"
O = "Williamson et al. · OpenSAFELY"
Q = "Hippisley-Cox et al. · QCOVID4"
ORIGINS = [
    (
        "open.pdf",
        "OpenSAFELY · risk factors for COVID-19 death, author manuscript",
        "Williamson et al. · Nature",
        "2020-07-08",
        "PMC7611074.1/PMC7611074.1.pdf",
    ),
    (
        "open.xml",
        "OpenSAFELY · machine-readable article and tables",
        "Williamson et al. · Nature",
        "2020-07-08",
        "PMC7611074.1/PMC7611074.1.xml",
    ),
    (
        "q.pdf",
        "QCOVID4 · outcomes after a positive test in the Omicron wave",
        "Hippisley-Cox et al. · BMJ",
        "2023-06-21",
        "PMC10282241.1/PMC10282241.1.pdf",
    ),
    (
        "q.xml",
        "QCOVID4 · machine-readable article and tables",
        "Hippisley-Cox et al. · BMJ",
        "2023-06-21",
        "PMC10282241.1/PMC10282241.1.xml",
    ),
    (
        "q-supp.pdf",
        "QCOVID4 · supplementary tables and figures",
        "Hippisley-Cox et al. · BMJ",
        "2023-06-21",
        "PMC10282241.1/hipj072976.ww.pdf",
    ),
]
SOURCES = [
    {
        "id": PREFIX + name.replace(".pdf", "").replace(".xml", "-xml"),
        "file": PREFIX + name,
        "url": S3 + path,
        "issuer": issuer,
        "date": date,
        "title": title,
    }
    for name, title, issuer, date, path in ORIGINS
]


def check(test, message):
    if not test:
        raise ValueError(message)


def ref(key, at, page=None):
    item = {"id": PREFIX + key, "at": at}
    if page is not None:
        item["page"] = page
    return item


def pdf(key):
    text = subprocess.run(
        ["pdftotext", "-layout", RAW / (PREFIX + key + ".pdf"), "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [
        "\n".join(
            " ".join(
                unicodedata.normalize(
                    "NFC", s.replace("ﬁ", "fi").replace("ﬂ", "fl")
                ).split()
            )
            for s in page.splitlines()
        )
        for page in text.split("\f")
    ]


def xml(key, table):
    doc = ET.parse(RAW / (PREFIX + key + ".xml"))
    root = doc.find(f'.//table-wrap[@id="{table}"]')
    return [["".join(x.itertext()).strip() for x in r] for r in root.findall(".//tr")]


def count(s):
    if s == "*":
        return None
    return int(re.sub(r"[,\s]", "", s.split("(")[0]))


def risk(deaths, base):
    # Descriptive Wilson interval for the observed fraction over available follow-up.
    if deaths is None or base is None:
        return None, None, None
    check(0 <= deaths <= base and base > 0, "invalid numerator")
    z = 1.959963984540054
    p = deaths / base
    center = (p + z * z / (2 * base)) / (1 + z * z / base)
    delta = (
        z
        * math.sqrt(p * (1 - p) / base + z * z / (4 * base * base))
        / (1 + z * z / base)
    )
    return 100 * p, 100 * max(0, center - delta), 100 * min(1, center + delta)


def row(condition, at, values, age="18+", sex="Both", deaths=None, base=None, note=""):
    value, low, high = values
    return {
        "age": age,
        "sex": sex,
        "condition": condition,
        "value": value,
        "low": low,
        "high": high,
        "deaths": deaths,
        "base": base,
        "at": at,
        "note": note,
    }


O_NUM = "Death with U07.1 or U07.2 anywhere on the certificate by 6 May 2020. Deaths from other causes end follow-up."
O_BASE = (
    "All eligible patients in the relevant stratum, regardless of infection or testing."
)
Q_NUM = "Death mentioning COVID-19 on the certificate or any death within 28 days of a positive test. Follow-up to death or 30 June 2022."
Q_BASE = "Adults with a positive SARS-CoV-2 test in this stratum. Observation starts at the first positive test in the study period."
O_POP = "17,278,392 adults aged 18+ in English primary care with ≥1 year of history. Before vaccination."
Q_POP = "1,297,922 adults aged 18–100 testing positive in model development practices. Mixed vaccination status and prior infections."
O_LIMIT = "The hazard combines acquiring infection and subsequent illness. Associations can reflect exposure, shielding, treatment or frailty. Proportional hazards failed in the main model."
Q_LIMIT = "Testing was selective. A positive test does not establish cause of death. Calendar time, vaccine eligibility and unrecorded infection can confound associations."
R_METHOD = "Deaths divided by people in each stratum during observed follow-up. We calculated descriptive 95% Wilson intervals without adjustment for practice clustering."
R_LIMIT = "Conditions overlap. Crude percentages reflect the age and risk mix of each group. Do not add rows or compare them as causal effects."
O_REFS = [
    ref("open", "Study population, outcomes and covariates, pp. 8–10", 8),
    ref("open", "Analysis, missing values and ethnicity, pp. 10–11", 10),
]
Q_REFS = [
    ref("q", "Cohort and outcome definitions", 2),
    ref("q", "Predictors and model specification", 4),
]
O_HR = "Cox regression stratified by region, age spline except for age bands. "
O_METHOD = (
    O_HR
    + "Adjusted jointly for age, sex, BMI, smoking, deprivation and coexisting conditions. Ethnicity came from a separate model restricted to recorded ethnicity."
)
Q_METHOD = "Separate Cox models for women and men, adjusted for age, BMI, deprivation, ethnicity, vaccination, prior infection and selected clinical predictors. Missing covariates imputed. Each binary condition compares presence with absence unless specified."


def series(key, title, rows, method, limits, refs, hr=False, q=False, validation=False):
    return {
        "id": PREFIX + key,
        "title": title,
        "study": Q if q else O,
        "country": "England",
        "period": "11 Dec 2021 – 31 Mar 2022 entry, follow-up through 30 Jun 2022"
        if q
        else "1 Feb – 6 May 2020",
        "population": (
            "145,397 adults aged 18–100 testing positive in separate validation practices. Mixed vaccination status and prior infections."
            if validation
            else Q_POP
        )
        if q
        else O_POP,
        "numerator": Q_NUM if q else O_NUM,
        "denominator": Q_BASE if q else O_BASE,
        "measure": "HR" if hr else ("CFR" if q else "Population risk"),
        "unit": "ratio" if hr else "%",
        "interval": "95% CI" if hr else "95% Wilson CI",
        "method": method,
        "limitations": limits,
        "refs": refs,
        "rows": rows,
    }


AGES = ["18–39", "40–49", "50–59", "60–69", "70–79", "80+"]
OPEN_NAMES = {
    10: "BMI <18.5",
    11: "BMI 18.5–24.9",
    12: "BMI 25–29.9",
    13: "BMI 30–34.9",
    14: "BMI 35–39.9",
    15: "BMI ≥40",
    16: "BMI unrecorded",
    17: "Never smoked",
    18: "Former smoker",
    19: "Current smoker",
    20: "Smoking unrecorded",
    21: "Ethnicity · White",
    22: "Ethnicity · Mixed",
    23: "Ethnicity · South Asian",
    24: "Ethnicity · Black",
    25: "Ethnicity · Other",
    26: "Ethnicity unrecorded",
    27: "Deprivation quintile 1 (least)",
    28: "Deprivation quintile 2",
    29: "Deprivation quintile 3",
    30: "Deprivation quintile 4",
    31: "Deprivation quintile 5 (most)",
    32: "Blood pressure · normal",
    33: "Blood pressure · elevated",
    34: "Blood pressure · high stage 1",
    35: "Blood pressure · high stage 2",
    36: "Blood pressure unrecorded",
    37: "High blood pressure or hypertension",
    38: "Chronic respiratory disease excluding asthma",
    39: "Asthma · no recent oral steroids",
    40: "Asthma · recent oral steroids",
    41: "Chronic heart disease",
    42: "Diabetes · HbA1c <58 mmol/mol",
    43: "Diabetes · HbA1c ≥58 mmol/mol",
    44: "Diabetes · HbA1c unrecorded",
    45: "Non-blood cancer · <1 year",
    46: "Non-blood cancer · 1–4.9 years",
    47: "Non-blood cancer · ≥5 years",
    48: "Blood cancer · <1 year",
    49: "Blood cancer · 1–4.9 years",
    50: "Blood cancer · ≥5 years",
    51: "Kidney function · eGFR 30–<60",
    52: "Kidney function · eGFR <30",
    53: "Kidney dialysis",
    54: "Liver disease",
    55: "Stroke or dementia",
    56: "Other neurological disease",
    57: "Organ transplant",
    58: "Asplenia",
    59: "Rheumatoid arthritis, lupus or psoriasis",
    60: "Other immunosuppressive condition",
}
OPEN_NOTES = {
    15: "Classification follows the Methods definition of class III obesity.",
    37: "Coded hypertension or latest blood pressure ≥140 systolic or ≥90 diastolic.",
    38: "Includes COPD, fibrosing lung disease, bronchiectasis and cystic fibrosis.",
    39: "No oral corticosteroids in the previous year.",
    40: "Oral corticosteroids in the previous year.",
    41: "Includes heart failure, coronary disease and severe valve or congenital disease.",
    55: "Includes stroke, transient ischaemic attack and dementia.",
    56: "Includes Parkinson’s disease, cerebral palsy and several neuromuscular disorders.",
    58: "Includes splenectomy, splenic dysfunction and sickle cell disease.",
    60: "Includes HIV, permanent immunodeficiency, recent aplastic anaemia or temporary immunodeficiency.",
}
for i in range(42, 45):
    OPEN_NOTES[i] = "Most recent HbA1c within 15 months before baseline."
for i in range(45, 51):
    OPEN_NOTES[i] = (
        "Time since first diagnosis. Table 1 labels the middle group 1–4.9 years. Methods use 2–<5 years. The oldest band follows Methods."
    )
for i in (51, 52):
    OPEN_NOTES[i] = (
        "Estimated filtration rate in mL/min/1.73 m² using the latest creatinine."
    )


def open_data():
    raw = xml("open", "T1")
    hr = xml("open", "T2")
    paper = pdf("open")
    check(len(raw) == 61 and len(hr) == 52, "OpenSAFELY table size")
    # Match the raw table in source order. The first 9 entries describe cohort, age and sex.
    risk_rows = []
    for i, (_, _, n, d) in enumerate(raw[1:], 1):
        age = AGES[i - 2] if 2 <= i <= 7 else "18+"
        sex = {8: "Female", 9: "Male"}.get(i, "Both")
        page = 24 if i <= 36 else 25
        base, deaths = count(n), count(d)
        check(n + " " + d in paper[page - 1], ("OpenSAFELY counts", i, n, d))
        risk_rows.append(
            row(
                OPEN_NAMES.get(i, "All"),
                f"Table 1 · p. {page} · data row {i}",
                risk(deaths, base),
                age,
                sex,
                deaths,
                base,
                OPEN_NOTES.get(i, ""),
            )
        )
    check(
        (risk_rows[0]["base"], risk_rows[0]["deaths"]) == (17278392, 10926),
        "OpenSAFELY totals",
    )
    for start, end in [
        (2, 7),
        (8, 9),
        (10, 16),
        (17, 20),
        (21, 26),
        (27, 31),
        (32, 36),
    ]:
        for field in ("base", "deaths"):
            check(
                sum(r[field] for r in risk_rows[start - 1 : end])
                == risk_rows[0][field],
                ("OpenSAFELY totals", start, field),
            )
    t1 = [
        ref("open", "Table 1, population and COVID-19 deaths, pp. 24–25", 24),
        ref("open-xml", "Table T1"),
        *O_REFS,
    ]
    tables = [
        series(
            "open-risk",
            "Early wave · deaths per registered patient",
            risk_rows,
            R_METHOD
            + " Conditions recorded before baseline. Values use counts even where printed percentages rounded to zero.",
            R_LIMIT + " This population includes people who were never infected.",
            t1,
        )
    ]

    # T2 maps to T1 via selected groups. T2 pools missing BMI with non-obese
    # and missing smoking with never. Keep the corresponding aggregate bases blank.
    mapping = {
        **{i: i for i in range(2, 10)},
        **{i: i + 2 for i in range(11, 14)},
        **{i: i + 3 for i in (15, 16)},
        **{i: i + 4 for i in range(17, 22)},
        **{i: i + 5 for i in range(22, 27)},
        **{i: i + 9 for i in range(28, 36)},
        **{i: i + 8 for i in range(37, 45)},
        **{i: i + 9 for i in range(45, 52)},
    }
    standalones = {
        10: "No recorded obesity",
        14: "Never smoked or unrecorded",
        27: "No high blood pressure or hypertension",
    }
    t2 = [
        ref("open", "Table 2, HR and 95% CI, pp. 26–27", 26),
        ref("open-xml", "Table T2"),
        ref("open", "Table 1, counts where categories match", 24),
        *O_REFS,
    ]
    for full in (False, True):
        rows = []
        for i in range(2, len(hr)):
            if i == 36:
                check(not any(hr[i]), "Unexpected extra HR")
                continue
            mapped = mapping.get(i)
            common = risk_rows[mapped - 1] if mapped else {}
            condition = common["condition"] if mapped else standalones[i]
            value = hr[i][3 if full else 2]
            reference = value == "1.00 (ref)"
            page = 26 if i <= 37 else 27
            check(value in paper[page - 1], ("OpenSAFELY HR missing in PDF", i, value))
            triple = (
                (1.0, None, None)
                if reference
                else tuple(map(float, re.findall(r"\d+\.\d+", value)))
            )
            check(len(triple) == 3, value)
            comp = "Absence of the condition."
            if i <= 7:
                comp = "Ages 50–59."
            elif i <= 9:
                comp = "Female."
            elif i <= 13:
                comp = "No recorded obesity, including missing BMI."
            elif i <= 16:
                comp = "Never smoked or status missing."
            elif i <= 21:
                comp = "White, among recorded ethnicity."
            elif i <= 26:
                comp = "Least deprived quintile."
            elif i <= 28:
                comp = "No raised blood pressure or hypertension."
            elif i in (30, 31):
                comp = "No asthma."
            elif 33 <= i <= 35:
                comp = "No diabetes."
            elif 37 <= i <= 39:
                comp = "No non-blood cancer."
            elif 40 <= i <= 42:
                comp = "No blood cancer."
            elif 43 <= i <= 44:
                comp = "No recorded kidney impairment."
            note = (
                ("Reference category." if reference else "Comparator · " + comp)
                + " "
                + common.get("note", "")
            )
            if i == 16 and full:
                note += " Conditioning on smoking-related illness can distort the association."
            rows.append(
                row(
                    condition,
                    f"Table 2 · p. {page} · "
                    + ("full" if full else "age/sex")
                    + " column",
                    triple,
                    common.get("age", "18+"),
                    common.get("sex", "Both"),
                    common.get("deaths"),
                    common.get("base"),
                    note.strip(),
                )
            )
        check(len(rows) == 49, "T2 rows")
        if full:
            tables.append(
                series(
                    "open-full",
                    "Early wave · fully adjusted hazards",
                    rows,
                    O_METHOD,
                    O_LIMIT,
                    t2,
                    hr=True,
                )
            )
        else:
            tables.append(
                series(
                    "open-age",
                    "Early wave · age and sex adjusted hazards",
                    rows,
                    O_HR
                    + "Each factor adjusted for age and sex. Counts describe the original group where available.",
                    O_LIMIT,
                    t2,
                    hr=True,
                )
            )
    text = " ".join(paper[3].split())
    pairs = re.findall(r"(\d+\.\d+) \[(\d+\.\d+)-(\d+\.\d+)\]", text)
    check(len(pairs) == 6, "blood pressure age bands")
    rows = [
        row(
            OPEN_NAMES[37],
            "Results · p. 4 · age interaction",
            tuple(map(float, p)),
            age=age,
            note="Against no raised blood pressure or hypertension in this band."
            + (" Narrative uses >80, age categories use 80+." if age == "80+" else ""),
        )
        for age, p in zip(AGES, pairs, strict=True)
    ]
    tables.append(
        series(
            "open-bp",
            "High blood pressure · age interaction",
            rows,
            "Secondary Cox model with age interaction. The exposure was diagnosed hypertension or latest systolic ≥140 or diastolic ≥90 mmHg.",
            "Within-age associations. The reasons for an inverse estimate at older ages remain unresolved. Frailty, medication and disease mix may matter.",
            [
                ref("open", "Results · hypertension and age", 4),
                ref("open", "Blood pressure definition", 10),
            ],
            hr=True,
        )
    )
    check("HR 3.69, 3.09-4.39" in text, "renal secondary model")
    tables.append(
        series(
            "open-renal",
            "Dialysis or end-stage renal failure",
            [
                row(
                    "Dialysis or end-stage renal failure",
                    "Results · secondary kidney analysis",
                    (3.69, 3.09, 4.39),
                    note="Comparator · no such history. Table 1 lists dialysis only, so no counts are attached here.",
                )
            ],
            "Secondary analysis adding a history of dialysis or end-stage kidney failure to the adjusted model.",
            O_LIMIT,
            [
                ref("open", "Results · dialysis or end-stage renal failure", 4),
                ref("open", "Kidney definitions", 10),
            ],
            hr=True,
        )
    )
    return tables


Q_NAMES = {
    1: "All",
    2: "All",
    5: "Ethnicity · White",
    6: "Ethnicity · Indian",
    7: "Ethnicity · Pakistani",
    8: "Ethnicity · Bangladeshi",
    9: "Ethnicity · Other Asian",
    10: "Ethnicity · Caribbean",
    11: "Ethnicity · Black African",
    12: "Ethnicity · Chinese",
    13: "Ethnicity · Other",
    14: "Ethnicity unrecorded",
    16: "Deprivation quintile 1 (least)",
    17: "Deprivation quintile 2",
    18: "Deprivation quintile 3",
    19: "Deprivation quintile 4",
    20: "Deprivation quintile 5 (most)",
    21: "Deprivation unrecorded",
    23: "Neither care home nor homeless",
    24: "Care home",
    25: "Homeless",
    27: "BMI <18.5",
    28: "BMI 18.5–24.99",
    29: "BMI 25–29.99",
    30: "BMI 30–34.99",
    31: "BMI 35–39.99",
    32: "BMI ≥40",
    33: "BMI unrecorded",
    35: "No chronic kidney disease",
    36: "Chronic kidney disease stage 5 only",
    37: "Chronic kidney disease stage 5 with dialysis",
    38: "Chronic kidney disease stage 5 with transplant",
    40: "No learning disability",
    41: "Learning disability",
    42: "Down syndrome",
    44: "No chemotherapy in past year",
    45: "Chemotherapy · grade A",
    46: "Chemotherapy · grade B",
    47: "Chemotherapy · grade C",
    49: "No type 1 diabetes",
    50: "Type 1 diabetes · HbA1c ≤59 mmol/mol",
    51: "Type 1 diabetes · HbA1c >59 mmol/mol",
    52: "Type 1 diabetes · HbA1c unrecorded",
    53: "No type 2 diabetes",
    54: "Type 2 diabetes · HbA1c ≤59 mmol/mol",
    55: "Type 2 diabetes · HbA1c >59 mmol/mol",
    56: "Type 2 diabetes · HbA1c unrecorded",
    58: "Unvaccinated",
    59: "One vaccine dose",
    60: "Two vaccine doses",
    61: "Three vaccine doses",
    62: "Four or more vaccine doses",
    63: "Previous SARS-CoV-2 infection",
    64: "Blood cancer",
    65: "Bone marrow transplant in past six months",
    66: "Respiratory cancer",
    67: "Radiotherapy in past six months",
    68: "Solid organ transplant",
    69: "Chronic obstructive pulmonary disease",
    70: "Asthma",
    71: "Rare pulmonary conditions",
    72: "Pulmonary hypertension",
    73: "Coronary heart disease",
    74: "Stroke",
    75: "Atrial fibrillation",
    76: "Congestive heart failure",
    77: "Venous thromboembolism",
    78: "Peripheral vascular disease",
    79: "Congenital heart disease",
    80: "Dementia",
    81: "Parkinson’s disease",
    82: "Epilepsy",
    83: "Rare neurological conditions",
    84: "Cerebral palsy",
    85: "Osteoporotic fracture",
    86: "Rheumatoid arthritis or lupus",
    87: "Cirrhosis",
    88: "Bipolar disorder or schizophrenia",
    89: "Inflammatory bowel disease",
    90: "Sickle cell disease, HIV or severe combined immunodeficiency",
}
Q_NOTES = {
    71: "Includes cystic fibrosis, bronchiectasis or alveolitis.",
    83: "Includes motor neurone disease, multiple sclerosis, myasthenia or Huntington’s disease.",
    90: "Grouped outcome predictor. Conditions cannot be separated from this row.",
}
for i in (50, 51, 54, 55):
    Q_NOTES[i] = (
        "We use the PDF Table 1 threshold. Methods instead place 59 in the higher HbA1c band."
    )
for i in (58, 59, 60, 61, 62):
    Q_NOTES[i] = (
        "Crude counts by vaccine status depend on age, clinical risk and eligibility. Use adjusted comparisons where appropriate."
    )
for i in (45, 46, 47):
    Q_NOTES[i] = "Chemotherapy in the previous 12 months."
Q_V_NAMES = {
    31: "BMI 35+ as printed",
    62: "Four vaccine doses as printed",
    89: "IBS as printed in the supplement",
}
Q_V_NOTES = {
    31: "Label overlaps 40+. Main Table 1 specifies 35–39.99. We retain the supplement label.",
    62: "The main model uses four or more doses. The validation supplement labels this category four doses.",
    89: "The supplement uses IBS, while the main table says inflammatory bowel disease. No equivalence assumed.",
}
for i in (50, 51, 54, 55):
    kind = 1 if i <= 51 else 2
    group = "≤59" if i in (50, 54) else "59+"
    Q_V_NAMES[i] = f"Type {kind} diabetes · HbA1c {group} as printed"
    Q_V_NOTES[i] = (
        "The supplement’s HbA1c bands overlap at 59. Assignment of the boundary is unclear."
    )


def qcounts(main, supp):
    tab = xml("q", "tbl1")
    check(len(tab) == 91, "QCOVID4 Table 1 shape")
    d = {}
    v = {}
    for i, r in enumerate(tab):
        if i not in Q_NAMES:
            continue
        d[i] = (count(r[2]), count(r[3]), 3 if i <= 65 else 4)
        # Compare full displayed four-column row, including suppression marks.
        match = "".join(r[1:]).replace("\u2009", "").replace(" ", "")
        check(match in main[d[i][2] - 1].replace(" ", ""), ("QCOVID4 table", i, match))
    check("total 1,064,255 145,397 461 2,124" in supp[1], "QCOVID4 validation total")
    v[1] = (145397, 461, 2)
    region = 0
    data = []
    cell = r"([\d,]+ \([\d.]+\)|\*)"
    for page in [2, 3, 4]:
        for line in supp[page - 1].splitlines():
            match = re.fullmatch(r"(.+?) " + " ".join([cell] * 4), line)
            if not match:
                continue
            if match[1] == "East Midlands":
                region = 10
            if region:
                region -= 1
                continue
            data.append((match[1], count(match[3]), count(match[4]), page))
    for k, (label, n, died, page) in zip(list(Q_NAMES)[1:], data, strict=True):
        expected = {
            2: "males (%)",
            23: "neither",
            27: "BMI < 18.5",
            35: "no CKD",
            38: "CKD5 with transplant",
            41: "Learning disability",
            53: "no type2 diabetes",
            64: "Blood cancer",
            70: "Asthma",
            80: "dementia",
            89: "IBS",
            90: "sickle cell disease, HIV or",
        }
        if k in expected:
            check(label == expected[k], (k, label))
        v[k] = (n, died, page)
    check(d[1][:2] == (1297922, 3878), "QCOVID4 totals")
    for values in (d, v):
        for start, end in (
            (5, 14),
            (16, 21),
            (23, 25),
            (27, 33),
            (40, 42),
            (44, 47),
            (49, 52),
            (53, 56),
            (58, 62),
        ):
            for idx in (0, 1):
                subset = [values[i][idx] for i in range(start, end + 1)]
                if None not in subset:
                    check(
                        sum(subset) == values[1][idx],
                        ("QCOVID4 total", start, idx, subset),
                    )
    return d, v


def q_risk(values, validation):
    table = "Supplementary Table 1" if validation else "Table 1"
    result = []
    for i, (base, deaths, page) in values.items():
        name = Q_V_NAMES.get(i, Q_NAMES[i]) if validation else Q_NAMES[i]
        note = (
            Q_V_NOTES.get(i, Q_NOTES.get(i, "")) if validation else Q_NOTES.get(i, "")
        )
        if deaths is None or base is None:
            note = "Suppressed in source. " + note
        locator = (
            f"{table} · p. {page} · {name if i > 2 else ('total' if i == 1 else 'men')}"
        )
        result.append(
            row(
                name,
                locator,
                risk(deaths, base),
                "18–100",
                "Male" if i == 2 else "Both",
                deaths,
                base,
                note.strip(),
            )
        )
        if i == 2:
            n = values[1][0] - base
            d = values[1][1] - deaths
            result.append(
                row(
                    "All",
                    f"{table} · p. {page} · total minus men",
                    risk(d, n),
                    "18–100",
                    "Female",
                    d,
                    n,
                    "Computed by subtraction from two unsuppressed counts.",
                )
            )
    refs = (
        [ref("q-supp", "Supplementary Table 1 · validation cohort, pp. 2–4", 2)]
        if validation
        else [
            ref("q", "Table 1 · development cohort, pp. 3–4", 3),
            ref("q-xml", "Table tbl1"),
        ]
    )
    return series(
        "q-validation" if validation else "q-risk",
        "Omicron · positive tests, validation"
        if validation
        else "Omicron · positive tests, development",
        result,
        R_METHOD
        + " Follow-up differs by entry date. The percentages use positive testers as denominators.",
        "Undetected infections are excluded. This broad outcome includes some unrelated deaths. "
        + R_LIMIT,
        refs + Q_REFS,
        q=True,
        validation=validation,
    )


def q_hr(paper, supp):
    # These are the two mortality forest plots. Figures 3–4 concern admissions.
    codes = {
        **{i: i + 4 for i in range(1, 10)},
        10: 40,
        11: 41,
        12: 42,
        13: 35,
        16: 36,
        17: 37,
        18: 38,
        19: 44,
        20: 45,
        21: 46,
        22: 47,
        23: 58,
        24: 59,
        25: 60,
        26: 61,
        27: 62,
        28: 63,
        29: 64,
        30: 65,
        31: 66,
        32: 67,
        33: 68,
        37: 69,
        39: 73,
        40: 74,
        41: 75,
        42: 76,
        43: 77,
        44: 78,
        45: 80,
        46: 81,
        47: 82,
        48: 83,
        49: 85,
        50: 86,
        51: 87,
        52: 88,
        53: 89,
        54: 90,
    }
    expected = {
        0: "Deprivation score",
        1: "White",
        10: "No",
        12: "Down",
        13: "No chronic",
        19: "None",
        23: "0",
        28: "Previous",
        29: "Blood cancer",
        38: "Pulmonary hypertension",
        46: "Parkinson",
        54: "Sickle",
        56: "Type 2",
    }
    refs = {
        1: "White",
        10: "No learning disability",
        13: "No chronic kidney disease",
        19: "No chemotherapy in the previous year",
        23: "Unvaccinated",
    }
    result = []
    for fig, sex in ((1, "Female"), (2, "Male")):
        page = fig + 4
        found = re.findall(
            r"^(.+?) (\d+\.\d+) \((\d+\.\d+) to (\d+\.\d+)\)$",
            paper[page - 1],
            re.MULTILINE,
        )
        check(
            len(found) == 57 and f"Fig {fig} |" in paper[page - 1],
            ("QCOVID4 figure", fig, len(found)),
        )
        for i, (label, v, lo, hi) in enumerate(found):
            if i in expected:
                check(label.startswith(expected[i]), ("QCOVID4 HR", i, label))
            name = Q_NAMES[codes[i]] if i in codes else label
            if i == 54:
                name = (
                    "Sickle cell disease, HIV/AIDS or severe combined immunodeficiency"
                )
            values = tuple(map(float, (v, lo, hi)))
            if i in refs:
                check(values == (1.0, 1.0, 1.0), ("QCOVID4 ref", i))
                values = (1.0, None, None)
                note = "Reference category."
            elif i == 0:
                note = "Per five-unit increase in Townsend score."
            elif i < 28:
                note = "Comparator · " + refs[max(k for k in refs if k < i)] + "."
            else:
                note = "Comparator · no such recorded exposure or condition."
            if i in (14, 15):
                note += " Table 1 omits raw counts for this stage."
            if i in (24, 25, 26, 27, 28):
                formatted = f"{v}({lo},{hi})"
                check(formatted in supp[4].replace(" ", ""), ("QCOVID4 S2", formatted))
            result.append(
                row(
                    name,
                    f"Figure {fig} · p. {page} · {label}",
                    values,
                    "18–100",
                    sex,
                    note=note,
                )
            )
    return series(
        "q-hr",
        "Omicron · adjusted hazards by sex",
        result,
        Q_METHOD,
        Q_LIMIT
        + " These are predictors retained in the final models. Some conditions are combined or absent. Wide intervals signal sparse data.",
        [
            ref("q", "Figure 1, women", 5),
            ref("q", "Figure 2, men", 6),
            ref("q-supp", "Supplementary Table 2, vaccination and prior infection", 5),
            *Q_REFS,
        ],
        hr=True,
        q=True,
    )


def findings(d, v):
    check(
        (
            d[1][0] - sum(d[k][0] for k in range(35, 39)),
            d[1][1] - sum(d[k][1] for k in range(35, 39)),
            v[1][0] - sum(v[k][0] for k in range(35, 39)),
        )
        == (27163, 1218, 3320),
        "QCOVID4 kidney gaps",
    )
    check(d[80][:2] == (15272, 1114) and v[80][:2] == (1630, 119), "QCOVID4 dementia")
    return [
        {
            "id": PREFIX + "q-gap",
            "title": "Two kidney stages are missing from the counts",
            "summary": "QCOVID4 reports adjusted estimates for chronic kidney disease stages 3 and 4, but the descriptive tables skip both stages.",
            "evidence": "In the development cohort the four printed kidney categories cover 1,270,759 of 1,297,922 positive adults and 2,660 of 3,878 deaths. That leaves 27,163 adults and 1,218 deaths unallocated. The validation table also leaves 3,320 positive adults unallocated.",
            "interpretation": "The model figures show both stages for women and men. The printed counts cannot reproduce the crude death fraction for either stage.",
            "limitations": "The gap alone cannot establish how the missing counts split between stages or whether anyone was excluded from modelling. Suppressed cells remain blank.",
            "seriesIds": [PREFIX + "q-risk", PREFIX + "q-validation", PREFIX + "q-hr"],
            "refs": [
                ref("q", "Table 1 · kidney disease", 3),
                ref("q-supp", "Supplementary Table 1 · kidney disease", v[35][2]),
                ref("q", "Figure 1 · women", 5),
                ref("q", "Figure 2 · men", 6),
            ],
        },
        {
            "id": PREFIX + "bp",
            "title": "The blood pressure association varies with age",
            "summary": "A single estimate for all adults hides large differences by age in early 2020.",
            "evidence": "In OpenSAFELY, the hazard ratio for high blood pressure or hypertension was 1.09 after age and sex adjustment and 0.89 after wider adjustment. A separate age interaction analysis gave 3.10 (95% CI 1.69–5.70) at 18–39 and 0.73 (0.69–0.78) in the oldest group.",
            "interpretation": "Each age-specific estimate compares adults with and without high blood pressure within that age band. The youngest estimate is less precise.",
            "limitations": "This post hoc population analysis includes uninfected adults. Age, treatment, other illnesses and frailty may affect the estimates. The older group’s result cannot establish protection.",
            "seriesIds": [
                PREFIX + "open-bp",
                PREFIX + "open-age",
                PREFIX + "open-full",
            ],
            "refs": [
                ref("open", "Blood pressure and age interaction", 4),
                ref("open", "Table 2 · high blood pressure", 26),
                ref("open", "Blood pressure definition", 10),
            ],
        },
        {
            "id": PREFIX + "severity",
            "title": "Severity matters within a diagnosis",
            "summary": "Lower kidney function was associated with more COVID-19 deaths in England’s first wave.",
            "evidence": "By 6 May 2020, deaths mentioning COVID-19 reached 3,987 of 1,007,383 registered adults (0.396%) at eGFR 30–<60 and 864 of 78,093 (1.106%) below 30. The adjusted hazard ratios were 1.33 (95% CI 1.28–1.40) and 2.52 (2.33–2.72) compared with no recorded impairment.",
            "interpretation": "Kidney filtration rate separates groups with different risks. The same issue arises for diabetes. Relative to no diabetes, adjusted hazards were 1.31 with HbA1c below 58 mmol/mol and 1.95 at or above 58.",
            "limitations": "These are population associations. They combine exposure to infection with the chance of dying after infection. The groups also differ in age and other conditions.",
            "seriesIds": [PREFIX + "open-risk", PREFIX + "open-full"],
            "refs": [
                ref("open", "Table 1 · kidney function and diabetes", 25),
                ref("open", "Table 2 · diabetes", 26),
                ref("open", "Table 2 · kidney function", 27),
            ],
        },
        {
            "id": PREFIX + "q-dementia",
            "title": "What does the dementia percentage measure?",
            "summary": "Adults with dementia accounted for 28.7% of deaths in the QCOVID4 development cohort. Among positive testers with dementia, 7.29% died under the study definition.",
            "evidence": "The same 1,114 deaths appear in both calculations. One denominator is all 3,878 deaths. The other is 15,272 adults with dementia who tested positive. In separate validation practices, 119 of 1,630 (7.30%) met the death definition.",
            "interpretation": "Compared with adults of the same sex without recorded dementia, adjusted hazard ratios were 1.27 (95% CI 1.14–1.42) for women and 1.62 (1.45–1.81) for men.",
            "limitations": "Age, frailty and testing affect these comparisons. This Omicron-era cohort mixed vaccination histories and included any death within 28 days of a positive test, plus deaths mentioning COVID-19 through follow-up.",
            "seriesIds": [PREFIX + "q-risk", PREFIX + "q-validation", PREFIX + "q-hr"],
            "refs": [
                ref("q", "Table 1 · total", 3),
                ref("q", "Table 1 · dementia", 4),
                ref("q-supp", "Supplementary Table 1 · dementia", v[80][2]),
                ref("q", "Figure 1 · women", 5),
                ref("q", "Figure 2 · men", 6),
            ],
        },
    ]


def open_sensitivity(full):
    """Retain the sensitivity models as repeated fits to one study."""
    paper = pdf("open")
    tab = xml("open", "T4")
    primary = xml("open", "T2")
    check(
        len(tab) == 52
        and len(full["rows"]) == 49
        and full["id"] == PREFIX + "open-full",
        "OpenSAFELY sensitivity shape",
    )
    check(
        tab[2][2:] == ["10926", "2816", "9880", "8149", ""],
        "OpenSAFELY sensitivity deaths",
    )
    sensitivity = []
    designs = [
        (
            "early",
            "Follow-up to 6 April",
            "Follow-up ends a month earlier, with 2,816 recorded events.",
        ),
        (
            "complete",
            "Recorded BMI and smoking",
            "Both BMI and smoking available, with 9,880 recorded events.",
        ),
        (
            "recorded",
            "Recorded ethnicity",
            "Added ethnicity, limited to records with known ethnicity. There were 8,149 recorded events.",
        ),
        (
            "imputed",
            "Imputed ethnicity",
            "Added ethnicity with five imputations calibrated to regional population distributions.",
        ),
    ]
    for col, (key, title, description) in enumerate(designs, 3):
        model = series(
            "open-" + key,
            "Sensitivity · " + title,
            [],
            O_HR
            + "Adjusted for age, sex, BMI, smoking, deprivation and coexisting conditions. "
            + description,
            "Another analysis of the OpenSAFELY cohort. " + O_LIMIT,
            [
                ref("open", "Extended Data Table 2, pp. 14–16", 14),
                ref("open-xml", "Table T4"),
                ref("open", "Sensitivity analyses", 5),
                *O_REFS,
            ],
            hr=True,
        )
        if key == "early":
            model["period"] = "1 Feb – 6 Apr 2020"
            model["numerator"] = O_NUM.replace("6 May", "6 April")
        if key in ("complete", "recorded"):
            model["population"] = (
                "Subset of the 17,278,392 adults in England’s OpenSAFELY cohort. "
                + description
            )
        if key == "imputed":
            model["limitations"] += (
                " The printed reference cell for non-obese adults is blank."
            )
        for i, record in enumerate(tab[3:], 3):
            source_idx = i - 1 if i <= 36 else i
            check(
                record[2] == primary[source_idx][3],
                ("OpenSAFELY sensitivity alignment", i),
            )
            old = full["rows"][i - 3]
            page = 14 if i <= 10 else 15 if i <= 35 else 16
            reference = record[2] == "1.00 (ref)"
            if reference:
                check(
                    " ".join(record[2:]).strip() in paper[page - 1],
                    ("OpenSAFELY sensitivity reference", i),
                )
            else:
                point = " ".join(x.split()[0] for x in record[2:])
                interval = " ".join(x.split(" ", 1)[1] for x in record[2:])
                # Final interval for "Other" is split across lines without a hyphen.
                aligned = (
                    (
                        point + " (1.12\nOther\n" + interval.replace("(1.12 ", "")
                        in paper[page - 1]
                    )
                    if i == 22
                    else (point in paper[page - 1] and interval in paper[page - 1])
                )
                check(aligned, ("OpenSAFELY sensitivity comparison", i))
            if i == 11 and key == "imputed":
                check(record[col] == "", "unexpected BMI reference")
                continue
            values = (
                (1.0, None, None)
                if reference
                else tuple(map(float, re.findall(r"\d+\.\d+", record[col])))
            )
            note = old["note"]
            name = old["condition"]
            if key == "complete":
                note = note.replace(", including missing BMI", "").replace(
                    " or status missing", ""
                )
                if i == 15:
                    name = "Never smoked"
            if key == "imputed":
                note = note.replace(", among recorded ethnicity", "")
                if i == 22:
                    note += (
                        " Two printed interval endpoints appear without a separator."
                    )
            model["rows"].append(
                row(
                    name,
                    f"Extended Data Table 2 · p. {page} · {title}",
                    values,
                    old["age"],
                    old["sex"],
                    note=note,
                )
            )
        sensitivity.append(model)
    return sensitivity


def main():
    paper = pdf("q")
    supp = pdf("q-supp")
    derivation, validation = qcounts(paper, supp)
    tables = [
        *open_data(),
        q_risk(derivation, False),
        q_risk(validation, True),
        q_hr(paper, supp),
    ]
    tables.extend(open_sensitivity(tables[2]))
    audits = findings(derivation, validation)
    for items in (tables, SOURCES, audits):
        check(len({item["id"] for item in items}) == len(items), "duplicate id")
    for item in (*tables, *audits):
        check(
            all(ref["id"] in {s["id"] for s in SOURCES} for ref in item["refs"]),
            "unknown source",
        )
        check(
            set(item.get("seriesIds", [])) <= {s["id"] for s in tables},
            "unknown series",
        )
    for table in tables:
        keys = set()
        for r in table["rows"]:
            key = r["age"], r["sex"], r["condition"]
            check(key not in keys, ("duplicate row", table["id"], key))
            keys.add(key)
            if r["low"] is not None or r["high"] is not None:
                check(r["low"] <= r["value"] <= r["high"], r)
            elif r["value"] is None:
                check("Suppressed" in r["note"], r)
            else:
                check(
                    table["measure"] == "HR"
                    and r["value"] == 1
                    and "Reference" in r["note"],
                    r,
                )
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(
            {"sources": SOURCES, "series": tables, "findings": audits},
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"{len(tables)} series • {sum(len(s['rows']) for s in tables)} rows • {len(audits)} findings"
    )


if __name__ == "__main__":
    main()
