"""Reproduce the infection-denominated COVID-19 tables. See docs/FLU_COVID.md."""

import argparse
import hashlib
import io
import json
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
OUT = DATA / "respiratory" / "covid.json"
PMC = "https://pmc-oa-opendata.s3.amazonaws.com/"
INPUTS = {
    "nl.docx": (
        PMC + "PMC10444602.1/IRV-17-e13174-s001.docx",
        "ca77d17bcf13f2054140f14abf5b32a90ec2710370e0dc59009d6114792ad1c4",
    ),
    "germany.xml": (
        PMC + "PMC9374569.2/PMC9374569.2.xml",
        "80f7b07f03510e8366794cfa7ffba6b8e5ed58fdfb7d90743b528115b03c6c72",
    ),
    "indiana.pdf": (
        "https://scholarworks.indianapolis.iu.edu/server/api/core/bitstreams/315235b6-9146-4655-9980-8e9da57d15a3/content",
        "c38074c76585f0e829142fd2474b7cc966013a9054d065b0224ca1ecfcb5756e",
    ),
}
OUTCOMES = ("hospital", "icu", "death")


def row(
    age,
    outcome,
    value,
    lo=None,
    hi=None,
    *,
    kind="95% CI",
    sex="All",
    health="All",
    events=None,
    infections=None,
    detail="",
):
    return {
        "age": age,
        "sex": sex,
        "health": health,
        "outcome": outcome,
        "value": value,
        "lo": lo,
        "hi": hi,
        "kind": kind if lo is not None else None,
        "events": events,
        "infections": infections,
        **({"detail": detail} if detail else {}),
    }


def numeric(s):
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", s.replace(",", ""))]


def per100k(pct):
    return round(1000 * pct, 9)


def data(name):
    return json.loads((DATA / "fatality" / (name + ".json")).read_text())


def series(name):
    return {s["id"]: s for s in data(name)["series"]}


