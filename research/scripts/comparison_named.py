"""Cleveland Clinic and Ioannidis studies. Offline, Python + lxml.

The first two papers' XML and two archived PMC HTML tables supply the data.
The last paper's Table 2 was transcribed from the published PDF, p. 409,
https://doi.org/10.1093/cid/ciae132. Its archived Europe PMC abstract
independently checks the two updated-vaccine HRs but lacks the dose rows.
"""

import json
import re
from pathlib import Path

from lxml import etree, html

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/comparison"
OUT = ROOT / "data/comparison/named.json"
sources = []
series = []
findings = []


def ref(key, at, page=None):
    return {"id": "named-" + key, "at": at, **({"page": page} if page else {})}


def source(key, ext, issuer, date, title, url):
    name = "named-" + key.removesuffix("-xml") + "." + ext
    path = RAW / name
    assert path.stat().st_size > 1000
    sources.append(
        {
            "id": "named-" + key,
            "issuer": issuer,
            "title": title,
            "date": date,
            "file": name,
            "url": url,
        }
    )
    return path


def xml(key, pmc, issuer, date, title):
    url = "https://pmc-oa-opendata.s3.amazonaws.com/PMC" + pmc + "/PMC" + pmc + "."
    assert (
        source(key, "pdf", issuer, date, title, url + "pdf")
        .read_bytes()
        .startswith(b"%PDF")
    )
    doc = etree.parse(
        str(
            source(
                key + "-xml",
                "xml",
                issuer,
                date,
                title + " · full-text XML",
                url + "xml",
            )
        )
    )
    return [" ".join("".join(p.itertext()).split()) for p in doc.xpath("//p")]


def webpage(key, pmc, issuer, date, title):
    doc = html.parse(
        str(
            source(
                key,
                "html",
                issuer,
                date,
                title,
                "https://pmc.ncbi.nlm.nih.gov/articles/PMC" + pmc + "/",
            )
        )
    )

    def txt(tag):
        return " ".join(tag.text_content().split()).lstrip("ȃ ")

    return [txt(p) for p in doc.xpath("//p")], [
        [[txt(td) for td in tr.xpath("./td|./th")] for tr in tb.xpath(".//tr")]
        for tb in doc.xpath("//table")
    ]


def add(key, title, rows, **k):
    series.append(dict(id="named-" + key, title=title, rows=rows, **k))


def finding(key, title, summary, evidence, interpretation, limitations, ids, refs):
    findings.append(
        {
            "id": "named-" + key,
            "title": title,
            "summary": summary,
            "evidence": evidence,
            "interpretation": interpretation,
            "limitations": limitations,
            "seriesIds": ["named-" + i for i in ids],
            "refs": refs,
        }
    )


def row(
    at,
    values,
    age="All ages",
    sex="Both",
    health="Mixed",
    prior="Mixed",
    product="Pooled",
    dose="Any",
    window="All follow-up",
    group="",
    note="",
    base=None,
    events=None,
):
    v, l, h = values
    return {
        "age": age,
        "sex": sex,
        "health": health,
        "prior": prior,
        "product": product,
        "dose": dose,
        "window": window,
        "group": group,
        "note": note,
        "base": base,
        "events": events,
        "value": v,
        "low": l,
        "high": h,
        "at": at,
    }


def pre(age, at, values, group):
    return row(
        at,
        values,
        age=age,
        prior="Unknown",
        product="Unvaccinated",
        dose="0",
        window="Pre-vaccine",
        group=group,
    )


