"""Reproduce the two seasonal influenza series using published tables only.

Run with --check to verify the current aggregate release or --verify DIR to
check the inputs against the original tables. See docs/FLU_SEASONS.md.
"""

import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "data/respiratory/seasons.json"
NL_ARTICLE = "https://rivm.openrepository.com/server/api/core/bitstreams/03667b65-9517-4c31-8a02-6a43ad80f881/content"
NL_SUPPLEMENT = (
    "https://ars.els-cdn.com/content/image/1-s2.0-S1755436517301895-mmc1.pdf"
)
HK_ARTICLE = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC5425986/fullTextXML"
HK_SURVEILLANCE = "https://pmc-oa-opendata.s3.amazonaws.com/PMC5425986.1/12879_2017_2432_MOESM1_ESM.csv"

# Backer et al., Epidemics, Table 1. Ages inclusive, then probabilities
# PER 1,000 INFECTIONS in this order: hospital low, high, death low, high.
NL = [
    (0, 4, 21, 21, 0.009, 0.36),
    (5, 14, 0.87, 5.6, 0.00037, 0.096),
    (15, 44, 1.1, 6.4, 0.007, 0.26),
    (45, 59, 1.7, 11, 0.014, 0.56),
    (60, 64, 3, 9.5, 0.084, 2.8),
    (65, 69, 4.3, 8.4, 1.2, 5.5),
    (70, 74, 8, 16, 2.3, 10),
    (75, 79, 14, 27, 5.1, 23),
    (80, 84, 38, 75, 14, 64),
    (85, 99, 93, 180, 35, 160),
]
# 2015 simulated mean infections, admissions, deaths (Table 2).
TOTAL = (1170000, 6572, 2058)
# Supplement Table S5 low/high mean symptomatic counts in successive five-year
# age bands. Under the model's common P(ILI|infection), this common factor
# cancels when computing relative weights. Never divide events by these counts.
WEIGHTS = [
    (24321, 596),
    (31741, 2207),
    (30507, 3146),
    (22085, 2513),
    (20110, 1685),
    (21436, 1735),
    (23665, 1967),
    (23324, 2400),
    (24557, 3405),
    (25574, 4537),
    (21419, 5283),
    (11345, 7082),
    (6539, 6571),
    (5073, 5644),
    (3073, 3765),
    (1834, 2683),
    (983, 1902),
    (394, 1164),
    (89, 547),
    (0, 140),
]

# Kwok et al., Table 3. Seasonal A(H3N2) only. Rounds, sample span, estimated
# infections, then (events, published rate, lower, upper) per 10,000 infections.
HK = [
    (
        "2–3",
        "Nov 2009 – Mar 2011",
        520000,
        (5300, 102, 69.3, 151),
        (409, 7.87, 5.35, 11.6),
    ),
    (
        "1–2",
        "Jul 2009 – Feb 2010",
        158000,
        (942, 59.6, 29.3, 120),
        (73, 4.62, 2.27, 9.30),
    ),
    (
        "3–4",
        "Dec 2010 – Dec 2011",
        67800,
        (476, 70.2, 24.3, 191),
        (37, 5.46, 1.89, 14.9),
    ),
]


def row(
    outcome,
    value,
    *,
    age="All",
    health="All",
    lo=None,
    hi=None,
    events=None,
    infections=None,
    detail="",
):
    assert 0 < value <= 100000
    if lo is not None:
        assert 0 <= lo <= value <= hi <= 100000
    if events is not None:
        assert math.isclose(value, events * 100000 / infections, rel_tol=0.0001)
    return {
        "age": age,
        "sex": "All",
        "health": health,
        "outcome": outcome,
        "value": round(value, 4),
        "lo": lo,
        "hi": hi,
        "kind": "95% CI" if lo is not None else None,
        "events": events,
        "infections": infections,
        "detail": detail,
    }


