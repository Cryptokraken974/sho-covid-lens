"""Reproduce the Hong Kong Omicron and England ICU/HDU infection estimates."""

import argparse
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

OUT = Path(__file__).resolve().parents[1] / "data/respiratory/observations.json"
HK = "https://pmc-oa-opendata.s3.amazonaws.com/PMC9970655.1/mmc1.docx"
UK = "https://pmc-oa-opendata.s3.amazonaws.com/PMC6020250.1/PMC6020250.1.xml"
SOURCES = {
    HK: (
        "hk-sup.docx",
        "cb5f4e1977aaf0b9ceecc130b059211ab78ace24ef40c38e5b3ac9e2282e5fc3",
    ),
    UK: ("uk2.xml", "3bf44ca99e298df8d0d8593efe97d3c3e0bfc5f55b47c48b45e256c2d827463a"),
}


def read(url, folder):
    name, digest = SOURCES[url]
    if folder:
        raw = (folder / name).read_bytes()
    else:
        with urlopen(url, timeout=60) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{name} changed. Check the publication before reusing.")
    return raw


def row(age, outcome, text, factor, kind):
    match = re.fullmatch(r"(\d+\.\d+)\((\d+\.\d+)-(\d+\.\d+)\)", "".join(text.split()))
    if match is None:
        raise ValueError(f"Unexpected estimate {text}")
    value, low, high = (float(Decimal(x) * factor) for x in match.groups())
    assert 0 <= low <= value <= high <= 100000
    item = {
        "age": age,
        "sex": "All",
        "health": "All",
        "outcome": outcome,
        "value": value,
        "lo": low,
        "hi": high,
        "kind": kind,
        "events": None,
        "infections": None,
    }
    if high == 0:
        item["detail"] = (
            "The source reports 0.0000% and zero limits. This cannot exclude risk."
        )
    if age == "<3":
        item["detail"] = (
            "Table S5 uses under 3. The text says 0–3, which overlaps ages 3–11."
        )
    return item


def hong_kong(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
    tables = doc.findall(".//{*}body/{*}tbl")
    assert len(tables) == 5
    cells = [
        ["".join("".join(c.itertext()).split()) for c in r.findall("{*}tc")]
        for r in tables[4].findall("{*}tr")
    ]
    assert cells[0] == ["Agegroup", "Beforethelifting", "Afterthelifting"]
    assert cells[1][1:] == ["IFR", "HAR"] * 2 and cells[2][1:] == ["Mean", "95%CI"] * 4
    ages = [
        "<3",
        "3–11",
        "12–19",
        "20–29",
        "30–39",
        "40–49",
        "50–59",
        "60–69",
        "70–79",
        "80+",
        "All",
    ]
    assert [r[0].replace("-", "–").replace("Allage", "All") for r in cells[3:]] == ages
    for i, period in enumerate(("1 Jan – 30 May 2022", "1 Jun – 22 Oct 2022")):
        rows = []
        for age, source in zip(ages, cells[3:], strict=True):
            for outcome, pos in (("hospital", 3), ("death", 1)):
                mean, interval = source[pos + 4 * i : pos + 4 * i + 2]
                assert mean.endswith("%")
                rows.append(row(age, outcome, mean[:-1] + interval, 1000, "95% CI"))
        assert [(r["value"], r["lo"], r["hi"]) for r in rows[-2:]] == [
            [(1506.3, 1185.7, 1980.5), (274.8, 216.4, 361.4)],
            [(981.1, 786.3, 1378.8), (33.9, 27.2, 47.7)],
        ][i]
        yield {
            "id": f"hk-omicron-{i + 1}",
            "virus": "COVID-19",
            "country": "Hong Kong",
            "period": period,
            "title": "Hong Kong · Omicron",
            "source": "Deng et al. · Journal of Infection (2023) · Table S5",
            "url": "https://doi.org/10.1016/j.jinf.2023.02.033",
            "dataUrl": HK,
            "method": "An age-specific model estimated infections missed by testing as detection changed over time.",
            "note": "Testing, immunity and admission practices changed. Differences between periods cannot isolate the effect of lifting restrictions.",
            "definitions": {
                "hospital": "Reported hospital admissions associated with Omicron per estimated infection.",
                "death": "Reported deaths associated with Omicron per estimated infection.",
            },
            "rows": rows,
        }


def england(raw):
    table = ET.fromstring(raw).find(".//table-wrap[@id='Tab3']")
    assert "uninformative priors" in "".join(table.find("caption").itertext())
    cells = [["".join(c.itertext()).strip() for c in r] for r in table.findall(".//tr")]
    assert cells[0][2:] == ["Season 2012/13", "Season 2013/14", "Season 2014/15"]
    (p,) = [r for r in cells if r[0] == "P of ICU given infection"]
    assert p[1] == "pICU(·104)"
    for i, text in enumerate(p[2:]):
        item = row("All", "icu", text, 10, "95% credible interval")
        assert (item["value"], item["lo"], item["hi"]) == [
            (8.41, 4.58, 16.14),
            (7.13, 4.19, 13.38),
            (17.49, 8.48, 37.45),
        ][i]
        yield {
            "id": f"eng-flu-{2012 + i}",
            "virus": "Seasonal flu",
            "country": "England",
            "period": cells[0][i + 2].removeprefix("Season "),
            "title": "England · ICU and HDU",
            "source": "Corbella et al. · BMC Public Health (2018) · Table 3",
            "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC6020250/#Tab3",
            "dataUrl": UK,
            "method": "The authors modelled influenza infections from weekly intensive care and high-dependency admissions.",
            "note": "Includes high-dependency units. The model uses broad priors and gives wide intervals. ICU-only estimates have a narrower definition.",
            "definitions": {
                "icu": "Laboratory-confirmed influenza A or B with admission to intensive care or a high-dependency unit (ICU/HDU)."
            },
            "rows": [item],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, help="Use local hk-sup.docx and uk2.xml")
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    studies = [*hong_kong(read(HK, args.folder)), *england(read(UK, args.folder))]
    assert len(studies) == 5 and sum(len(s["rows"]) for s in studies) == 47
    payload = json.dumps(studies, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.check:
        if OUT.read_text(encoding="utf-8") != payload:
            raise ValueError("Observations differ from source tables")
    else:
        OUT.parent.mkdir(exist_ok=True, parents=True)
        OUT.write_text(payload, encoding="utf-8")
    print("Verified 47 estimates from 5 study periods")
