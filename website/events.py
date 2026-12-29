"""Static audit of the separate adverse-event records for missed diary weeks."""

import csv
from html import escape as h

from assessments import heading
from diaries import LABELS, score
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, pair, read

TITLE = "Pfizer’s 84 adverse events"
FILES = {
    "pfizer_events": "Event counts",
    "pfizer_serious_narratives": "Record checks",
    "pfizer_safety_tables": "Age 16+",
    "pfizer_youth_safety": "Age 12–15",
}
ARM = ["Vaccine", "Placebo"]
GROUP = {"main": "Main, 16+", "youth": "Ages 12–15", "subgroup": "Stable HIV, 16+"}


def switch(key, label, choices):
    buttons = "".join(
        f'<button type="button" value="{k}" aria-pressed="{str(i == 0).lower()}">{s}</button>'
        for i, (k, s) in enumerate(choices)
    )
    return f'<div role="group" aria-label="{label}" data-switch="{key}">{buttons}</div>'


def strip(values, limit):
    x = 0
    parts = []
    for i, n in enumerate(values):
        width = 100 * n / limit
        parts.append(
            f'<rect class="ev-c{i}" x="{x:.4f}%" width="{width:.4f}%" height="100%"/>'
        )
        x += width
    return (
        '<svg aria-hidden="true" width="100%" height="12">' + "".join(parts) + "</svg>"
    )


def chart(rows, metric, labels, title):
    cap = max(sum(r[metric]) for r in rows)
    legend = "".join(f'<span class="ev-c{i}">{s}</span>' for i, s in enumerate(labels))
    items = ""
    for r in rows:
        counts = r[metric]
        name = h(LABELS.get(r["label"], r["label"]))
        nums = "".join(
            f'<span class="ev-c{i}"><span class="ev-sr">{labels[i]} </span>{n}</span>'
            for i, n in enumerate(counts)
        )
        items += f'<li><span>{name}</span>{strip(counts, cap)}<b>{sum(counts)}</b><span class="ev-nums">{nums}</span></li>'
    return f'<div class="ev-chart cols{len(labels)}"><div class="ev-key"><strong>{title}</strong>{legend}</div><ul>{items}</ul></div>'


def overview():
    return """
    <section class="ev-flow" aria-label="How the records were counted">
    <article><span>Event log → analysis file</span><strong>84 <em>/ 84</em></strong><b>Events matched</b><p>65 vaccine · 19 placebo</p></article>
    <article><span>Count each person once</span><strong>38</strong><b>People with events</b><p>27 vaccine · 11 placebo</p></article>
    <article><span>Remove only these events</span><strong>32</strong><b>Fewer people counted</b><p>23 vaccine · 9 placebo</p></article></section>
    <div class="dz-selected"><p><b>Why 32?</b> Six of the 38 people had other qualifying events between dose 1 and one month after dose 2. The other 32 needed one of these 84 records to count in their group’s published total. <a href="#reports">Check the arithmetic ↓</a></p></div>
    """


def patterns(b):
    days = chart(b["day"], "events", ARM, "Calendar day")
    hours = chart(b["hours"], "events", ARM, "Elapsed time")
    rows = b["dose"] + b["age"] + b["sex"]
    totals = chart(rows, "events", ARM, "Events")
    persons = grid(
        ["Group", *ARM],
        [
            [
                r["label"],
                *[score(n, d) for n, d in zip(r["people"], r["eligible"], strict=True)],
            ]
            for r in [b["total"]] + rows
        ],
    )
    return f"""
    <section id="patterns" class="ma-page">{heading("02 · The first seven days", "When did events start and who was affected?", "These 686 missed weeks involved 649 people. The graphs count records from the separate safety log. A person could report several events, and each event appears once in each breakdown.")}
    <div class="dz-columns">
    <article class="dz-panel"><h3>Time since injection</h3>
    {switch("time", "Time since injection", [("day", "Calendar days"), ("hours", "Elapsed hours")])}
    <div data-time="day">{days}
    <p><b>72 of 84</b> began on the injection date or the next day. Four of the 39 day-zero records have no onset time, so their order relative to injection is uncertain.</p></div>
    <div data-time="hours">{hours}
    <p><b>53 of 57 timed events</b> began within 24 hours. Median onset was 9 h 51 min. All four recorded at 30 minutes were in two placebo recipients. The other 27 events have a date only.</p></div></article>
    <article class="dz-panel"><h3>Dose, age and sex</h3>
    {switch("unit", "Counting unit", [("events", "Event counts"), ("people", "People affected")])}
    <div data-unit="events">{totals}
    <p><b>78 of 84</b> fell in dose 2 weeks. That dose also accounted for 583 of 686 missing weeks. Compare people and denominators before interpreting the difference.</p></div>
    <div data-unit="people"><div class="ev-key"><strong>People with events / people with negative weeks</strong></div>{persons}
    <p>Each person counts once per row. A person with two missing weeks contributes to both dose denominators.</p></div></article></div>
    <div class="dz-callout"><b>Selected group.</b> Only people whose diaries were missing and whose weekly summaries said “no” are shown. These percentages cannot estimate risk across the randomized trial or establish what caused an event.</div></section>"""


