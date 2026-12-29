"""Static day-zero trial comparisons drawn from aggregate inputs."""

import csv
import json
import sys
from html import escape as h
from pathlib import Path

from synthetic import GIT, link

RESEARCH = Path(__file__).resolve().parents[1] / "research"
sys.path.insert(0, str(RESEARCH))
from lens.trial_comparison import estimate, rate_ratio

ROOT = RESEARCH / "data/trial-integrity"
TITLE = "Vaccine trials from day 0"
FILES = {"Pfizer": "pfizer_day0", "Moderna": "moderna_day0", "AstraZeneca": "az_day0"}
TRIALS = {
    "Pfizer": "C4591001 · Phase 2/3",
    "Moderna": "P301 · COVE",
    "AstraZeneca": "D8110C00001 · US, Chile & Peru",
}
WINDOWS = {
    "blind": "Blinded period",
    "d0": "Day 0 only",
    "d6": "Days 0–6",
    "d13": "Days 0–13",
    "d27": "Days 0–27",
    "all": "Through data cutoff",
}
GROUPS = {
    "all": "All dosed by assignment",
    "in": "Efficacy set only",
    "out": "Outside efficacy set",
    "itt": "Randomized, including undosed",
    "as_received": "First dose as received",
    "multi": "Include repeat enrollment records",
    "to_unblind": "Until actual unblinding",
    "no_external": "Stop before outside vaccination",
    "to_accidental": "Stop at accidental unblinding",
    "trial_safety": "Trial safety definition",
}
METRICS = {
    "cases": "Symptomatic COVID-19",
    "ae": "Any adverse event",
    "sae": "Serious adverse event",
    "deaths": "All-cause death",
}
COLORS = ["#007566", "#495ba4"]


def read(key):
    return json.loads((ROOT / (key + ".json")).read_text())


def rows(brand):
    data = read(FILES[brand])
    items = list(data["rows"])
    if isinstance(data.get("sensitivities"), list):
        items.extend(
            r
            for r in data["sensitivities"]
            if "window" in r and r.get("group") in GROUPS
        )
    return items


def lookup(brand, window="blind", group="all"):
    return next(
        row for row in rows(brand) if row["window"] == window and row["group"] == group
    )


def pair(values):
    return " vs ".join(f"{n:,}" for n in values)


def options(items):
    return "".join(f'<option value="{h(k)}">{h(v)}</option>' for k, v in items.items())


def pct(val):
    if val == 0:
        return "0%"
    return f"{val:.3%}" if abs(val) < 0.01 else f"{val:.2%}"


def metric(row, key, caption=None):
    counts = row.get(key)
    title = caption or METRICS[key]
    if counts is None:
        return f'<article class="dz-metric"><h3>{title}</h3><b>Unavailable</b><p>No complete comparable series for this window. A blank is unknown.</p></article>'
    stats = estimate(counts, row["n"])
    scale = max(stats["vaccine"], stats["placebo"], 1e-10)
    bars = ""
    for i, arm in enumerate(["Vaccine", "Placebo"]):
        val = stats[arm.lower()]
        bars += f"""<div class="dz-arm"><span>{arm}</span><b>{counts[i]:,} / {row["n"][i]:,}</b><strong>{pct(val)}</strong>
        <svg aria-hidden="true" viewBox="0 0 500 6" preserveAspectRatio="none"><rect width="500" height="6" fill="#eaf0f3"/><rect width="{val / scale * 500:.3f}" height="6" fill="{COLORS[i]}"/></svg></div>"""
    value = stats["efficacy" if key == "cases" else "rr"]
    ratio = "Crude efficacy" if key == "cases" else "Risk ratio"
    label = (
        "Undefined"
        if value is None
        else f"{value:.1%}"
        if key == "cases"
        else f"{value:.2f}×"
    )
    interval = "95% CI unavailable"
    if stats["rr_low"] is not None:
        interval = "95% CI " + (
            f"{stats['efficacy_low']:.1%} to {stats['efficacy_high']:.1%}"
            if key == "cases"
            else f"{stats['rr_low']:.2f} to {stats['rr_high']:.2f}"
        )
    if not any(counts):
        label = "0 vs 0"
    if row["group"] == "multi":
        interval = "Repeat records possible"
    diff = stats["difference"] * 10000
    delta = (
        f"{diff:+,.1f}"
        if abs(diff) >= 0.05
        else "0.0"
        if diff == 0
        else f"{diff:+,.3f}"
    )
    absolute = (
        f"95% CI {stats['difference_low'] * 10000:,.1f} to {stats['difference_high'] * 10000:,.1f}"
        if row["group"] != "multi"
        else "Records"
    )
    return f"""<article class="dz-metric"><h3>{title}</h3><div class="dz-effect"><b>{label}</b><span>{ratio}<small>{interval}</small></span></div>
    {bars}<div class="dz-delta"><b>{delta}</b> per 10,000 <span>{absolute}</span></div></article>"""


