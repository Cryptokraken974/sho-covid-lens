"""Static safety audit. All inputs are aggregate, disclosure-reviewed tables."""

import csv
from html import escape as h

from assessments import heading
from events import switch
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, read

TITLE = "13 heart attacks in detail"
FILES = {
    "mi_followup": "Follow-up",
    "moderna_mi_followup": "Moderna",
    "pfizer_mi_followup": "Pfizer",
}
BANDS = ["0", "1-6", "7-13", "14-20", "21-27", "28-55", "56+"]
REQUEST = "https://phmpt.org/wp-content/uploads/2025/05/84_BLA-125752-0_01-13-2022_Telecon_Information-Reques.pdf"
REPLY = "https://drive.google.com/file/d/1reEXkp1EocY1Wmcm6a-HtOqL4Wtcznua/view"
P301 = "https://drive.google.com/file/d/1HxYlwRHJ784CvvV-gYjHfkoYaW9LE1Th/view"
FDA = "https://www.fda.gov/media/156342/download#page=76"
PF = "https://www.fda.gov/media/152256/download#page=76"


def marks(n):
    if n == 0:
        return '<span class="fu-none">0</span>'
    return (
        '<span class="fu-dot" aria-hidden="true">'
        + "<i></i>" * n
        + f'</span><span class="fu-value">{n}</span>'
    )


def matrix(title, rows, *, early=False):
    cells = []
    for label, record in rows:
        counts = [record[k]["people"] for k in (BANDS[:5] if early else BANDS)]
        cells.append(
            [
                label,
                *[marks(n) for n in counts],
                *(["—", "—"] if early else []),
                sum(counts),
            ]
        )
    table = grid(["Days", *[s.replace("-", "–") for s in BANDS], "All"], cells, title)
    return f'<div class="fu-matrix">{table}</div>'


def timeline(a):
    d = a["dose2"]["assigned"]
    m, p = a["moderna"], a["pfizer"]

    def days(z, k):
        return ", ".join(str(day) for day in z["elapsed_days"][k])

    controls = switch(
        "origin",
        "Elapsed days since",
        [("recent", "Most recent dose"), ("first", "First active dose")],
    )
    return f"""<section id="timing">
    {heading("01 · Onset", "When did each heart attack start?", "Each dot represents one person. Day 0 includes the entire injection date. The columns cover different numbers of days. More dots in a longer window can simply reflect more time.")}
    <article class="dz-panel">
    {matrix("Moderna · Blinded dose 2 · Selected days 0–27", [("Vaccine", d["vaccine"]), ("Placebo", d["placebo"])], early=True)}
    <p>All four began on days <b>{", ".join(map(str, a["dose2"]["selected_days"]))}</b> after the second dose. No cases occurred in days 0–6 in either arm. Dashes mark later days outside this comparison. {link(FDA, "FDA review, p. 76")} covers both doses together.</p>
    {controls}
    <div data-origin="recent">
    {matrix("After crossover · Days from the latest active dose", [("Moderna · 1", m["dose1"]), ("Moderna · 2", m["dose2"]), ("Pfizer · 1", p["dose1"]), ("Pfizer · 2", p["dose2"])])}
    <p><b>5 of 9 within 28 days.</b> Restarting at the second active dose counts three Moderna and two Pfizer cases in days 0–27. Active doses 1 and 2 correspond to trial injections 3 and 4 in these cases.</p>
    <p><b>Moderna</b> · Day {days(m, "dose1")} after active dose 1 and days {days(m, "dose2")} after active dose 2.<br><b>Pfizer</b> · Day {days(p, "dose1")} after active dose 1 and day {days(p, "dose2")} after active dose 2.</p></div>
    <div data-origin="first">
    {matrix("After crossover · Days from the first active dose", [("Moderna", m["since_first"]), ("Pfizer", p["since_first"])])}
    <p><b>2 of 9 within 28 days.</b> Counting continuously from the first active injection puts one case per trial in days 0–27. The other seven started on day 28 or later.</p><p><b>Moderna</b> · Days {days(m, "since_first")}.<br><b>Pfizer</b> · Days {days(p, "since_first")}.</p></div>
    </article></section>"""


