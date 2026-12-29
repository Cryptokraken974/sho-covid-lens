"""COVID-19 and seasonal flu among adults attending emergency departments."""

# Hedberg et al., doi:10.1093/cid/ciad660. Pairs are COVID-19 then influenza.
# Table 1 gives age denominators, Figure 4 gives event counts and Table 2
# independently supplies totals. See research/docs/FLU.md for blank cells.
# Age, patients, intensive care admissions, deaths from any cause by day 30.
_AGES = (
    ("18–44", (960, 453), (13, 1), (5, 0)),
    ("45–54", (440, 82), (18, 0), (9, 0)),
    ("55–64", (636, 105), (34, 1), (26, 1)),
    ("65–74", (767, 147), (31, 3), (41, 1)),
    ("75+", (2030, 312), (44, 6), (300, 26)),
)
_TOTALS = ((4833, 1099), (140, 11), (381, 28))
_ARTICLE = "https://pmc.ncbi.nlm.nih.gov/articles/PMC11006100/#ciad660-"


def _row(label, patients, events):
    assert all(0 <= n <= d and d > 0 for n, d in zip(events, patients, strict=True))
    return {
        "label": label,
        "value": round(100 * events[0] / patients[0], 1),
        "secondary": round(100 * events[1] / patients[1], 1),
        "detail": (
            f"COVID-19 {events[0]:,} of {patients[0]:,} · "
            f"Flu {events[1]:,} of {patients[1]:,}"
        ),
    }


def charts():
    for column, totals in enumerate(_TOTALS, start=1):
        assert tuple(sum(r[column][j] for r in _AGES) for j in (0, 1)) == totals

    patients, icu, deaths = _TOTALS
    overall = [
        _row("ICU admission", patients, icu),
        _row("30-day death", patients, deaths),
    ]
    assert [(r["value"], r["secondary"]) for r in overall] == [(2.9, 1.0), (7.9, 2.5)]
    common = {
        "kind": "bars",
        "legend": ["COVID-19", "Seasonal flu"],
        "scope": "Adults at six Stockholm emergency departments · 2021–22 · Omicron era for COVID-19",
        "unit": "% of emergency patients in each group",
        "decimals": 1,
        "source": "Hedberg et al. · Figure 4",
        "url": _ARTICLE + "F4",
    }
    return [
        {
            **common,
            "tab": "COVID vs flu",
            "title": "Intensive care and 30-day mortality",
            "sentence": "A larger share of the COVID-19 group entered intensive care, and a larger share died from any cause within 30 days.",
            "rows": overall,
            "note": "The COVID-19 group was older (median 70 vs 56). These unadjusted percentages apply only to emergency patients. The outcomes can overlap.",
            "source": "Hedberg et al. · Table 2",
            "url": _ARTICLE + "T2",
        },
        {
            **common,
            "tab": "ICU by age",
            "title": "Intensive care admission by age",
            "sentence": "Among emergency patients aged 55–64, 34 of 636 with COVID-19 and 1 of 105 with flu entered intensive care.",
            "rows": [_row(age, n, events) for age, n, events, _ in _AGES],
            "note": "ICU admission is one measure of severe illness and depends on care decisions. Only 11 flu patients entered intensive care across all ages.",
        },
        {
            **common,
            "tab": "Death by age",
            "title": "Death from any cause within 30 days by age",
            "sentence": "In both groups, patients aged 75 and older had the highest proportion of deaths within 30 days of the emergency visit.",
            "rows": [_row(age, n, events) for age, n, _, events in _AGES],
            "note": "The study counted deaths from any cause. Small groups give uncertain estimates, and zero observed deaths cannot rule out risk.",
        },
    ]