def totals(row, brand):
    vaccine, placebo = row["n"]
    notes = {
        "itt": "From randomization day, including people with no recorded injection. This changes the time origin.",
        "multi": "Record-level sensitivity only. People may appear more than once.",
        "as_received": "Grouped by known first product. Treatment received may differ from assignment.",
        "to_accidental": "Stop before the first accidental-unblinding deviation or the regular end, whichever came first. One placebo entry is lost.",
        "trial_safety": "Uses study-defined treatment received and safety period. This may extend past the end of the efficacy observation period.",
        "no_external": "Follow-up stops before the recorded outside vaccination. An inconsistent pre-entry date is omitted.",
        "to_unblind": "Follow-up is limited by the actual unblinding date and study exit.",
        "all": "Includes people omitted from the main efficacy analysis. Time starts on the first injection date.",
    }
    note = notes.get(
        row["group"],
        "Selection depends on events after assignment, including early illness. Within-set differences are descriptive.",
    )
    if row["window"] == "all":
        note += " Includes open-label follow-up. Some placebo recipients subsequently received vaccine."
    if (
        row["window"] != "all"
        and row.get("case_days")
        and row.get("cases")
        and row["cases"][1]
    ):
        a, b = row["case_days"]
        rate = 1 - row["cases"][0] * b / (row["cases"][1] * a)
        note += f" Using {a:,} vs {b:,} person-days to first case or censoring gives a rate-based reduction of {rate:.1%}."
    extra = ""
    if row.get("ae_plus_reactions"):
        extra = f" The AE panel excludes separately coded reactions. Adding those in the event file gives {pair(row['ae_plus_reactions'])} people."
    if row.get("severe") is not None:
        extra += f" Severe COVID-19 occurred in {pair(row['severe'])}."
    if (
        row.get("ae_without_earlier_times")
        and row["window"] == "d0"
        and row["group"] != "itt"
    ):
        extra += f" Removing timed onsets before injection gives {pair(row['ae_without_earlier_times'])} people with an adverse event."
    return f"""<div class="dz-selection" data-window="{h(row["window"])}" data-group="{h(row["group"])}" {"" if (row["window"], row["group"]) == ("blind", "all") else "hidden"}>
    <div class="dz-selected"><b>{vaccine + placebo:,} {("records" if row["group"] == "multi" else "participants")} · {WINDOWS[row["window"]]}</b>
    <p>{note}</p></div>
    <div class="dz-metrics">{"".join(metric(row, k) for k in METRICS)}</div>
    <p class="dz-fine">Bars compare the share in each arm with at least one dated outcome. Each panel has its own scale. Differences are vaccine minus placebo.{extra}</p></div>"""


def grid(head, rows, caption=""):
    return (
        "<table>"
        + (f"<caption>{caption}</caption>" if caption else "")
        + "<thead><tr>"
        + "".join(f'<th scope="col">{s}</th>' for s in head)
        + "</tr></thead><tbody>"
        + "".join(
            '<tr><th scope="row">'
            + str(r[0])
            + "</th>"
            + "".join(f"<td>{x}</td>" for x in r[1:])
            + "</tr>"
            for r in rows
        )
        + "</tbody></table>"
    )


def attrition_chart(data):
    marks = ""
    for level in [0, 25, 50, 75, 100]:
        y = 207 - 1.86 * level
        marks += f'<path d="M56 {y}H586" stroke="#d7e4e6"/><text x="49" y="{y + 5}" text-anchor="end">{level}%</text>'
    for day in [0, 27, 55, 83, 111, 139, 167]:
        marks += f'<text x="{56 + 530 * day / 167}" y="230" text-anchor="middle">{day}</text>'
    for i, a in enumerate(data):
        pts = [
            (56 + 530 * p["day"] / 167, 207 - 186 * p["at_risk"] / a["n"])
            for p in a["points"]
        ]
        points = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        marks += f'<polyline points="{points}" stroke="{COLORS[i]}" stroke-width="3.5" fill="none" stroke-dasharray="{"8 5" if i else "none"}"/>'
        for point, (x, y) in zip(a["points"], pts):
            marks += f'<circle cx="{x}" cy="{y}" r="4" fill="{COLORS[i]}"><title>Day {point["day"]} · {["Vaccine", "Placebo"][i]} · {point["at_risk"]:,} still followed</title></circle>'
    return f'<svg class="dz-curve" role="img" aria-label="Fraction still followed at the start of each day after injection, tabulated below" viewBox="0 0 610 244">{marks}</svg>'