def measure(label, n, total):
    return f'<div class="fu-measure"><span>{h(label)}</span><svg viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true"><rect width="{n / total * 100:.3f}" height="8" /></svg><b>{n}</b></div>'


def card(title, z):
    pf = "risks" in z
    age = z["age" if pf else "age_band"]
    risks = z["risks" if pf else "conditions"]
    names = {
        "dyslipidaemia": "High blood lipids",
        "coronary_history": "Coronary history",
        "hypertension": "Hypertension",
        "diabetes": "Diabetes",
        "obesity": "Obesity",
    }

    def bars(items):
        return "".join(measure(names.get(k, k), v, z["n"]) for k, v in items)

    history = bars(
        sorted([(k, v) for k, v in risks.items() if v], key=lambda item: -item[1])
    )
    note = (
        "One resolved with lasting effects. The other was recorded as resolved."
        if pf
        else f"{z['icu']} in intensive care · {z['life_threatening']} flagged life-threatening. All recorded as resolved."
    )
    return f"""<article class="dz-panel fu-card"><span class="dz-kicker">{title}</span>
    <h3>{z["n"]} hospitalized</h3><p>{z["sex"]["M"]} male · {z["sex"]["F"]} female · {z["fatal"]} fatal</p>
    <h4>Age at entry</h4>{bars(age.items())}
    <h4>Recorded history</h4>{history}
    <p>{note}</p></article>"""


def profiles(m, p):
    return f"""<section class="ma-page" id="profiles">
    {heading("02 · Clinical history", "Who was hospitalized?", "Each bar counts people within one group. Age bands follow the analysis for each trial. A person can have several conditions. The charts keep individual medical profiles private.")}
    <div class="fu-cards">{card("Moderna · Blinded dose 2", m["dose2"])}{card("Moderna · Crossover", m["crossover"])}{card("Pfizer · Crossover", p)}</div>
    <p class="dz-fine">Selected history codes and baseline measurements. A missing entry cannot rule out a condition. MI means myocardial infarction. Severity grade and the life-threatening flag are separate fields.</p>
    <div class="dz-section"><h2>Why did investigators say “unrelated”?</h2></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Moderna · 11 assessments</h3>
    <p>All 11 narratives report the decision without an explicit investigator rationale. In the {link("https://drive.google.com/file/d/1-0yulDo0rdUupNjZ4Sz1zDmG8fk263Bs/view", "separate CIOMS safety reports")}, sender comments agreed in ten cases. Eight cited history or background risk, including <b>3 of 4</b> after blinded dose 2 and <b>5 of 7</b> after crossover.</p>
    <p>Two agreed without that explanation. One had no separate sender assessment we could verify. We found no independent MI adjudication in these sections.</p></article>
    <article class="dz-panel"><h3>Pfizer · 2 assessments</h3>
    <p>One alternate-cause entry cites hypertension, elevated cholesterol, coronary artery disease and a previous bypass. The other says <b>unknown</b>. Both were marked unrelated.</p>
    <p>The {link(PF, "FDA review, p. 76")} agrees with the assessment in the prior-COVID subgroup. Its day 16 matches 15 elapsed days if the injection counts as day 1. Neither onset has a clock time.</p></article></div>
    <div class="dz-callout"><b>Clinical context.</b> Three Moderna participants had another serious event in the previous 27 days. One was already in hospital when the MI began. Seven safety reports and four electronic case forms mention troponin, with possible overlap. A test mention alone cannot confirm a diagnosis or identify a trigger. The assessments cannot rule out a contribution from vaccination.</div></section>"""