def symptoms(b):
    major = [r for r in b["terms"] if "events" in r]
    minor = [r for r in b["terms"] if "events" not in r]
    term_list = "".join(
        f'<li data-term="{h(r["label"])}"><span>{h(r["label"])}</span><b>{r["count"]}</b></li>'
        for r in minor
    )
    rows = [[r["label"], pair(r["events"]), pair(r["highest"])] for r in b["grade"]]
    return f"""
    <section id="symptoms" class="ma-page">
    {heading("03 · Clinical detail", "What did staff record?", "There were 26 coded terms. Of the 84 events, 64 matched a symptom on the diary checklist in 29 people. A matching term cannot reconstruct a missing diary entry.")}
    <div class="dz-columns">
    <article class="dz-panel"><h3>Seven most frequent terms</h3>
    {switch("symptoms", "Compare common symptoms", [("arms", "By arm"), ("grades", "By severity")])}
    <div data-symptoms="arms">{chart(major, "events", ARM, "Events")}</div>
    <div data-symptoms="grades">{chart(major, "grades", ["Mild", "Moderate", "Severe"], "Events")}</div>
    <p>Bars show all occurrences, including repeats. Fever is coded as pyrexia and muscle pain as myalgia.</p></article>
    <article class="dz-panel"><h3>How severe were they?</h3>
    <p>Pairs show <b>vaccine vs placebo</b>. The last column assigns each person their highest grade among the 84 records.</p>
    {grid(["Severity", "Events", "People"], rows)}
    <p><b>Five severe events in five people.</b> One also met the regulatory definition of serious. Severity measures intensity. Seriousness includes outcomes such as hospitalization.</p>
    <p>The records show 82 resolved, one resolving and one still unresolved at the cutoff. No death was recorded among these events.</p></article></div>
    <article class="dz-panel ev-spaced"><h3>Other reported events</h3>
    <p>These 19 terms account for 23 events. Counts below three are pooled across arms to limit disclosure.</p>
    <div class="ev-search"><label>Find a less frequent term<input id="ev-filter" type="search" placeholder="Search the 19 terms" maxlength="60" autocomplete="off"></label><output id="ev-found" aria-live="polite"></output></div>
    <ul class="ev-terms">{term_list}</ul></article>
    <div class="dz-columns"><article class="dz-panel"><h3>Two serious events</h3>
    <p><b>The heart attack followed Pfizer dose 2. The fall followed placebo dose 2.</b> Both involved hospitalization. Investigators judged both unrelated to study product. <a href="../heart-attacks/#cases">Check the timing, reasons and full trials ↗</a></p></article>
    <article class="dz-panel"><h3>How investigators judged relatedness</h3>
    <p>Staff marked 62 of 65 vaccine events and 11 of 19 placebo events as related to study product. These are investigator assessments made in a blinded trial. They cannot establish causation.</p></article></div></section>"""