def retention(brand):
    data = read("retention")[brand]
    if lookup(brand)["deaths"] != [a["deaths"] for a in data] or lookup(brand)["n"] != [
        a["n"] for a in data
    ]:
        raise ValueError("Check independent mortality analysis")

    def counts(k):
        return [r[k] for r in data]

    def line(label, k):
        return [label] + [f"{n:,}" for n in counts(k)]

    first, second = data
    cut = "13 March 2021" if brand == "Pfizer" else "26 March 2021"
    rr, lo, hi = rate_ratio(counts("deaths"), counts("person_days"))
    ends = [
        [k] + [f"{a['ends'][k]:,}" for a in data]
        for k in first["ends"]
        if any(a["ends"][k] for a in data)
    ]
    details = [
        line("Died in blinded period", "deaths"),
        line(
            "Later, before recorded unblinding", "deaths_after_blind_before_unmasking"
        ),
        line("On or after unblinding", "deaths_since_unmasking"),
        line("Total known by cutoff", "deaths_through_cut"),
    ]
    details += [
        line("Of total, on or after period two dose", "deaths_since_later_dose")
    ]
    series = []
    for a, b in zip(first["points"], second["points"]):
        series.append(
            [
                a["day"],
                pair([x["at_risk"] for x in (a, b)]),
                pair([x["deaths"] for x in (a, b)]),
                " vs ".join(f"{x['km_per_100k']:.1f}" for x in (a, b)),
            ]
        )
    extra = (
        "For 1,690 participants the end date matched the day before period two without matching unblinding minus one day, death, exit or cutoff. The trial’s period boundary and a participant learning their assignment can differ."
        if brand == "Moderna"
        else "All 41,461 recorded unblinding dates fell one day after the last blinded day. This includes scheduled disclosure as vaccine access expanded. Timing alone cannot establish improper unblinding."
    )
    extra2 = (
        "The original placebo group includes 19,661 people with a later study dose by cutoff. Two placebo-assigned deaths occurred on or after that dose."
        if brand == "Pfizer"
        else "One placebo death after study exit adds to the total. Four further deaths in the file occurred after this cutoff, giving 24 vs 20 across all records. Stopping before outside vaccination removes one inconsistent entry date and truncates 571 records, leaving 16 vs 15 deaths."
    )
    head = ["Date check", "Vaccine", "Placebo"]
    return f"""<section class="dz-detail">
    <div class="dz-section"><span>03 · {brand} / All dosed by assignment</span><h2>When did blinded observation end?</h2>
    <p>Each arm starts at 100%. The lines show the percentage still in blinded follow-up at the start of each day after injection.</p></div>
    <div class="dz-columns"><article class="dz-panel"><div class="dz-legend"><b>━ Vaccine</b><b>┅ Placebo</b></div>
    {attrition_chart(data)}
    <p>By day 167 only {first["points"][-1]["at_risk"] / first["n"]:.1%} vs {second["points"][-1]["at_risk"] / second["n"]:.1%} remained under blinded observation. An end to observation is not a recorded death.</p>
    <details><summary>Daily checkpoints and survival estimates</summary>
    {grid(["Day", "Still followed", "Deaths", "KM / 100k"], series)}
    <p>Vaccine vs placebo. Deaths accumulate through the end of each day. Kaplan–Meier (KM) estimates assume comparable subsequent mortality among participants censored and those still followed. Sparse deaths and selective exit make later estimates uncertain.</p></details></article>
    <article class="dz-panel"><h3>Last day counted</h3>{grid(head, ends)}
    <p>{extra}</p></article></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Who learned their assignment?</h3>
    {grid(head, [line("Unblinded in days 0–27", "unblind_first_28"), line("Unblinded by cutoff", "unblinded"), line("Period two dose by cutoff", "period_two_dose")])}
    <p>Participants can appear in more than one row. A period two dose means a recorded later trial exposure. A disclosure date alone does not establish a dose or who else knew the assignment.</p>
    <h3>Mortality per 100,000 person-years</h3><div class="dz-rate">{first["rate_per_100k_years"]:.1f} vs {second["rate_per_100k_years"]:.1f}</div>
    <p>Based on {pair(counts("person_days"))} blinded person-days. Rate ratio {rr:.2f}× (95% CI {lo:.2f} to {hi:.2f}). The interval includes both lower and higher mortality.</p></article>
    <article class="dz-panel"><h3>Deaths through {cut}</h3>
    {grid(head, details)}<p>{extra2}</p><p>These are deaths from all causes by original assignment. Later counts mix vaccine exposures. Causation cannot be inferred.</p></article></div></section>"""