def subgroups(data, m, p):
    def events(z):
        return {
            "n": z["n"],
            **z.get("age_band", z.get("age", {})),
            "Male": z["sex"]["M"],
            "Female": z["sex"]["F"],
            **z.get("conditions", z.get("risks", {})),
        }

    cases = {
        "vaccine": events(m["dose2"]),
        "placebo": {},
        "moderna": events(m["crossover"]),
        "pfizer": events(p),
    }
    names = {
        "n": "All",
        "hypertension": "Hypertension",
        "diabetes": "Diabetes",
        "dyslipidaemia": "High blood lipids",
        "obesity": "Obesity",
        "coronary_history": "Coronary history",
    }

    def row(arms, key):
        return [
            h(names.get(key, key)),
            *[f"<b>{cases[b].get(key, 0)}</b> / {data[b][key]:,}" for b in arms],
        ]

    mod = [row(["vaccine", "placebo", "moderna"], key) for key in data["vaccine"]]
    pf = [row(["pfizer"], key) for key in data["pfizer"]]
    return f"""<section class="ma-page" id="groups">
    {heading("03 · Group sizes", "How common was each history in the trial?", "Every cell shows people with a reported heart attack divided by everyone in that subgroup. For Moderna dose 2 we use days 0–27 by assignment. Crossover counts use the entire available period after switching, including day 0.")}
    {switch("population", "Trial subgroup denominators", [("moderna", "Moderna"), ("pfizer", "Pfizer")])}
    <div class="fu-pop">
    <article class="dz-panel" data-population="moderna">{grid(["Group", "Dose 2<br>Vaccine", "Dose 2<br>Placebo", "After<br>crossover"], mod, "Moderna · People with MI / recipients")}
    <p>For example, 178 vaccine-assigned and 169 placebo-assigned participants had a prior MI code. One of the four early vaccine cases was in that subgroup.</p></article>
    <article class="dz-panel" data-population="pfizer">{grid(["Group", "After crossover"], pf, "Pfizer · People with MI / recipients")}
    <p>The numbers include all ages in this release. Both people with a reported heart attack were over 55.</p></article></div>
    <div class="dz-callout"><b>Read one row at a time.</b> Age and sex are separate breakdowns. Conditions overlap, and history codes vary between trials. A prior MI can be counted as part of Pfizer’s coronary history. Moderna’s BMI uses a baseline measurement. Pfizer’s obesity count uses a diagnosis code.</div>
    <p class="dz-fine">These are crude counts, with very few events and variable follow-up. Some participants did not reach day 27. A blank history does not count as a diagnosis. No inference about unrecorded conditions, individual susceptibility or comparative product risk follows from these tables.</p>
    </section>"""


def response(z):
    sums = [[row["term"], *row["dose1"], *row["dose2"]] for row in z["rows"]]
    sums.append(["All rows", *z["in_reply"], *z["after_second"]])
    return f"""<section class="ma-page" id="response">
    {heading("04 · Document check", "What did Moderna send in response to FDA request 45?", "On January 13, 2022 the FDA asked for three specific event terms within 28 days of any vaccination in the blinded phase. We compared the response with the event file by arm, term, dose and onset day, retaining repeated rows.")}
    <article class="dz-panel fu-gap">
    <h3>19 of 48 qualifying event rows in the response</h3>
    <div class="fu-stack"><b>19 matched</b><b>29 additional</b></div>
    <p>Every response row matches the first 28 days after dose 1. Applying the same window after dose 2 adds 14 vaccine and 15 placebo records. These are events, and one person can have more than one.</p>
    <p>The sponsor’s own 28-day flag confirms all 48. The 29 additional rows involved 13 people in each arm. Investigators considered four of these events related, all chest pain or discomfort in vaccine recipients. Neither of the two additional MI records was marked related.</p>
    {grid(["Term", "Dose 1<br>Vaccine", "Dose 1<br>Placebo", "Dose 2<br>Vaccine", "Dose 2<br>Placebo"], sums)}
    <p><b>The two additional heart attacks</b> use the exact term “myocardial infarction.” The other two of the four have the separate code “acute myocardial infarction,” outside the three terms named in this request.</p>
    <div class="dz-links">{link(REQUEST, "Original request")}{link(REPLY, "Response, pp. 2–3")}{link(P301, "Part A study report")}</div></article>
    <div class="dz-section"><h2>How does that reconcile with the FDA review?</h2></div>
    <div class="dz-columns"><article class="dz-panel"><h3>Blinded MI reports · Days 0–27</h3>
    {grid(["Definition", "Vaccine", "Placebo"], [["Reply · one exact term", 1, 1], ["Either dose · same term", 3, 1], ["Acute MI only", 2, 1], ["Both MI terms", 5, 2]])}
    <p>Counting both codes gives five vaccine and two placebo cases within 28 days of either dose, in agreement with the {link(FDA, "final FDA review")}.</p></article>
    <article class="dz-panel"><h3>What remains open</h3>
    <p>Two selection rules exactly reproduce the response, including a cutoff at study day 28. We could not verify which query was used. The FDA discussed a dose-two chest pain case, but we found no explicit request for a correction.</p><div class="dz-links"><a href="../request-45/">Explore the 29 rows and the FDA correspondence →</a></div>
    <p>The discrepancy concerns a specific table. It cannot establish intent or show that the four cases were absent from the safety review.</p></article></div></section>"""