def checks(d):
    source = [s["url"] for s in d["sources"]]
    reports = d["reports"]

    def table(win, name):
        rows = []
        for k, r in reports["groups"].items():
            f = r[win]
            assert f["observed"] == f["reported"]
            rows.append(
                [
                    f"{GROUP[k]}<small>{r['events']} events · {r['people']} people</small>",
                    pair(f["reported"]),
                    pair(f["without"]),
                    pair(f["change"]),
                ]
            )
        n = sum(sum(z[win]["change"]) for z in reports["groups"].values())
        return f'<div data-period="{win}"><div class="ev-key"><strong>{name}</strong></div>{grid(["Group", "Published", "Without 84", "Fewer"], rows)}<p><b>{n} fewer participants</b> across the three groups. Each pair shows vaccine vs placebo.</p></div>'

    serious = reports["serious"]
    sr = [
        [label, pair(serious[key]["reported"]), pair(serious[key]["without"])]
        for label, key in [("Month 1", "month1"), ("Blinded", "blind")]
    ]
    return f"""
    <section id="reports">
    {heading("01 · Official safety reports", "Can we reproduce the published counts?", "Yes for the overall counts. We matched each event by participant and sequence number, checked eight fields, and applied the reporting rules to the complete analysis file. The tables count each participant only once per category.")}
    <div class="dz-columns">
    <article class="dz-panel"><h3>People with any adverse event</h3>
    {switch("period", "Safety window", [("month1", "Through month 1"), ("blind", "Full blinded period")])}
    {table("month1", "Dose 1 to one month after dose 2")}
    {table("blind", "Dose 1 through blinded follow-up")}
    <p>“Published” matches our recalculation. “Without 84” repeats it after removing just these events and retaining all participants.</p>
    <p>{link(source[0], "FDA Table 25")} · {link(source[5], "EMA Tables 24–25")} · {link(source[3], "Pfizer subgroup")} · {link(source[2], "FDA Table 41")}</p></article>
    <article class="dz-panel"><h3>People with serious events</h3>
    <p>Both serious records contribute to the main 16+ count. Removing them lowers each arm by one in both windows.</p>
    {grid(["Follow-up", "Published", "Without 84"], sr)}
    <p>Pfizer lists 3 vs 1 participants with acute myocardial infarction through month 1 and 6 vs 3 through blinded follow-up. For serious falls the totals are 0 vs 1 in both periods. These are full-group counts for those specific terms.</p>
    <p>{link(source[7], "Pfizer Table 39")} · {link(source[8], "Table 14.166")}</p>
    <div class="ev-proof"><b>84 of 84 in case listings.</b> Pfizer’s S1 appendix 16.2.7.4.1 lists all 64 events at ages 16+. The later S211 appendix 16.2.7.2.1 lists all 20 at ages 12–15. These listings document each event. Published totals alone cannot identify individual records.</div></article></div></section>"""


def detail(d, y):
    source = [s["url"] for s in d["sources"]]
    reports = d["reports"]
    rate_rows = []
    for k, row in reports["groups"].items():
        cells = []
        for i, n in enumerate(row["n"]):
            before = row["month1"]["observed"][i]
            after = row["month1"]["without"][i]
            cells.append(
                f"<b>{100 * before / n:.2f}% → {100 * after / n:.2f}%</b><small>{before:,} → {after:,} of {n:,}</small>"
            )
        rate_rows.append([GROUP[k], *cells])
    frequent = [
        [
            h(term),
            pair(r["any"]["reported"]),
            pair(r["severe"]["reported"]),
            r["target"],
        ]
        for term, r in reports["common"].items()
    ]
    return f"""
    <section id="details" class="ma-page">{heading("04 · Cross-checks", "Which numbers deserve a closer look?", "The FDA’s common-event table covers only the main group aged 16 and up. Two other tables raise separate questions about denominators and classification.")}
    <div class="dz-columns">
    <article class="dz-panel"><h3>Which terms appear in FDA Table 30?</h3>
    <p>All 40 published counts match. The table covers terms reaching 1% in either main 16+ arm. Pairs give people on vaccine vs placebo. The last column counts events among the 60 in this audit’s main group.</p>
    {grid(["Term", "Any", "Severe", "Of 60"], frequent)}
    <p>45 of 60 events have terms shown here. The other 15 still qualify for the overall count. {link(source[1], "FDA Table 30")}</p></article>
    <article class="dz-panel"><h3>Two reporting questions</h3>
    <p><b>Immediate events.</b> {link(source[0], "FDA Table 24")} prints 81 / 2,191 (0.4%) for placebo dose 1. That division gives 3.7%. We find 81 / 21,921 (0.37%), consistent with a dropped digit. All four arm-by-dose numerators match.</p>
    <p><b>Adolescent nonserious events.</b> {h(y["findings"][0])} {link(source[4], "FDA Table 15")}</p>
    <p>None of the five adolescents in this audit had a serious event during that window. Neither discrepancy changes the matched overall counts. These checks cover records available at the March 13, 2021 cutoff. The later adolescent listing adds a separate documentation check.</p>
    <h3>Why the diary rates differ</h3>
    <p>These were separate adverse-event reports. Entirely missed weeks did not enter the main 16+ solicited reaction tables. A negative weekly code does not establish that a participant was symptom-free.</p>
    <p><a href="../diary-audit/">Review the 686 weeks and reaction rates ↗</a></p></article>
    </div>
    <div class="dz-columns">
    <article class="dz-panel"><h3>How much did the 84 records change the rates?</h3>
    <p>Each cell shows the proportion with any event through one month after dose 2, first with these records and then without. Denominators stay fixed.</p>
    {grid(["Group", *ARM], rate_rows)}
    <p>The main vaccine rate changes by 0.08 percentage points. The separate HIV subgroup has only 100 people per arm, so each person changes the rate by one point.</p></article>
    <article class="dz-panel"><h3>Counting a repeated symptom</h3>
    <p>In the main group, nine headache records come from these weeks. Removing them lowers the number of people with headache by eight. One person had another qualifying headache.</p>
    <p>The same happens with injection site pain. Seven records change the participant count by six. Adding all symptom counts would also count people more than once.</p>
    <p>Each printed listing match required the same participant, onset date, coded and reported terms, and seriousness. A match verifies documentation. It cannot verify the diagnosis or identify symptoms that went unrecorded.</p>
    </article></div></section>"""