def cohort_table(brand):
    columns = ["All dosed", "In efficacy set", "Outside set"]
    data = [lookup(brand, "blind", group) for group in ("all", "in", "out")]
    values = []
    for k, label in {"n": "People", **METRICS}.items():
        if not all(r.get(k) is not None for r in data):
            continue
        if data[0][k] != [sum(pair_) for pair_ in zip(data[1][k], data[2][k])]:
            raise ValueError("Cohort totals changed")
        values.append([label] + [pair(row[k]) for row in data])
    return grid(["Vaccine vs placebo"] + columns, values)


def controls(brand):
    items = rows(brand)
    groups = {k: v for k, v in GROUPS.items() if any(r["group"] == k for r in items)}
    windows = {k: v for k, v in WINDOWS.items() if any(r["window"] == k for r in items)}
    return f"""<div class="dz-controls"><label>Population<select data-pop>{options(groups)}</select></label>
    <label><span data-origin>From first dose</span><select data-follow>{options(windows)}</select></label>
    <button type="button" class="btn outline" data-clear>Reset</button></div>
    <b class="dz-page-label" data-chosen>All dosed by assignment</b><div aria-live="polite" aria-atomic="true">{"".join(totals(r, brand) for r in items if r["group"] in groups and r["window"] in windows)}</div>"""


def protocol(brand):
    data = lookup(brand)
    omitted = lookup(brand, "blind", "out")
    d0 = lookup(brand, "d0")
    explanation = brand_notes(brand, data, d0)
    return f"""<section class="dz-detail"><div class="dz-section"><span>02 · All blinded follow-up / {brand}</span><h2>{sum(omitted["n"]):,} dosed participants outside the efficacy set</h2>
    <p>All three columns start on day 0. This isolates who counted while keeping the time window fixed. The last two columns add up to the first.</p></div>
    <div class="dz-panel">{cohort_table(brand)}<p>{explanation[0]}</p></div>
    <div class="dz-columns">{"".join(f'<article class="dz-panel"><h3>{title}</h3><p>{text}</p></article>' for title, text in explanation[1:5])}</div>
    {trajectory(brand)}
    <div class="dz-columns">{"".join(f'<article class="dz-panel"><h3>{title}</h3><p>{text}</p></article>' for title, text in explanation[5:])}</div></section>"""


def methods():
    return f"""<section class="dz-panel dz-method"><div class="dz-section"><span>Reading the audit</span><h2>What is being compared?</h2></div>
    <p><b>Day 0</b> is the calendar day of injection, even if a time is missing. Days 0–27 include 28 dates. Randomization views start at assignment. Early illness can reflect an infection acquired earlier.</p>
    <p><b>Crude efficacy</b> is one minus the ratio of observed symptomatic case proportions. The adverse event and death panels show risk ratios. A value of 1× means equal proportions. The absolute difference shows how many more or fewer people had the outcome per 10,000. A zero denominator for a ratio makes it undefined.</p>
    <p><b>Uncertainty</b> · Approximate 95% confidence intervals (CI) use log risk ratios and Newcombe score intervals for differences. These assume independent participants and cannot correct for missed outcomes, exclusions or differential follow-up. Rare events give unstable estimates.</p>
    <p><b>Censoring</b> stops counting outcomes after the last eligible date. People remain in the denominator of crude proportions even if follow-up ends early. The time-based checks use observed time. After crossover the original arms no longer separate recipients from nonrecipients.</p>
    <p><b>Scope</b> · Dated records can establish when a reported event occurred. Missing reports cannot be reconstructed. A reported event need not be caused by vaccination. Collection rules, endpoints and observation windows differ across studies. Comparisons are within trials.</p>
    <h3>Trace the sources</h3>
    <p>{link("https://www.fda.gov/media/152256/download#page=40", "Pfizer FDA review")} · Tables 12 and 20. {link("https://www.fda.gov/media/156342/download#page=39", "Moderna FDA review")} · Tables 10 and 15. {link("https://cdn.clinicaltrials.gov/large-docs/27/NCT04470427/SAP_001.pdf", "Moderna statistical plan")}. {link("https://www.jci.org/articles/view/160565/sd/pdf/render/3", "AstraZeneca supplement")} · Tables 3, 5 and 9. {link("https://clinicaltrials.gov/study/NCT04516746?tab=results", "Trial registry results")}.</p>
    <p><b>Unresolved symptoms</b> · Pfizer recorded 543 vs 620 people with at least one unresolved illness during blinded follow-up. If every unresolved illness were a case, including overlaps only once, totals would be 675 vs 1,635. This deliberately extreme assumption tests sensitivity. It cannot confirm infections.</p>
    <p>These are independent recalculations from public disclosures. Each report uses a particular data cutoff. Later follow-up can add outcomes. We do not have independent death registration, original medical charts or complete AstraZeneca participant records. The checks cannot establish whether a discrepancy was intentional.</p>
    <div class="dz-links"><a href="https://djsho.eu/covid19/trial-day-zero/">Open interactive dashboard ↗</a>{link(GIT + "docs/TRIAL_DAY_ZERO.md", "Methods and code")} <a href="comparisons.csv" download>All comparisons ↓</a> <a href="retention.json">Follow-up data</a> <a href="../trial-data/">File inventory</a></div></section>"""