def blind(a, key, title):
    z = a["dose2"][key]

    def pair(k, metric):
        return [f"{z[arm][k][metric]:,}" for arm in ("vaccine", "placebo")]

    return f"""<div data-grouping="{key}">{
        grid(
            ["Dose 2", "Vaccine", "Placebo"],
            [
                ["Recipients", *pair("all", "enter")],
                ["Reached day 7", *pair("7-27", "enter")],
                ["Follow-up to day 27", *pair("7-27", "followed_through_end")],
                ["Days at risk · 7–27", *pair("7-27", "person_days")],
                ["MI · days 7–27", *pair("7-27", "people")],
                ["MI · day 0 to blinded end", *pair("all", "people")],
            ],
            title,
        )
    }</div>"""


def coverage(a):
    rows = []
    for name in ["Moderna", "Pfizer"]:
        z = a[name.lower()]
        days = z["since_first"]["all"]["person_days"]
        share = days / (days + z["before_days"])
        rows.append(f"""<article class="dz-panel"><h3>{name} · {share:.1%} of days after crossover</h3>
        <svg class="fu-share" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true"><rect width="{100 * (1 - share):.3f}" height="8" /></svg>
        {grid(["Interval", "People", "Days", "MI"], [["Before", format(z["before_people"], ","), format(z["before_days"], ","), z["before_cases"]], *[[label, format(z[k]["all"]["enter"], ","), format(z[k]["all"]["person_days"], ","), z[k]["all"]["people"]] for k, label in [("dose1", "Active 1"), ("dose2", "Active 2"), ("since_first", "After · all")]]])}</article>""")
    return f"""<section class="ma-page" id="time">
    {heading("05 · Follow-up", "How much time did the groups contribute?", "Among Moderna participants who received a second injection, group by original assignment or by the product recorded at that injection. Both show the same four cases.")}
    <div class="dz-columns">
    <article class="dz-panel">{switch("grouping", "Moderna dose 2 groups", [("assigned", "Assigned arm"), ("received", "Product given")])}
    {blind(a, "assigned", "Original assignment")}{blind(a, "received", "Product recorded at dose 2")}</article>
    <article class="dz-panel"><h3>How precise is 4 vs 0?</h3>
    <div class="fu-delta">+27.2 <small>per 100,000</small></div>
    <p>Crude difference by assignment in days 7–27. The 95% interval runs from <b>3.9 fewer to 69.8 more</b> per 100,000. It includes zero. A risk ratio with zero placebo events is undefined.</p>
    <p>Two-sided Fisher exact p = 0.125. This timing comparison was selected after exploring several windows. Four events give little precision. Follow-up differs and receiving dose 2 required remaining in the study.</p>
    <p>Six vaccine-assigned participants received placebo at dose 2. Seven placebo-assigned participants received vaccine. None of the four cases switched groups.</p>
    <p>Across the entire blinded period from dose 1, there were 11 vs 15 people with MI. <a href="../heart-attacks/#compare">Compare the full trials →</a></p></article></div>
    <div class="dz-section"><h2>Why did all nine later cases fall after crossover?</h2>
    <p>Among original placebo participants, blue shows the days from unblinding before any recorded open-label trial dose. Teal starts at the first active crossover dose. It accounts for most of the time in both trials.</p></div>
    <div class="dz-columns">{"".join(rows)}</div>
    <p class="dz-fine">People can contribute to multiple intervals. One Moderna recipient had an MI before a later second active dose. Follow-up for this analysis stops at first MI in the phase, death, exit or the data cutoff. Only recorded trial doses set this clock. Vaccination elsewhere and incomplete event reporting remain possible.</p>
    <div class="dz-callout"><b>No randomized unvaccinated control remained after crossover.</b> Timing and the decision to cross over were selective. The later counts cannot establish a change in risk or compare the brands. The data run to May 4, 2021 for Moderna and March 13, 2021 for Pfizer.</div>
    <p class="dz-fine">Pfizer’s 19,661 crossover recipients include 87 outside the safety set and 49 in its younger age band. The 19,525 safety participants aged 16+ match the FDA count and retain both MIs. In Moderna, 27 records had a dose or date issue in our checks. None was one of the seven cases. See the methods for details.</p>
    </section>"""