def dutch(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        doc = ET.fromstring(archive.read("word/document.xml"))
    tables = doc.findall(".//{*}tbl")
    periods = ("Feb – Jun 2020", "Jun 2020 – Feb 2021", "Feb – Jun 2021")
    totals = [(12220, 2836, 9585), (31382, 5230, 12223), (22471, 4537, 2512)]
    ages = {"<10": "0–9", "<50": "0–49", "≥80": "80+", "Total": "All"}
    for i, (table, period) in enumerate(zip(tables, periods, strict=True), 1):
        header, *body = [
            [" ".join("".join(td.itertext()).split()) for td in tr.findall("{*}tc")]
            for tr in table.findall("{*}tr")
        ]
        assert header[4].startswith("Estimated infections (thousands") and header[
            9
        ].startswith("Estimated excess deaths")
        assert [header[k].split()[0] for k in (6, 8, 10)] == ["IHR", "IICUR", "IFR"]
        result = []
        for r in body:
            denominator = int(numeric(r[4])[0]) * 1000
            age = ages.get(r[0], r[0].replace("-", "–"))
            for k, metric in zip((6, 8, 10), OUTCOMES, strict=True):
                if not r[k]:
                    assert not r[k - 1]
                    continue
                events = int(numeric(r[k - 1])[0])
                # Keep the published estimates because the denominators are in rounded thousands.
                v, lo, hi = map(per100k, numeric(r[k]))
                assert abs(v - events / denominator * 1e5) < v * 0.08
                result.append(
                    row(
                        age,
                        metric,
                        v,
                        lo,
                        hi,
                        events=events,
                        infections=denominator,
                        detail="Modelled all-cause excess deaths. The infection count is rounded to thousands."
                        if metric == "death"
                        else "Estimated infections rounded to thousands. Published rates use more precise denominators.",
                    )
                )
        assert (
            len(result) == 24
            and tuple(r["events"] for r in result if r["age"] == "All") == totals[i - 1]
        )
        yield {
            "id": f"nl-covid-{i}",
            "country": "Netherlands",
            "period": period,
            "title": "PIENTER Corona · wave " + str(i),
            "source": f"de Boer et al. · Table S{i}",
            "url": "https://doi.org/10.1111/irv.13174",
            "dataUrl": INPUTS["nl.docx"][0],
            "method": "Repeated national antibody surveys estimated infections, allowing for waning, reinfection and vaccination.",
            "note": "Deaths measure excess mortality from all causes. Hospital counts can include incidental infections. The oldest group had few survey samples.",
            "definitions": {
                "hospital": "Hospital admission with a positive test or CT-confirmed COVID-19.",
                "icu": "ICU admission with COVID-19 in the national hospital registry. The age breakdown starts at 20.",
                "death": "Estimated excess deaths from all causes relative to a modelled baseline, per 100,000 infections.",
            },
            "rows": result,
        }


def germany(raw):
    doc = ET.fromstring(raw)
    tables = [t for t in doc.findall(".//table-wrap") if t.find("caption") is not None]
    ages = {"< 5": "0–4", "5–11": "5–11", "12–17": "12–17", "Total": "0–17"}
    old = series("germany")["germany-children"]["rows"]
    rows = []
    for t, health in zip(tables, ("All", "No recorded comorbidity"), strict=True):
        assert ("without comorbidities" in "".join(t.find("caption").itertext())) == (
            health != "All"
        )
        headers = " ".join(t.find(".//thead").itertext())
        assert all(
            w in headers
            for w in ("Hospitalization for", "ICU admission", "Death due to COVID-19")
        )
        for tr in t.findall(".//tbody/tr"):
            cells = [
                " ".join("".join(td.itertext()).split()) for td in tr.findall("td")
            ]
            age = ages[cells[0]]
            n, l, h = map(int, numeric(cells[2]))
            for k, metric in zip((3, 5, 7), OUTCOMES, strict=True):
                events = int(cells[k])
                # Count-derived points avoid rounding a rate per 10,000 before rescaling.
                v, lo, hi = [round(events * 100000 / x, 5) for x in (n, h, l)]
                if events:
                    for rawval, rate in zip(
                        numeric(cells[k + 1]), (v, lo, hi), strict=True
                    ):
                        assert abs(rawval * 10 - rate) <= 0.051
                else:
                    assert cells[k + 1] == "-"
                    lo = hi = None
                if metric == "death":
                    assert any(
                        r["age"] == age
                        and r["condition"] == health
                        and r["base"] == n
                        and r["deaths"] == events
                        for r in old
                    )
                rows.append(
                    row(
                        age,
                        metric,
                        v,
                        lo,
                        hi,
                        health=health,
                        events=events,
                        infections=n,
                        kind="95% denominator range",
                        detail="Counts adjusted for registry underreporting. The range varies the estimated infections only."
                        if metric != "death"
                        else (
                            "Zero reported deaths cannot exclude a small risk."
                            if not events
                            else "The range varies the estimated infections only."
                        ),
                    )
                )
    for health, expected in [
        ("All", [1059, 328, 14]),
        ("No recorded comorbidity", [548, 95, 3]),
    ]:
        group = [r for r in rows if r["health"] == health]
        assert [r["events"] for r in group if r["age"] == "0–17"] == expected
        assert [
            sum(r["events"] for r in group if r["age"] != "0–17" and r["outcome"] == k)
            for k in OUTCOMES
        ] == expected
    return {
        "id": "de-covid-children",
        "country": "Germany",
        "period": "Mar 2020 – May 2021",
        "title": "Children · SARS-CoV-2 KIDS",
        "source": "Sorg et al. · Tables 1–2",
        "url": "https://doi.org/10.1007/s00431-022-04587-5",
        "dataUrl": INPUTS["germany.xml"][0],
        "method": "The authors applied 10.8% antibody prevalence from paediatric hospital surveys to each age group.",
        "note": "Ages 0–17 only. The authors assumed 71.2% had no comorbidity, based on a hospital registry. Ranges reflect uncertainty in infections only.",
        "definitions": {
            "hospital": "Hospital stay requiring COVID-19 treatment, adjusted for underreporting.",
            "icu": "COVID-19-related ICU admission, adjusted for underreporting.",
            "death": "Deaths attributed to COVID-19 by reporting physicians.",
        },
        "rows": rows,
    }


def indiana(raw):
    pdf = subprocess.run(
        ["pdftotext", "-layout", "-", "-"],
        input=raw,
        stdout=subprocess.PIPE,
        check=True,
    )
    table = (
        pdf.stdout.decode()
        .split("Table 1: Statewide counts")[1]
        .split("Table 2: Case-Hospitalization")[0]
    )
    table = table.replace(",", "")
    pattern = r"(\d+)\s*\n\s*([^\n]+?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*\n\s*\((\d+) to (\d+)\)"
    rows = []
    for n, key, _, hosp, icu, death, lo, hi in re.findall(pattern, table):
        if key in ("White", "Nonwhite"):
            continue
        age = {
            "18 – 39 years": "18–39",
            "40 – 59 years": "40–59",
            "60+ years": "60+",
        }.get(key, "18+")
        sex = key if key in ("Male", "Female") else "All"
        denom, lower, upper = [int(x) + int(death) for x in (n, lo, hi)]
        for metric, events in zip(OUTCOMES, map(int, (hosp, icu, death)), strict=True):
            values = [round(events * 100000 / x, 5) for x in (denom, upper, lower)]
            rows.append(
                row(
                    age,
                    metric,
                    *values,
                    events=events,
                    infections=denom,
                    sex=sex,
                    kind="95% denominator range",
                    detail="Calculated from Table 1 using estimated infections plus recorded deaths. Bounds vary survey prevalence only.",
                )
            )
    assert len(rows) == 18 and {r["age"] for r in rows} == {
        "18–39",
        "40–59",
        "60+",
        "18+",
    }
    assert [r["events"] for r in rows if r["age"] == "18+" and r["sex"] == "All"] == [
        4006,
        953,
        1099,
    ]
    assert [r["infections"] for r in rows if r["outcome"] == "death"] == [
        107602,
        53054,
        25381,
        108692,
        82839,
        188928,
    ]
    return {
        "id": "indiana-covid",
        "country": "United States",
        "period": "Through 30 Apr 2020",
        "title": "Indiana adults · random testing",
        "source": "Menachemi et al. · Table 1, our calculations",
        "url": "https://pubmed.ncbi.nlm.nih.gov/33729203/",
        "dataUrl": INPUTS["indiana.pdf"][0] + "#page=11",
        "method": "The denominator combines active or past infection from random testing with recorded COVID-19 deaths.",
        "note": "Indiana adults only. The survey excluded institutions, but state counts may include them. Outcomes can lag infections. Age and sex are separate breakdowns.",
        "definitions": {
            "hospital": "People hospitalised for COVID-19, including ICU admissions.",
            "icu": "Statewide ICU admissions for COVID-19.",
            "death": "Our ratio of reported COVID-19 deaths to estimated infections by the cutoff, without delay adjustment.",
        },
        "rows": rows,
    }


def denmark():
    source = series("denmark")
    for suffix in ("wave1", "wave2", "omicron"):
        item = source[f"denmark-{suffix}-30"]
        late = suffix == "omicron"
        rows = []
        for r in item["rows"]:
            if r["value"] is None:
                continue  # upper limits alone cannot give a bar
            v, lo, hi = [per100k(r[k]) for k in ("value", "low", "high")]
            if v == lo == hi == 0:
                lo = hi = None
            rows.append(
                row(
                    r["age"],
                    "death",
                    v,
                    lo,
                    hi,
                    sex="All" if r["sex"] == "Both" else r["sex"],
                    health=r["condition"],
                    infections=r["base"],
                    detail=r.get("note", ""),
                )
            )
        if late:
            source_url = "https://pmc.ncbi.nlm.nih.gov/articles/PMC9355516/"
            file_url = PMC + "PMC9355516.2/PMC9355516.2.pdf#page=7"
        else:
            source_url = "https://academic.oup.com/jid/article/225/2/219/6426172"
            file_url = source_url + "#327012006"
        yield {
            "id": "dk-covid-" + suffix,
            "country": "Denmark",
            "period": {
                "wave1": "Mar – Oct 2020",
                "wave2": "Oct 2020 – Feb 2021",
                "omicron": "5 Jan – 15 Mar 2022",
            }[suffix],
            "title": "Omicron · blood donors"
            if late
            else "Blood donors · wave " + suffix[-1],
            "source": "Erikstrup et al. · Table 3"
            if late
            else "Kaspersen et al. · Supplementary Tables 2–4",
            "url": source_url,
            "dataUrl": file_url,
            "method": "Weighted changes in anti-nucleocapsid antibodies among blood donors estimated infections."
            if late
            else "Donor antibody prevalence by age and region was applied to both comorbidity groups.",
            "note": "Only people without a recorded condition from 12 groups. Age and sex breakdowns are separate. A different screen was used in 2020–21."
            if late
            else "The screen covered 25 groups of hospital diagnoses. Primary care can be missed. Sex is available only at ages 51–69 without a recorded condition. Upper limits alone are omitted.",
            "definitions": {
                "death": "Deaths within 30 days of a positive test, including potentially unrelated causes."
            },
            "rows": rows,
        }


def spain():
    item = series("age")["age-spain-confirmed"]
    rows = []
    for r in item["rows"]:
        v = round(r["deaths"] * 100000 / r["base"], 5)
        assert abs(v - per100k(r["value"])) < (50 if r["value"] >= 10 else 5)
        rows.append(
            row(
                "All" if r["age"] == "All ages" else r["age"],
                "death",
                v,
                per100k(r["low"]),
                per100k(r["high"]),
                sex="All" if r["sex"] == "Both" else r["sex"],
                events=r["deaths"],
                infections=r["base"],
                detail="Rate recomputed from counts to avoid rounding small risks to zero. Confidence limits retain published rounding.",
            )
        )
    return {
        "id": "es-covid-first",
        "country": "Spain",
        "period": "Through 15 Jul 2020",
        "title": "ENE-COVID · community residents",
        "source": "Pastor-Barriuso et al. · Table 1",
        "url": "https://www.bmj.com/content/371/bmj.m4509",
        "dataUrl": PMC + "PMC7690290.1/PMC7690290.1.pdf#page=4",
        "method": "The national ENE-COVID antibody survey estimated infections during the first wave.",
        "note": "Community residents only. Nursing-home deaths were subtracted. Infection estimates are rounded.",
        "definitions": {
            "death": "Laboratory-confirmed COVID-19 deaths in community residents."
        },
        "rows": rows,
    }


def england():
    # Table 1, corrected UKHSA release. National estimate immediately above.
    hosp = [
        ("3+", 0.442, 0.422, 0.465),
        ("6–17", 0.0226, 0.0175, 0.0286),
        ("18–34", 0.0317, 0.0259, 0.0391),
        ("35–44", 0.0400, 0.0337, 0.0472),
        ("45–54", 0.0763, 0.0656, 0.0892),
        ("55–64", 0.208, 0.180, 0.242),
        ("65–74", 0.686, 0.596, 0.796),
        ("75+", 3.28, 2.81, 3.83),
    ]
    kind = "95% CrI"
    rows = [
        row(age, "hospital", *map(per100k, values), kind=kind) for age, *values in hosp
    ]
    age_data = data("age")
    uk = next(i for i in age_data["sources"] if i["id"] == "age-winter")
    for r in series("age")["age-winter"]["rows"]:
        rows.append(
            row(
                r["age"],
                "death",
                *[per100k(r[k]) for k in ("value", "low", "high")],
                kind=kind,
            )
        )
    return {
        "id": "eng-covid-winter",
        "country": "England",
        "period": "14 Nov 2023 – 3 Mar 2024",
        "title": "Winter Coronavirus Infection Study",
        "source": "UK Health Security Agency · Tables 1–2 and national estimates",
        "url": uk["url"],
        "method": "A Bayesian model used repeated community tests to estimate infections by age.",
        "note": "Survey participants were aged 3+. The youngest hospital band starts at age 6. Admissions and deaths can include unrelated causes.",
        "definitions": {
            "hospital": "New admissions with SARS-CoV-2 and diagnoses made during a hospital stay.",
            "death": "Death certificate mentioning COVID-19 as a cause or death within 43 days of a positive test.",
        },
        "rows": rows,
    }


def validate(studies):
    assert len({s["id"] for s in studies}) == len(studies) == 10
    for s in studies:
        assert s["virus"] == "COVID-19" and s["url"].startswith("https://")
        keys = set()
        for r in s["rows"]:
            key = tuple(r[k] for k in ("age", "sex", "health", "outcome"))
            assert key not in keys and r["outcome"] in s["definitions"]
            keys.add(key)
            assert 0 <= r["value"] <= 1e5
            if r["lo"] is not None:
                assert r["kind"] and 0 <= r["lo"] <= r["value"] <= r["hi"] <= 1e5
            else:
                assert r["kind"] is r["hi"] is None
            if r["events"] is not None:
                assert 0 <= r["events"] <= r["infections"]
    assert sum(len(s["rows"]) for s in studies) == 177


def source_bytes(name, folder):
    url, digest = INPUTS[name]
    if folder is not None:
        raw = (folder / name).read_bytes()
    else:
        raw = subprocess.check_output(["curl", "-fsSL", "--max-time", "60", url])
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{name} changed. Check the release before reuse.")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    option = parser.add_mutually_exclusive_group()
    option.add_argument(
        "--raw", type=Path, help="Directory containing the three original public tables"
    )
    option.add_argument(
        "--fetch",
        action="store_true",
        help="Download the three public tables and regenerate",
    )
    args = parser.parse_args()
    rebuild = args.fetch or args.raw is not None
    local = [*denmark(), spain(), england()]
    if rebuild:
        raw = {n: source_bytes(n, args.raw) for n in INPUTS}
        studies = [
            *dutch(raw["nl.docx"]),
            germany(raw["germany.xml"]),
            indiana(raw["indiana.pdf"]),
            *local,
        ]
        for s in studies:
            s["virus"] = "COVID-19"
    else:
        studies = json.loads(OUT.read_text())
        assert studies[-len(local) :] == [{**s, "virus": "COVID-19"} for s in local]
    validate(studies)
    if rebuild:
        OUT.parent.mkdir(exist_ok=True)
        OUT.write_text(
            json.dumps(studies, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    print(
        len(studies),
        "periods,",
        sum(len(s["rows"]) for s in studies),
        "COVID-19 estimates",
    )


if __name__ == "__main__":
    main()