def article(brand):
    name = FILES[brand]
    if brand == "AstraZeneca":
        content = astra()
    else:
        content = f"""<div class="dz-section"><span>01 · {TRIALS[brand]}</span><h2>Who counts, and for how long?</h2>
        <p>Start with every valid assignment with a dated first injection. Switch to the people left out of the efficacy set or change the end of follow-up.</p></div>
        {controls(brand)}
        <p class="dz-callout">The crude comparisons use recorded outcomes. Missing dates, unequal observation and changes in treatment can affect them. A recorded adverse event does not establish a vaccine injury.</p>
        {protocol(brand)}{retention(brand)}"""
    return f"""<section data-trial="{brand}" {"hidden" if brand != "Pfizer" else ""}>
    <h2 class="dz-page-label">{brand} · {TRIALS[brand]}</h2>{content}
    <div class="dz-links"><a href="{name}.json">{brand} aggregate results ↗</a>
    {link(GIT + "scripts/" + name + ".py", "Analysis code")}
    <a href="../trial-data/?product={brand}#findings">Clinical record audit →</a><a href="#sources">Browse sources ↓</a></div></section>"""


def page():
    tabs = ""
    for b in FILES:
        qualifier = (
            f"{sum(lookup(b)['n']):,} dosed · individual files"
            if b != "AstraZeneca"
            else "32,380 dosed · published tables"
        )
        tabs += f'<a href="?product={b}" data-dz-product="{b}" aria-current="{str(b == "Pfizer").lower()}"><small>{qualifier}</small><strong>{b}</strong></a>'
    return f"""<div class="dz wrap"><div class="dz-head"><div><span>Clinical trials · 29 Dec 2026</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../heart-attacks/">Heart attacks ↗</a><a href="../diary-audit/">Diary audit ↗</a><a href="../missing-assessments/">Missed assessments &amp; deaths ↗</a><a href="../trial-data/">Trial audit</a><a href="comparisons.csv" download>Export CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="dz-print">Print / PDF</button></div></div>
    <p class="dz-lead">What changes when counting starts on injection day? Compare symptomatic illness, adverse events and deaths, then trace exclusions and unblinding.</p>
    <div role="group" aria-label="Select trial" class="dz-tabs">{tabs}</div>
    <noscript>Enable JavaScript to switch cohorts or download all results from the CSV above.</noscript>
    {"".join(article(b) for b in FILES)}
    {methods()}</div>"""