def page():
    a, m, p = [read(k) for k in FILES]
    tabs = "".join(
        f'<a href="#{k}">{s}</a>'
        for k, s in [
            ("timing", "Dose timing"),
            ("profiles", "Age, history & attribution"),
            ("groups", "Group sizes"),
            ("response", "FDA request 45"),
            ("time", "Follow-up"),
            ("data", "Data"),
        ]
    )
    data = "".join(f'<a href="{k}.json" download>{s} ↓</a>' for k, s in FILES.items())
    return f"""<div class="wrap dz ma ev fu">
    <div class="dz-head"><div><span>Trial safety · Moderna and Pfizer</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../request-45/">FDA request 45 →</a><a href="../heart-attacks/">All trials</a><a href="timing.csv" download>Timing CSV ↓</a><button type="button" data-copy>Copy link</button><button type="button" id="ev-print">Print / PDF</button></div></div>
    <p class="dz-lead">Four people had a heart attack within 28 days of Moderna dose 2 in the blinded trial. Nine others had one after switching from placebo to active vaccine. All 13 were hospitalized. None of these events was coded fatal.</p>
    <div role="navigation" aria-label="Case review" class="ma-nav">{tabs}</div>
    <div class="ev-flow"><article><span>Blinded · Moderna</span><strong>4 vs 0</strong><p>Days 0–27 after dose 2, vaccine vs placebo. All four started after day 7.</p></article>
    <article><span>After crossover</span><strong>7 + 2</strong><p>Seven Moderna and two Pfizer cases across all available follow-up.</p></article>
    <article><span>Investigator assessment</span><strong>13 of 13</strong><p>All marked unrelated. Separate safety comments cite background risks in eight Moderna cases.</p></article></div>
    {timeline(a)}{profiles(m["groups"], p["groups"]["crossover"])}{subgroups(a["baseline"], m["groups"], p["groups"]["crossover"])}{response(m["response45"])}{coverage(a)}
    <div class="dz-links" id="data">{link(GIT + "docs/MI_FOLLOWUP.md", "Methods & code")}<a href="timing.csv" download>Timing CSV ↓</a>{data}</div></div>"""


def export(dest):
    for k in FILES:
        name = k + ".json"
        (dest / name).write_bytes((ROOT / name).read_bytes())
    a = read("mi_followup")
    with (dest / "timing.csv").open("w", encoding="utf-8", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "trial",
                "phase",
                "group",
                "clock",
                "window_days_inclusive",
                "entering",
                "person_days",
                "mi_people",
                "observation_through_end",
            ]
        )

        def write(base, z):
            for band, r in z.items():
                w.writerow(
                    [
                        *base,
                        band,
                        r["enter"],
                        r["person_days"],
                        r["people"],
                        r.get("followed_through_end", ""),
                    ]
                )

        for kind in ("assigned", "received"):
            for arm in ("vaccine", "placebo"):
                write(
                    ["Moderna", "blinded", kind + "_" + arm, "dose2"],
                    a["dose2"][kind][arm],
                )
        for brand in ("moderna", "pfizer"):
            for phase in ("dose1", "dose2", "since_first"):
                write(
                    [brand.title(), "crossover", "original_placebo", phase],
                    a[brand][phase],
                )