def page():
    d = read("pfizer_events")
    b = d["breakdowns"]
    listing = read("pfizer_serious_narratives")
    tabs = "".join(
        f'<a href="#{key}">{label}</a>'
        for key, label in [
            ("reports", "Official counts"),
            ("patterns", "Timing & groups"),
            ("symptoms", "Symptoms & severity"),
            ("details", "Cross-checks"),
            ("downloads", "Data & methods"),
        ]
    )
    data = "".join(
        f'<a href="{name}.json" download>{label} ↓</a>' for name, label in FILES.items()
    )
    assert listing["listing"]["matched"] == 84 and not listing["listing"]["ambiguous"]
    assert d["reports"]["youth_with_any_serious"] == 0
    assert (
        d["linked"] == sum(b["total"]["events"]) == 84
        and listing["unique_support_matches"] == 2
    )
    return f"""<div class="wrap dz ma ev">
    <div class="dz-head"><div><span>Pfizer C4591001 · Safety audit</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../diary-audit/">Diary audit</a><a href="../heart-attacks/">Heart attacks ↗</a><a href="events.csv" download>Export CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="ev-print">Print / PDF</button></div></div>
    <p class="dz-lead"><b>Were they included? Yes.</b> All 84 appear in Pfizer’s safety analysis file and case listings. They came from a separate log during weeks when daily diaries were missing but weekly summaries said “no” to every symptom.</p>
    <div role="navigation" aria-label="Event audit" class="ma-nav">{tabs}</div>
    {overview()}{checks(d)}{patterns(b)}{symptoms(b)}{detail(d, read("pfizer_youth_safety"))}
    <article id="downloads" class="dz-panel ev-spaced"><h3>Reproduce the audit</h3>
    <p>Only grouped counts are shared. The CSV covers all 26 terms, timing, dose, age, sex, severity and the recount. The JSON files include additional checks and sources.</p>
    <div class="dz-links">{link(GIT + "docs/PFIZER_EVENTS.md", "Methods & code")}<a href="events.csv" download>CSV ↓</a>{data}</div></article></div>"""


def export(dest):
    for name in FILES:
        file = name + ".json"
        (dest / file).write_bytes((ROOT / file).read_bytes())
    d = read("pfizer_events")
    b = d["breakdowns"]
    with (dest / "events.csv").open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(["breakdown", "group", "measure", "vaccine", "placebo", "total"])

        def row(group, label, metric, counts):
            w.writerow([group, label, metric, *counts, sum(counts)])

        for k, r in b.items():
            if isinstance(r, dict) and "events" in r:
                r = [r]
            if not isinstance(r, list):
                continue
            for z in r:
                if "events" not in z:
                    w.writerow([k, z["label"], "events", "", "", z["count"]])
                for metric in ("events", "people", "weeks", "eligible", "highest"):
                    if metric in z:
                        row(k, z["label"], metric, z[metric])
                for label, n in zip(
                    ("mild", "moderate", "severe"), z.get("grades", []), strict=False
                ):
                    w.writerow([k, z["label"], label, "", "", n])
        for name, r in d["reports"]["groups"].items():
            row("population", GROUP[name], "participants", r["n"])
            for win in ["month1", "blind"]:
                for metric, counts in r[win].items():
                    row(win, GROUP[name], metric, counts)