def export(dest):
    for name in [*FILES.values(), "retention", "reporting"]:
        filename = name + ".json"
        (dest / filename).write_bytes((ROOT / filename).read_bytes())
    records = []
    for brand, source_file in FILES.items():
        for r in rows(brand):
            for key, metric_label in METRICS.items():
                events = r.get(key)
                if events is None:
                    continue
                stats = estimate(events, r["n"])
                v, p = r["n"]
                if r["group"] == "multi":
                    stats = {
                        k: None if k.endswith(("_low", "_high")) else z
                        for k, z in stats.items()
                    }
                yr = r.get("years") or [None, None]
                days = r.get("case_days") or [None, None]
                records.append(
                    {
                        "product": brand,
                        "trial": TRIALS[brand],
                        "population": GROUPS.get(r["group"], r["group"]),
                        "follow_up": WINDOWS.get(r["window"], r["window"]),
                        "source_label": r.get("label", ""),
                        "outcome": "People with fatal adverse events"
                        if r.get("label") == "Primary safety analysis"
                        and key == "deaths"
                        else metric_label,
                        "vaccine_people": v,
                        "placebo_people": p,
                        "vaccine_events_people": events[0],
                        "placebo_events_people": events[1],
                        "vaccine_proportion": stats["vaccine"],
                        "placebo_proportion": stats["placebo"],
                        "difference_per_10000": stats["difference"] * 10000,
                        "difference_95_low": None
                        if stats["difference_low"] is None
                        else stats["difference_low"] * 10000,
                        "difference_95_high": None
                        if stats["difference_high"] is None
                        else stats["difference_high"] * 10000,
                        "risk_ratio": stats["rr"],
                        "rr_95_low": stats["rr_low"],
                        "rr_95_high": stats["rr_high"],
                        "crude_efficacy_fraction": stats["efficacy"]
                        if key == "cases"
                        else None,
                        "case_days_vaccine": days[0] if key == "cases" else None,
                        "case_days_placebo": days[1] if key == "cases" else None,
                        "reported_years_vaccine": yr[0],
                        "reported_years_placebo": yr[1],
                        "details": r.get(
                            "note",
                            "See "
                            + source_file
                            + ".json for outcome definitions and limits.",
                        ),
                    }
                )
    with (dest / "comparisons.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def astra():
    data = read("az_day0")
    panels = ""
    for i, r in enumerate(data["rows"]):
        cards = "".join(
            metric(r, k, "People with fatal events" if i == 8 else None)
            for k in METRICS
            if r.get(k) is not None
        )
        panels += f"""<article data-az-index="{i}" class="dz-panel dz-az-result">
        <div><span class="dz-kicker">{h(r["group"])} · {h(r["window"])}</span><h3>{h(r["label"])}</h3>
        <p>{h(r["note"])}</p><div class="dz-links">{link(r["url"], "Source table")}</div></div>{cards}</article>"""
    insights = "".join(
        f"""<article class="dz-panel"><h3>{h(q["title"])}</h3><p>{h(q["text"])}</p>
    <div class="dz-links">{link(q["url"], "Inspect source")}</div></article>"""
        for q in data["audit"]
    )
    choices = {
        str(i): row["label"] + " · " + row["window"]
        for i, row in enumerate(data["rows"])
    }
    return f"""<div class="dz-section"><span>01 · {TRIALS["AstraZeneca"]}</span>
    <h2>Which outcomes can we recalculate?</h2>
    <p>These are calculations from published totals. The broadest comparison includes all 32,380 participants in the released first-dose set. We cannot restore an excluded record, isolate injection day or verify individual dates from these tables.</p></div>
    <div class="dz-controls"><label>Population and window<select id="dz-az">{options(choices)}</select></label>
    <button class="btn outline" type="button" id="dz-all">Show all tables</button></div>
    <div aria-live="polite">{panels}</div>
    <p class="dz-fine">Bars compare the share in each arm with the outcome. Differences are vaccine minus placebo per 10,000. The safety tables group people by actual treatment. Case tables use assignment.</p>
    <div class="dz-callout"><b>Why the length of follow-up matters</b> · When observation continues after unblinding, the crude reduction in cases changes from 49.4% to 30.0%. The reduction using published person-time rates changes from 53.8% to 60.5%. The vaccine arm contributed much more observation time per person.</div>
    <div class="dz-section dz-az-checks"><span>02 · Trial documentation</span><h2>Deviations, exits and conflicting totals</h2></div>
    <div class="dz-columns">{insights}</div>"""


def brand_notes(brand, data, d0):
    if brand == "Moderna":
        return moderna_notes(data, d0)
    p = read("pfizer_day0")
    f = p["flow"]["dosed"]
    if p["deviations"]["day8"]["n"] != [52, 0] or f["unexplained_exclusion"] != [0, 0]:
        raise ValueError("Check Pfizer cluster and exclusion rules")
    details = grid(
        ["Overlapping reasons", "Vaccine", "Placebo"],
        [
            [label, *f[k]]
            for k, label in [
                ("assignment_or_spacing", "Product, missed dose or spacing"),
                ("important_by_day7", "Important deviation by dose 2 + 7 days"),
                ("early_unblinding", "Early unblinding flag"),
                ("oversight", "Investigator oversight"),
                ("eligibility", "Eligibility criteria"),
            ]
        ],
    )
    return [
        "We use the evaluable efficacy flag across all ages, including the separate HIV cohort. This differs from a delayed-start analysis. The FDA reported 128 vs 998 first cases from dose one in its age 16+ analysis. The broader calculation includes younger participants, previously excluded records and same-day illness.",
        (
            "Why were people left out?",
            "Replaying five overlapping rules reproduces every exclusion in this set. A total of 65 vs 39 people met more than one rule.</p>"
            + details
            + "<p>Of 43 people flagged for unreliable data due to oversight, 1 vs 5 had a confirmed case. They are included here.",
        ),
        (
            "52 dose errors at one site",
            "All 52 vaccine recipients with a day 8 unblinding date had an incorrect dose recorded on the same first-dose date at one site. All remained in the safety and first-dose sets. None was in the evaluable set. Of these, 29 had no second dose and 23 received a second dose after unblinding. Two had adverse events in the eight blinded days, rising to 12 in all available follow-up. No serious event or death was recorded for these 52.",
        ),
        (
            "Which deviations mattered?",
            "Among people aged 16+, the 240 vs 58 important-deviation exclusions include 203 vs 23 product deviations. Of those, 110 vs 0 involved unsuitable product and 76 vs 3 an incorrect dose. Including adolescents yields 240 vs 60, matching the FDA narrative. These flags can overlap.",
        ),
        (
            "Did early cases disappear?",
            "Of 48 vs 138 first cases in days 0–27, 41 vs 99 were outside the evaluable set. Early illness can prevent a second dose. In total, 174 vs 191 were recorded lost to follow-up and 123 vs 227 withdrew during blinded observation. The files cannot show outcomes after contact ended.",
        ),
        (
            "Before or after the injection?",
            f"On day 0, {pair(d0['ae'])} had an adverse event. Removing timed onsets before injection leaves {pair(d0['ae_without_earlier_times'])}. Both cases that day were in placebo. One lacked the after-dose flag. We kept both in the calendar-day count.",
        ),
        (
            "What if incomplete dates qualify?",
            f"Including every partial date that could overlap blinded follow-up changes the adverse-event upper counts to {pair(data['ae_upper'])} and serious-event counts to {pair(data['sae_upper'])}. These are bounds, not confirmed extra events. The ordinary adverse-event count excludes separately coded reactions and medication errors.",
        ),
        (
            "What the first dose rule changes",
            "There were 46,441 phase 2/3 randomization records. Excluding 12 repeat enrollments and 109 without a dose date gives 46,320. Three had a date but no first product. The separate mortality explorer requires a known product, so it has 46,317. Its blinded death counts agree.",
        ),
        (
            "Check the case definition",
            "We counted dated positive illness onsets. Including the disclosure day adds 1 vs 9 cases. We reproduced the FDA Table 20 first-case and at-risk counts. Our placebo surveillance time rounds to 7.873 rather than 7.874 thousand person-years. "
            + link(
                "https://www.fda.gov/media/152256/download#page=40",
                "FDA tables 12 and 20",
            ),
        ),
    ]


def moderna_notes(data, d0):
    p = read("moderna_day0")
    reasons = p["flow"]["reasons"]
    late = read("reporting")["late"]
    details = grid(
        ["First applicable reason", "Vaccine", "Placebo"],
        [[h(k), *v] for k, v in reasons.items()],
    )
    return [
        "We use the per-protocol flag. All 12 vs 34 cases and 2 vs 2 deaths during days 0–27 were outside this set. Illness or death can prevent a second injection. Requiring two doses selects for people who survived long enough to get both.",
        (
            "Who was excluded?",
            "The categories below apply one reason at a time in the order shown. Of 30,415 valid assignments, 69 did not have a first injection. Eight additional enrollment records were flagged invalid, including five dosed records.</p>"
            + details
            + "<p>Table 10 prints 14,297 vaccine participants. Subtracting 459 from 14,746 gives 14,287, matching Table 15 and the participant file. "
            + link("https://www.fda.gov/media/156342/download#page=39", "FDA review"),
        ),
        (
            "When did a deviation remove a participant?",
            "The deviation log flags 3,955 vs 4,800 people for significant deviations in Part A. Of these, 3,432 vs 4,203 remained per protocol. The trial used narrower exclusion criteria. All 61 deviation rows absent from the analysis file linked to screening failures. By the end of blinded follow-up, 160 vs 189 had been lost and 142 vs 228 had withdrawn consent.",
        ),
        (
            "Which events were reported late?",
            f'Code I12.01 flags {pair(late["rows"])} delayed reports affecting {pair(late["people"])} people. Sites recorded a missed 24-hour reporting deadline for a serious event or event of special interest. Of those people, {pair(late["with_covid_ae"])} also had a COVID-19 entry during blinded follow-up. The records do not identify which specific event was late. <a href="reporting.json">Inspect timing ↗</a>',
        ),
        (
            "Missing assessments and deaths",
            "Missing assessment flags affected 1,921 vs 2,174 participants. Blinded deaths split 8 vs 1 among flagged people and 8 vs 14 among everyone else. All 12 flags preceded death. Seven of the nine people had diary gaps. <a href='../missing-assessments/'>Inspect causes, timing and medical history ↗</a> This exploratory grouping depends on events after assignment, so the two subsets cannot estimate a vaccine effect.",
        ),
        (
            "What if we move the end date?",
            "Extending follow-up to the day before recorded unblinding, subject to study exit and cutoff, changes cases from 75 vs 844 to 75 vs 858. Serious events rise from 265 vs 288 to 267 vs 293. Deaths stay at 16 vs 15. Two placebo records have a period two exposure before recorded unblinding.",
        ),
        (
            "Accidental unblinding",
            "The deviation log lists 3 vs 2 participants, of whom 2 vs 2 remained per protocol. The deviation date preceded the formal disclosure date for 1 vs 2. Stopping before the first such incident leaves the serious-event, case and death totals unchanged. These logs do not establish which staff or participants knew the assignment.",
        ),
        (
            "Cases from day 0",
            "We counted adjudicated symptomatic cases by onset. Keeping cases after earlier infection adds 1 vs 3 to the trial’s first-dose time-to-event counts of 74 vs 841. Requiring the protocol’s delayed start and population yields 55 vs 744. The released time variable starts at randomization, which preceded injection for 22 vs 17 people.",
        ),
        (
            "Timing of adverse events",
            f"Day 0 includes {pair(d0['ae'])} people with an adverse event, or {pair(d0['ae_without_earlier_times'])} after removing known earlier times. Assigning every undated event to blinded follow-up gives an upper limit of {pair(data['ae_upper'])} vs the dated totals above. Including serious reactions adds one vaccine-arm participant to the blinded serious count. The ordinary count excludes reaction rows.",
        ),
    ]


def trajectory(brand):
    early = []
    for w in ["d0", "d6", "d13", "d27", "blind"]:
        r = lookup(brand, w)
        early.append(
            [WINDOWS[w]] + [pair(r[k]) for k in ("cases", "ae", "sae", "deaths")]
        )
    data = read(FILES[brand])
    reasons = (
        data["flow"]["reasons"]
        if brand == "Moderna"
        else {
            "eligibility": "Eligibility criteria",
            "assignment_or_spacing": "Dose or timing",
            "important_by_day7": "Important deviation",
            "oversight": "Investigator oversight",
            "early_unblinding": "Early unblinding flag",
        }
    )
    review = []
    for k in reasons:
        row = next(
            r for r in data["subsets"] if r["window"] == "blind" and r["group"] == k
        )
        review.append(
            [h(k if brand == "Moderna" else reasons[k])]
            + [pair(row[i]) for i in ("n", "cases", "ae", "sae", "deaths")]
        )
    narrow = lookup(brand, "blind", "in")
    broad = lookup(brand)
    ve = [estimate(row["cases"], row["n"])["efficacy"] for row in [narrow, broad]]
    return f"""<div class="dz-trajectory"><div class="dz-section"><span>{brand} · Day 0 through blinded follow-up</span>
    <h2>How much changes when we include everyone dosed?</h2>
    <p>Holding the start date fixed, the crude reduction in symptomatic cases changes from <b>{ve[0]:.1%}</b> in the efficacy set to <b>{ve[1]:.1%}</b> among all dosed by assignment. Selection and observation time can both affect the difference.</p></div>
    <div class="dz-panel"><h3>Cumulative counts from injection day</h3>
    {grid(["Vaccine vs placebo", "Cases", "Any AE", "Serious AE", "Deaths"], early)}
    <p>Each row includes all earlier days. AE means adverse event. Each person is counted once per outcome. All rows use the full dosed group.</p>
    <h3>Blinded outcomes by exclusion reason</h3>
    {grid(["Reason", "People", "Cases", "Any AE", "Serious AE", "Deaths"], review)}
    <p>{"Reasons can overlap. A person may appear in multiple rows." if brand == "Pfizer" else "Reasons follow the priority order shown. Each person appears once."} The reason can be recorded after the event. The table cannot establish why an illness or death occurred.</p></div></div>"""