def infection():
    p = xml(
        "pezzullo",
        "9613797.1",
        "Pezzullo et al. · Environmental Research",
        "2022-10-28",
        "Age-stratified infection fatality rate of COVID-19 in the non-elderly population",
    )
    narrow = next(t for t in p if t.startswith("For the narrow age bins analysis"))
    broad = next(
        t for t in p if t.startswith("In 29 countries of the primary analysis")
    )
    bands = re.findall(
        r"([\d.]+)% \(IQR,? ([\d.]+) to ([\d.]+)\) at (\d+–\d+) years", narrow
    )
    broadbands = re.findall(
        r"([\d.]+)% \((?:interquartile range \()?IQR\)? ([\d.]+)–([\d.]+)%, Fig\. 1[AB]\) for the (\d+–\d+)",
        broad,
    )
    assert len(bands) == 6 and len(broadbands) == 2
    vals = [
        pre(a, "Results §3.4 · " + a, tuple(map(float, (v, l, h))), "Country median")
        for v, l, h, a in bands
    ]
    vals.extend(
        pre(
            a,
            "Results §3.3 · " + a,
            tuple(map(float, (v, l, h))),
            "Overlapping aggregate",
        )
        for v, l, h, a in broadbands
    )
    assert [r["value"] for r in vals] == [
        0.0003,
        0.002,
        0.011,
        0.035,
        0.123,
        0.506,
        0.034,
        0.095,
    ]
    common = {
        "study": "Pezzullo, Axfors, Ioannidis et al. 2023",
        "country": "29 countries",
        "period": "Pre-vaccine surveys through Feb 2021",
        "population": "31 national surveys in 29 countries for the main analysis. Age-band availability varies. Health history and prior infection were not individually matched.",
        "outcome": "Cumulative COVID-19 deaths, confirmed and probable where possible, generally through one week after the survey midpoint.",
        "denominator": "Estimated infections from age-specific antibody prevalence and population counts. These are medians across countries.",
        "measure": "IFR",
        "unit": "%",
        "refs": [
            ref("pezzullo", "Results §§3.3–3.4", 6),
            ref("pezzullo", "Methods §§2.3–2.7", 4),
            ref("pezzullo-xml", "Results and Figure 2"),
        ],
    }
    add(
        "ioannidis",
        "Pre-vaccine fatality · country medians",
        vals,
        **common,
        interval="Country IQR",
        method="The authors adjusted for test performance and generally assumed 5% monthly antibody loss where studies had not corrected for it. Countries with multiple estimates used weighted averages.",
        limitations="The middle 50% of country estimates is an interquartile range, not a confidence interval. Some source age bands only approximate these bins. A median of country estimates gives each country equal weight. The 0–59 and 0–69 groups overlap the decade rows.",
    )
    alt = re.findall(r"([\d.]+)%", narrow.split("the median IFR was")[-1])
    assert list(map(float, alt[:6])) == [0.001, 0.006, 0.012, 0.048, 0.158, 0.516]
    add(
        "ioannidis-nonzero",
        "Sensitivity · omit zero-death age groups",
        [
            pre(
                a,
                "Results §3.4 · sensitivity · " + a,
                (float(v), None, None),
                "Excluding zero-death cells",
            )
            for v, (_, _, _, a) in zip(alt, bands)
        ],
        **common,
        interval="Not reported",
        method="The same study recalculated the country median for each narrow band after removing country-age cells with no recorded deaths.",
        limitations="Sparse cells change the median. Excluding zeros can select higher estimates. The primary analysis retains them.",
    )
    p = xml(
        "axfors",
        "8934243.2",
        "Axfors and Ioannidis · European Journal of Epidemiology",
        "2022-03-20",
        "Infection fatality rate of COVID-19 in community-dwelling elderly populations",
    )
    abstract = next(t for t in p if "Median IFR in community-dwelling" in t)
    a = re.findall(r"([\d.]+)% \(range ([\d.]+)–([\d.]+)%\)", abstract)
    assert len(a) == 2 and "2.2% and 4.0%" in abstract
    labels = ["Community residents", "All residences"]
    common = {
        "study": "Axfors & Ioannidis 2022",
        "country": "11 high-income countries",
        "period": "May–Nov 2020 survey midpoints",
        "population": "Older adults in 13 surveys. Age thresholds vary by study. Community residents exclude institutions but can have pre-existing conditions.",
        "outcome": "COVID-19 deaths registered by age and residence through about a week after each survey midpoint.",
        "denominator": "Estimated infections among community residents or all older residents, using antibody surveys and population totals.",
        "measure": "IFR",
        "unit": "%",
        "refs": [
            ref("axfors", "Abstract", 1),
            ref("axfors", "Main results and sensitivity analysis", 4),
            ref("axfors-xml", "Methods and Table 1"),
        ],
        "limitations": "Frailty, age composition and care-home exposure differ. Some residence counts were imputed. Range describes variation between countries.",
    }
    age = "60+, 65+ or 70+"
    add(
        "elderly",
        "Older adults · residence",
        [
            pre(age, "Abstract · " + label, tuple(map(float, t)), label)
            for label, t in zip(labels, a)
        ],
        **common,
        interval="Country range",
        method="Country medians with test corrections, pooling surveys within countries by sample size. No adjustment for antibody loss.",
    )
    add(
        "elderly-waning",
        "Older adults · antibody loss sensitivity",
        [
            pre(age, "Abstract · 5% monthly loss · " + l, (n, None, None), l)
            for l, n in zip(labels, [2.2, 4.0])
        ],
        **common,
        interval="Not reported",
        method="The same review assumed 5% monthly antibody loss. This raises estimated infections for a given prevalence and can reduce estimated fatality.",
    )
    finding(
        "population",
        "Age and residence change the baseline",
        "Ioannidis and colleagues reported country medians for broad age groups before vaccination.",
        "Median deaths per million infections were 3 at 0–19, 110 at 30–39 and 5,060 at 60–69. Removing zero-death cells raised the youngest median to 10. A separate older-adult review estimated 2.9% in the community and 4.5% across all residences.",
        "The country medians and a fitted single-age international curve weight studies and ages differently. Both include people with medical conditions.",
        "Community residence cannot establish absence of comorbidity. Neither study identifies individual immunity histories.",
        ["ioannidis", "ioannidis-nonzero", "elderly", "elderly-waning"],
        [ref("pezzullo", "Results §§3.3–3.4", 6), ref("axfors", "Abstract", 1)],
    )


