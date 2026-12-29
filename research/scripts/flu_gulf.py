"""Reproduce the Gulf infection estimates from pinned open-access table XML.

See docs/FLU_GULF.md for definitions, source links and licensing. Standard
library only. A directory can supply both XML files for an offline replay.
"""

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

OUT = Path(__file__).resolve().parents[1] / "data/respiratory/gulf.json"
QATAR = "PMC8440606.1"
GLOBAL = "PMC8871594.1"
SHA = {
    QATAR: "aeb0dc487311ea1c15102fae0a2fe7ab77aac891a3b2b5ff130f94216a3f6836",
    GLOBAL: "4ba32fa090790131fff821219c8754cbebe9455c42ec0fef90259b1f6ef44c9c",
}
DATES = [
    ("20200415", "15 Apr 2020", "April 15, 2020"),
    ("20200715", "15 Jul 2020", "July 15, 2020"),
    ("20201015", "15 Oct 2020", "Oct 15, 2020"),
    ("20210101", "1 Jan 2021", "Jan 1, 2021"),
]


def xml_url(version):
    return f"https://pmc-oa-opendata.s3.amazonaws.com/{version}/{version}.xml"


def read_table(version, identifier, directory):
    if directory:
        raw = (directory / (version + ".xml")).read_bytes()
    else:
        with urlopen(xml_url(version), timeout=60) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != SHA[version]:
        raise ValueError(f"{version} changed. Review the source before rebuilding.")
    root = ET.fromstring(raw)
    if root.findtext(".//article-id[@pub-id-type='pmcid-ver']") != version:
        raise ValueError("Unexpected article")
    table = root.find(f".//table-wrap[@id='{identifier}']/table")
    if table is None:
        raise ValueError("Source table missing")

    def cells(tr):
        return [" ".join("".join(c.itertext()).split()) for c in tr]

    return cells(table.find("thead/tr")), [cells(r) for r in table.findall("tbody/tr")]


def estimate(age, outcome, text, base):
    # Source units are per 1,000, per 10,000 or percentages. Rescale every
    # published limit, keeping the precision of the rounded source cells.
    text = text.replace("·", ".")
    percent = "%" if base == 100 else ""
    cell = re.fullmatch(r"(\d+\.\d+)" + percent + r" \((\d+\.\d+)–(\d+\.\d+)\)", text)
    if cell is None:
        raise ValueError(f"Unrecognised source cell {text}")
    value, low, high = (float(Decimal(x) * 100000 / base) for x in cell.groups())
    assert 0 <= low <= value <= high <= 100000
    row = {
        "age": age,
        "sex": "All",
        "health": "All",
        "outcome": outcome,
        "value": value,
        "lo": low,
        "hi": high,
        "kind": "95% uncertainty interval" if base == 100 else "95% credible interval",
        "events": None,
        "infections": None,
    }
    if high == 0:
        row["detail"] = (
            "The model reports 0.00 per 10,000 at this precision. Risk could still be positive."
        )
    return row


def qatar(directory):
    header, data = read_table(QATAR, "Tab2", directory)
    assert "acute-care" in header[1] and "ICU" in header[2]
    assert all("per 1000 infections" in header[k] for k in (1, 2))
    assert "fatality" in header[5] and "per 10,000 infections" in header[5]
    assert [r[0] for r in data] == [
        *(f"{lo}–{lo + 9}" for lo in range(0, 80, 10)),
        "80 +",
        "Overall population",
    ]
    rows = []
    for r in data:
        age = {"80 +": "80+", "Overall population": "All"}.get(r[0], r[0])
        # Do not add admissions across bed types. Figure S2 permits transfers.
        rows.extend(
            [
                estimate(age, "hospital", r[1], 1000),
                estimate(age, "icu", r[2], 1000),
                estimate(age, "death", r[5], 10000),
            ]
        )
    assert [(r["value"], r["lo"], r["hi"]) for r in rows[-3:]] == [
        (1310, 1282, 1324),
        (160, 158, 161),
        (18.5, 17.4, 19.5),
    ]
    return {
        "id": "qatar-2020",
        "virus": "COVID-19",
        "country": "Qatar",
        "period": "Epidemic onset – 22 Nov 2020",
        "title": "Qatar national model",
        "source": "Seedat et al. · Scientific Reports (2021) · Table 2",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8440606/#Tab2",
        "dataUrl": xml_url(QATAR),
        "method": "A national model used antibody surveys, PCR testing and hospital records to include undiagnosed infections.",
        "note": "The population was unusually young. Acute-care admissions included isolation and precautionary care. Transfers to ICU can overlap.",
        "definitions": {
            "hospital": "Admission to an acute-care bed only. ICU beds are reported separately.",
            "icu": "Admission to an intensive care bed, including transfers from acute care.",
            "death": "Death attributed to COVID-19 in the national model.",
        },
        "rows": rows,
    }


def snapshots(directory):
    header, data = read_table(GLOBAL, "tbl2", directory)
    fields = [c for c in header if c]
    assert fields[:4] == ["IFR, " + d for _, _, d in DATES]
    assert fields[4].startswith("Age-standardised IFR")
    for country, code, note, values in [
        (
            "United Arab Emirates",
            "uae",
            "UAE infection risk was predicted from a global model. Its survey inventory lists no UAE serosurvey.",
            [246, 194, 170, 161],
        ),
        (
            "Qatar",
            "qatar",
            "Estimates use Qatar’s age structure. The separate national model covers a different period and uses different data.",
            [77, 61, 54, 52],
        ),
    ]:
        (cells,) = [row for row in data if row[0] == country]
        assert len(cells) == 9
        # The last four estimates refer to a standard population. Use the four
        # all-age estimates that retain each country's own age structure.
        for (date, label, _), cell, check in zip(
            DATES, cells[1:5], values, strict=True
        ):
            row = estimate("All", "death", cell, 100)
            assert row["value"] == check
            yield {
                "id": f"{code}-ifr-{date}",
                "virus": "COVID-19",
                "country": country,
                "period": label,
                "title": "Global mortality model",
                "source": "COVID-19 Forecasting Team · The Lancet (2022) · Table 2",
                "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8871594/#tbl2",
                "dataUrl": xml_url(GLOBAL),
                "method": "A multi-country model related antibody surveys to estimated COVID-19 deaths, accounting for waning antibodies and age.",
                "note": note,
                "definitions": {
                    "death": "Estimated deaths attributable to COVID-19 per infection at this date, across all ages."
                },
                "rows": [row],
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--xml-dir", type=Path, help="Local copy of both versioned XML files"
    )
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    studies = [qatar(args.xml_dir), *snapshots(args.xml_dir)]
    assert len({study["id"] for study in studies}) == 9
    assert sum(len(s["rows"]) for s in studies) == 38
    content = json.dumps(studies, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.check:
        if OUT.read_text(encoding="utf-8") != content:
            raise ValueError("Public Gulf data differ from the source tables")
    else:
        OUT.parent.mkdir(exist_ok=True, parents=True)
        OUT.write_text(content, encoding="utf-8")
    print("Verified 38 estimates from two source tables")


if __name__ == "__main__":
    main()