def weighted(age_min, age_max, outcome):
    """Approximate mean risk across medical-risk bands, using the model mix."""
    assert age_min % 5 == 0 and age_max % 5 == 4
    numerator = denominator = 0
    for start in range(age_min, age_max + 1, 5):
        (rates,) = [r for r in NL if r[0] <= start and r[1] >= start + 4]
        for risk, weight in enumerate(WEIGHTS[start // 5]):
            numerator += weight * rates[(2 if outcome == "hospital" else 4) + risk]
            denominator += weight
    return 100 * numerator / denominator


def netherlands():
    rows = []
    for outcome, idx in (("hospital", 1), ("death", 2)):
        rate = 100000 * TOTAL[idx] / TOTAL[0]
        # Independent check on scale and weighting using the Table 2 totals.
        assert math.isclose(weighted(0, 99, outcome), rate, rel_tol=0.02)
        rows.append(
            row(
                outcome,
                rate,
                events=TOTAL[idx],
                infections=TOTAL[0],
                detail="Table 2 · Ratio of simulated mean counts under the 2015 vaccination programme.",
            )
        )
        # Match the age bands reported in the Dutch COVID-19 study.
        starts = (
            list(range(0, 81, 10)) if outcome == "hospital" else [0, 50, 60, 70, 80]
        )
        for start, end in zip(starts, [*starts[1:], 100], strict=True):
            age = f"{start}–{end - 1}" if start < 80 else "80+"
            rows.append(
                row(
                    outcome,
                    weighted(start, end - 1, outcome),
                    age=age,
                    detail="Derived from Tables 1 and S5 using the model’s age and risk mix. The oldest age modelled is 99.",
                )
            )
    for low, high, *values in NL:
        for i, value in enumerate(values):
            rows.append(
                row(
                    "hospital" if i < 2 else "death",
                    100 * value,
                    age=f"{low}–{high}",
                    health=["Low medical risk", "High medical risk"][i % 2],
                    detail="Table 1 · Model probability per infection. Risk groups reflect medical indications for flu vaccination and assumptions about frailty.",
                )
            )
    assert len(rows) == 56
    return {
        "id": "nl-seasonal-2015",
        "virus": "Seasonal flu",
        "country": "Netherlands",
        "period": "2015 model",
        "title": "Dutch seasonal flu model",
        "source": "Backer et al. · Epidemics · Tables 1–2 and S5",
        "url": NL_ARTICLE + "#page=5",
        "dataUrl": NL_SUPPLEMENT + "#page=42",
        "method": "A model used 11 seasons of GP reports and tests, correcting for people without symptoms or a GP visit.",
        "note": "Simulated for 2015 using Dutch and UK data. Clinical risk includes assumptions about frailty. Age-only rows use model weights. No ICU or sex-specific risks were published.",
        "definitions": {
            "hospital": "Modelled admissions for flu complications using UK hospital data and, from age 60, Dutch mortality and hospital fatality estimates.",
            "death": "Modelled flu-attributable deaths using UK rates below age 60 and Dutch mortality estimates at older ages.",
        },
        "rows": rows,
    }


def hong_kong():
    for rounds, period, n, hospital, death in HK:
        rows = []
        for outcome, (events, rate, lo, hi) in (
            ("hospital", hospital),
            ("death", death),
        ):
            calculated = 100000 * events / n
            assert math.isclose(calculated, rate * 10, rel_tol=0.002)
            rows.append(
                row(
                    outcome,
                    calculated,
                    events=events,
                    infections=n,
                    lo=round(10 * lo, 2),
                    hi=round(10 * hi, 2),
                    detail="Both counts are estimates. The interval covers uncertainty in infection numbers only.",
                )
            )
        yield {
            "id": "hk-h3n2-" + rounds.replace("–", "-"),
            "virus": "Seasonal flu",
            "country": "Hong Kong",
            "period": period,
            "title": f"Seasonal A(H3N2) · rounds {rounds}",
            "source": "Kwok et al. · BMC Infectious Diseases (2017) · Table 3",
            "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC5425986/#Tab3",
            "dataUrl": HK_SURVEILLANCE,
            "method": "Changes in antibody levels among unvaccinated participants were weighted by age to estimate infections across Hong Kong.",
            "note": "The dates span blood collection rounds. The main H3N2 wave fell between rounds 2 and 3. The study modelled excess events without linking individual admissions or deaths to infections.",
            "definitions": {
                "hospital": "Estimated excess respiratory hospitalisations attributed to seasonal A(H3N2).",
                "death": "Estimated excess deaths from all causes attributed to seasonal A(H3N2).",
            },
            "rows": rows,
        }


def verify(path):
    """Optional independent extraction from the public PDF, XML and CSV files."""

    def read(name):
        return subprocess.check_output(
            ["pdftotext", "-layout", str(path / name), "-"], encoding="utf-8"
        ).split("\f")

    article = read("dutch.pdf")
    age_rows = []
    for line in article[4].splitlines():
        if re.match(r"^ +\d+–", line):
            cols = line.split()
            age_rows.append((*map(int, cols[0].split("–")), *map(float, cols[1::2])))
    assert age_rows == NL
    for label, number in zip(
        ("Infections", "Hospitalisations", "Deaths"),
        ("1.17 × 10", "6572", "2058"),
        strict=True,
    ):
        assert re.search(r"(?m)^\s*" + label + r"\s+" + re.escape(number), article[5])
    text = read("si.pdf")[41].split("symptomatic cases")[1]
    weights = [
        tuple(map(int, re.findall(r" (\d+) \(", line)[:2]))
        for line in text.splitlines()
        if re.match(r"^ +\d+-", line)
    ]
    assert weights == WEIGHTS
    tab = ET.parse(path / "hk.xml").find(".//table-wrap[@id='Tab3']")
    lines = [["".join(x.itertext()) for x in tr] for tr in tab.iter("tr")]
    assert "10,000" in lines[0][-1]
    for rounds, _, n, hospital, death in HK:
        for first, expected in [(4, death), (16, hospital)]:
            assert lines[first][-5] == "A(H3N2)"
            cols = lines[first + int(rounds[0]) - 1]
            assert int(cols[-3]) == n and int(cols[-2]) == expected[0]
            assert tuple(map(float, re.findall(r"[\d.]+", cols[-1]))) == expected[1:]
    raw = path / "hk.csv"
    assert (
        hashlib.sha256(raw.read_bytes()).hexdigest()
        == "529668cdf36f5e07df2397f14b8f474739bb312ce6e6c2770c9a0506730b7b66"
    )
    with raw.open(encoding="utf-8", newline="") as stream:
        counts = list(csv.DictReader(stream))
    assert (
        len(counts) == 762
        and sum(int(r["A.H3N2"]) for r in counts if r["year"] == "2010") == 4258
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    result = [netherlands(), *hong_kong()]
    if args.check:
        assert result == json.loads(TARGET.read_text(encoding="utf-8"))
    else:
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        TARGET.write_text(
            json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    print(sum(len(t["rows"]) for t in result), "seasonal flu estimates")