def hr(t):
    matches = re.fullmatch(r"([\d.]+) \(([\d.]+)–([\d.]+)\)", t)
    assert matches, t
    return tuple(map(float, matches.groups()))


def employees():
    p, (t1, t2, t3) = webpage(
        "bivalent",
        "10234376",
        "Shrestha et al. · Open Forum Infectious Diseases",
        "2023-04-19",
        "Effectiveness of the Coronavirus Disease 2019 Bivalent Vaccine",
    )
    assert any("vaccinated 7 days after receipt" in t for t in p)
    assert any("13 134 (26%)" in t and "11 397 (87%)" in t and "1700" in t for t in p)
    assert any("0.91 [.78–.1.07]" in t and "1.05 [.85–.1.29]" in t for t in p)
    prior = [int(t[1].split(" (")[0].replace(" ", "")) for t in t1[-9:-2]]
    assert sum(prior) == 51017
    population = "51,017 Cleveland Clinic employees in Ohio, mean age 42.3, 4,424 positive tests in 26 weeks. Individual comorbidities unavailable."
    method = "Cox model adjusted for age, sex, hire cohort, job type, prior dose count and prior infection phase. Bivalent status began on day 7. Days 0–6 after injection remained in the comparison group."
    limitations = "No separate day 0–6 estimate. Testing, unrecognised prior infections and differences in health or exposure may bias the associations. No estimate of mortality, serious illness or antibody-mediated enhancement."
    employee = {
        "study": "Shrestha et al. 2023",
        "country": "United States",
        "period": "12 Sep 2022 – 14 Mar 2023",
        "population": population,
        "outcome": "Time to positive SARS-CoV-2 nucleic acid test. Symptoms and disease severity were not separated.",
        "measure": "HR",
        "unit": "ratio",
        "interval": "95% CI",
        "limitations": limitations,
    }
    primary = dict(
        **employee,
        method=method,
        refs=[
            ref("bivalent", "Methods · Outcome and Statistical Analysis"),
            ref("bivalent", "Tables 1–2 and Results"),
        ],
    )
    dose = [
        row(
            "Table 2 · prior doses " + t[0],
            hr(t[3]),
            age="Employees",
            health="Unknown",
            window="Before enrolment",
            dose=t[0],
            group="Prior doses vs 0",
            base=b,
            note="Base is the number of employees in this prior-dose group, not person-time.",
        )
        for t, b in zip(t2[13:], prior[1:4] + [sum(prior[4:])], strict=True)
    ]
    assert [r["value"] for r in dose] == [2.07, 2.50, 3.10, 3.53]
    add(
        "cleveland-dose",
        "Ohio 2022–23 · prior doses and infection",
        dose,
        **primary,
        denominator="Compared with 5,953 employees with zero doses at enrolment. This baseline comparison includes follow-up across the later bivalent rollout.",
    )
    add(
        "cleveland-history",
        "Ohio 2022–23 · prior infection",
        [
            row(
                "Table 2 · " + t[0],
                hr(t[3]),
                age="Employees",
                health="Unknown",
                prior=label,
                group="vs prior Omicron infection",
                note="The 2023–24 paper uses a different reference group.",
            )
            for t, label in zip(
                t2[10:12], ["Pre-Omicron", "No known infection"], strict=True
            )
        ],
        **primary,
        denominator="Compared with employees whose last recorded infection was during Omicron. Episodes separated by more than 90 days counted as new.",
    )
    phases = ["BA.4/5", "BQ", "XBB"]

    def phase_rows(tbl, num, col):
        return [
            row(
                "Table " + str(num) + " · " + phase,
                hr(t[col]),
                age="Employees",
                health="Unknown",
                window="≥7",
                dose="Bivalent",
                group=phase,
            )
            for phase, t in zip(phases, tbl[2:5], strict=True)
        ]

    add(
        "cleveland-boost",
        "Ohio 2022–23 · bivalent vaccination",
        phase_rows(t2, 2, 3),
        **primary,
        denominator="Compared with employees outside the bivalent-vaccinated state during the same phase, including previous vaccine recipients and the first seven days after this dose.",
    )
    add(
        "cleveland-sensitivity",
        "Ohio 2022–23 · prior exposure sensitivity",
        phase_rows(t3, 3, 1),
        **employee,
        denominator="Only employees previously infected or vaccinated. Compared with those outside the bivalent-vaccinated state in the same phase.",
        method="Secondary model includes time since last exposure via infection or vaccination. Days 0–6 after vaccination remain in the comparison group. Table 3 values are retained where narrative values differ.",
        refs=[
            ref("bivalent", "Results · paragraph immediately before Table 3"),
            ref("bivalent", "Table 3"),
        ],
    )
    filing = source(
        "updated",
        "json",
        "Shrestha et al. · Clinical Infectious Diseases",
        "2024-03-11",
        "Effectiveness of the 2023–2024 formulation of the COVID-19 messenger RNA vaccine · archived abstract and metadata",
        "https://doi.org/10.1093/cid/ciae132",
    )
    # Snapshot fetched from https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:38465901&resultType=core&format=json
    meta = json.loads(filing.read_text())["resultList"]["result"][0]
    assert meta["doi"] == "10.1093/cid/ciae132"
    abstract = meta["abstractText"]
    for label in [
        "48 210",
        "2462",
        "= .58; 95% confidence interval [CI] = .49-.68",
        "= .81; 95% CI = .65-1.01",
    ]:
        assert label in abstract
    # Published article PDF pp. 406, 409. Numeric entries checked manually against Table 2.
    common = {
        "study": "Shrestha et al. 2024",
        "country": "United States",
        "period": "10 Oct 2023 – 5 Feb 2024",
        "population": "48,210 Ohio employees, mean age 42. Only 7,978 received the new formula, 89% of them Pfizer. Individual conditions unavailable. The workforce can overlap the earlier study.",
        "outcome": "Time to a positive nucleic acid test, 2,462 cases in 17 weeks.",
        "measure": "HR",
        "unit": "ratio",
        "interval": "95% CI",
        "method": "Cox model including previous testing rate, age, sex, hire cohort, prior dose count and prior infection phase. Current vaccine status began on day 7. Days 0–6 remained in the comparison state.",
        "limitations": "Prior testing cannot fully address differences in current testing, exposure or health. No death endpoint or early risk estimate. Published Table 2 checked manually. The local archive contains the abstract and metadata only.",
        "refs": [
            ref("updated", "Published article · Methods p. 406 and Table 2 p. 409")
        ],
    }
    add(
        "updated-dose",
        "Ohio 2023–24 · prior doses and infection",
        [
            row(
                "Table 2 · prior doses " + k,
                t,
                age="Employees",
                health="Unknown",
                dose=k,
                window="Before enrolment",
                group="Prior doses vs 0",
            )
            for k, t in [
                ("1", (1.99, 1.53, 2.58)),
                ("2", (1.95, 1.63, 2.33)),
                ("3", (2.60, 2.18, 3.10)),
                (">3", (3, 2.50, 3.60)),
            ]
        ],
        **common,
        denominator="Employees who had received zero prior doses at enrolment as the reference group.",
    )
    add(
        "updated-boost",
        "Ohio 2023–24 · current vaccination",
        [
            row(
                "Table 2 · " + phase,
                t,
                age="Employees",
                health="Unknown",
                dose="2023–24",
                window="≥7",
                group=phase,
            )
            for phase, t in [
                ("Before JN.1 dominance", (0.58, 0.49, 0.68)),
                ("After JN.1 dominance", (0.81, 0.65, 1.01)),
            ]
        ],
        **common,
        denominator="Employees outside the 2023–24 vaccinated state in the same period, including days 0–6 after receipt. The two products were pooled.",
    )
    add(
        "updated-history",
        "Ohio 2023–24 · prior infection",
        [
            row(
                "Table 2 · " + k,
                t,
                age="Employees",
                health="Unknown",
                prior=k,
                group="vs no known infection",
            )
            for k, t in [
                ("Pre-Omicron", (1.23, 1.08, 1.40)),
                ("Omicron pre-XBB", (1.21, 1.10, 1.32)),
                ("XBB or later", (0.44, 0.34, 0.57)),
            ]
        ],
        **common,
        denominator="Compared with employees with no known prior infection. Episodes separated by more than 90 days counted as new.",
    )
    finding(
        "cleveland",
        "Two dose comparisons answer different questions",
        "Prior doses were associated with higher recorded infection rates. The current dose was associated with lower rates in several periods.",
        "In 2022–23 the adjusted infection HR for >3 prior doses versus none was 3.53 (2.97–4.20). Bivalent HRs were 0.71 during BA.4/5, 0.80 during BQ and 0.96 during XBB. In 2023–24 the >3 prior-dose HR was 3.00 (2.50–3.60) even after adjustment for testing history.",
        "The baseline dose count and the changing status of the latest dose are different exposures. Both studies kept the first seven days after the latest dose in its comparison state. Aggregate tables cannot reassign those days.",
        "Both studied positive tests. Neither measured fatality or an antibody mechanism. The workforce overlaps, and testing behaviour and prior infection can be incompletely measured.",
        [
            "cleveland-dose",
            "cleveland-boost",
            "cleveland-history",
            "updated-dose",
            "updated-boost",
            "updated-history",
        ],
        [
            ref("bivalent", "Methods and Table 2"),
            ref("updated", "Published article · Methods and Table 2"),
        ],
    )
    finding(
        "bivalent-counts",
        "The reported brands leave 37 recipients unaccounted for",
        "The bivalent paper’s brand subtotals do not reconcile with its reported total.",
        "The Results give 13,134 recipients. Pfizer (11,397) and Moderna (1,700) add to 13,097. In the secondary analysis the BQ and XBB HRs are 0.91 and 1.05 in the text versus 0.90 and 1.06 in Table 3.",
        "The table estimates are retained with their intervals. Neither presentation of the secondary BQ or XBB model excludes a null association.",
        "The text alone cannot explain the discrepancies. No product-specific effects can be recovered, and a mismatch does not establish intent.",
        ["cleveland-boost", "cleveland-sensitivity"],
        [
            ref(
                "bivalent",
                "Results · opening paragraph and Table 3 with preceding narrative",
            )
        ],
    )


def patients():
    p, (t1, t2, _) = webpage(
        "wang",
        "10319976",
        "Wang et al. · Journal of Infectious Diseases",
        "2022-11-23",
        "Impact of vaccination, prior infection and therapy on Omicron infection and mortality",
    )

    def number(t):
        return int(t.split(" (")[0].replace(" ", ""))

    text = next(v for v in p if v.startswith("As of 10 June 2022"))
    assert any(
        "14–179 days after dose 3" in v and "14–179 days after dose 2" in v for v in p
    )
    assert [number(t1[i][-1]) for i in [7, 8, 10, 11]] == [1613, 152, 1613, 152]
    for idx in [4, 7, 10, 13, 21]:
        for j in [-1, -2]:
            assert number(t1[idx][j]) + number(t1[idx + 1][j]) == number(t1[2][j])
    assert (number(t1[2][-1]), number(t1[2][-2])) == (1765, 76350)
    periods = ["1 Oct – 11 Dec 2021", "19 Dec 2021 – 31 Jan 2022"]
    common = {
        "study": "Wang et al. 2023",
        "country": "United States",
        "outcome": "Death after a positive PCR test, from linked patient and death records. Cause-specific adjudication is not described in the main methods.",
        "refs": [ref("wang", "Methods, Tables 1–2 and Figure 2")],
    }
    for j, name in enumerate(["Delta", "Omicron"], 1):
        tested = number(t1[3 + j][-2])
        deaths = number(t1[3 + j][-1])

        def tr(i, name=name, j=j, **kw):
            return row("Table 2 · " + name + " · " + t2[i][0], hr(t2[i][j]), **kw)

        rows = []
        for i in [3, 4, 5, 6]:
            dose = t2[i][0][5]
            rows.append(
                tr(
                    i,
                    dose=dose,
                    window="≥180" if "≥" in t2[i][0] else "14–179",
                    group="mRNA vs unvaccinated",
                    note="Days from dose to test. Pfizer and Moderna pooled. Death follow-up starts at a positive test.",
                )
            )
        rows.extend(
            [
                tr(
                    7,
                    group="Other vaccination vs unvaccinated",
                    note="Heterogeneous category including single doses and Ad26.COV2.S. Early intervals are not separately reported.",
                ),
                tr(
                    8,
                    prior="Previous infection",
                    group=">90 days earlier vs none recorded",
                ),
                tr(
                    10,
                    age="65+",
                    group="vs under 65",
                    note="Age counts in Table 1 require clarification. This separate coefficient is reproduced as reported.",
                ),
                tr(11, sex="Male", group="vs female"),
            ]
        )
        rows.extend(
            tr(i, health=t2[i][0], group="vs no condition in this category")
            for i in [21, 22, 23]
        )
        add(
            "cleveland-" + name.lower(),
            "Death after positive test · " + name + " period",
            rows,
            **common,
            period=periods[j - 1] + " testing, follow-up through 10 Jun 2022",
            population=f"{tested:,} PCR-positive Cleveland Clinic patients, {deaths:,} recorded deaths by the end of follow-up. {name} predominated. Individual variants were not sequenced.",
            denominator="Adjusted hazards among people with detected infection. Each coefficient uses its own stated reference and does not provide a joint age-by-health-by-immunity subgroup.",
            measure="HR",
            unit="ratio",
            interval="95% CI",
            method="Cox model adjusted for clinical and demographic factors, vaccine history, prior infection and antibody treatment. Dose 2 and 3 strata begin 14 days after each dose. The study does not report a separate day 0–13 estimate.",
            limitations="Conditioning on a positive test can select different groups. Prior cases may be missed. These coefficients do not quantify vaccine-attributable death, a day-zero effect or mortality in people free of all conditions.",
        )
    est = re.findall(r"([\d.]+)% \(95% CI, ([\d.]+)%–([\d.]+)%\)", text)
    assert len(est) == 2
    sample = dict(
        **common,
        period="1 Oct 2021 – 31 Jan 2022, transition week omitted",
        population="76,350 PCR-positive Cleveland Clinic patients. Delta predominated through 11 December and Omicron from 19 December. Calendar periods approximate variants.",
    )
    add(
        "cleveland-28",
        "Death by day 28 after a positive test",
        [
            row(
                "Figure 2A · Results · " + label,
                tuple(map(float, v)),
                group=label,
                base=number(t1[i][-2]),
                note="28 days after PCR, not after vaccination. All vaccination histories combined.",
            )
            for label, i, v in [
                ("Delta period", 4, est[1]),
                ("Omicron period", 5, est[0]),
            ]
        ],
        **sample,
        denominator="All positive patients in the specified period, regardless of vaccination or prior infection.",
        measure="Case mortality",
        unit="%",
        interval="95% CI",
        method="Kaplan–Meier estimates at day 28. Table 1 counts cover a longer period and are not the numerator of these estimates.",
        limitations="This is mortality after diagnosis, subject to detection bias, calendar changes, age and comorbidity differences.",
    )
    contrasts = re.findall(r"([\d.]+) \(95% CI, ([\d.]+)–([\d.]+)\)", text)
    assert len(contrasts) == 2
    add(
        "cleveland-period",
        "Omicron vs Delta · death after a positive test",
        [
            row(
                "Results · Figure 2A",
                tuple(map(float, contrasts[0])),
                group="Omicron vs Delta · all",
            ),
            row(
                "Results · Figure 2B",
                tuple(map(float, contrasts[1])),
                group="Omicron vs Delta · no documented immunity",
                product="Unvaccinated",
                dose="0",
                prior="No known infection",
                window="No dose",
            ),
        ],
        **sample,
        denominator="Patients testing positive during Omicron predominance compared with those testing positive during Delta predominance. The second row restricts both groups to unvaccinated people without recorded previous infection.",
        measure="HR",
        unit="ratio",
        interval="95% CI",
        method="Published comparison of survival curves through follow-up. Both groups include patients with pre-existing conditions.",
        limitations="Undiagnosed previous infections, selection into testing, evolving treatment and differences in case mix could contribute. This comparison cannot isolate intrinsic variant severity.",
    )
    finding(
        "patients",
        "The Cleveland patient study examined a different outcome",
        "Among patients testing positive in the Omicron period, both prior infection and recent mRNA vaccination were associated with lower subsequent mortality.",
        "The adjusted death HR was 0.47 (0.30–0.73) for prior infection and 0.28 (0.22–0.35) at 14–179 days after dose 3 versus no vaccine. At 180 days or more after dose 3 it was 0.33 (0.20–0.55).",
        "The employee studies measured new positive tests. The patient study measured progression after diagnosis in a different period and population.",
        "The product-specific early period, healthy-only subgroup and interactions between prior infection and vaccination cannot be reconstructed. Selection after a positive test may bias estimates.",
        ["cleveland-delta", "cleveland-omicron", "cleveland-28", "cleveland-period"],
        [ref("wang", "Methods, Figure 2 and Table 2")],
    )
    finding(
        "age-check",
        "Two death counts repeat across age and location",
        "The patient paper’s Table 1 warrants a check against the original extract.",
        "In the death column, Ohio and other locations have 1,613 and 152 deaths. The under-65 and 65+ rows repeat 1,613 and 152 despite different group sizes. Both pairs sum to 1,765.",
        "The crude age rates implied by those counts run opposite to the reported adjusted age association. The age counts are withheld pending clarification. The reported model coefficients remain identifiable in Table 2.",
        "Adjustment can reverse a crude association. The matching numbers alone do not establish which row, if any, is wrong.",
        ["cleveland-delta", "cleveland-omicron"],
        [
            ref("wang", "Table 1 · location and age, final column"),
            ref("wang", "Table 2 · ≥65 vs <65"),
        ],
    )


if __name__ == "__main__":
    infection()
    employees()
    patients()
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(
            {"sources": sources, "series": series, "findings": findings},
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )
    print(
        len(sources),
        "files,",
        len(series),
        "series,",
        sum(len(s["rows"]) for s in series),
        "rows,",
        len(findings),
        "findings",
    )
