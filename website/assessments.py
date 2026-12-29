"""Static report. Only approved cohort totals reach the public build."""

from html import escape as h

from lens.trial_comparison import rate_ratio
from synthetic import GIT, link
from trial_day_zero import ROOT, grid, pair, read

TITLE = "Missed assessments and deaths"
FILES = [
    "moderna_assessments",
    "assessment_reasons",
    "pfizer_assessments",
    "az_assessments",
]
ARM = ["Vaccine", "Placebo"]
COLORS = ["#007566", "#495ba4"]
TIMES = {
    "since_first": ("From dose 1", "All nine died at least 56 days after dose one."),
    "since_latest": (
        "From last dose",
        "None died in days 0–27 after their last dose. Among all dosed participants, four died in that interval, two in each arm.",
    ),
    "since_second": (
        "From dose 2",
        "Eight received a second injection. One had only the first dose.",
    ),
    "since_flag": (
        "From first gap to death",
        "All nine first gaps predated death. Eight preceded it by at least 28 days.",
    ),
    "to_fatal_onset": (
        "From gap to fatal event",
        "The first recorded gap preceded onset of the earliest event coded fatal by at least a week in all nine.",
    ),
    "first_flag": (
        "From dose 1 to first gap",
        "Three first gaps were dated on injection day. The date can refer to the start of a diary period.",
    ),
}


def heading(label, title, body):
    return f'<div class="dz-section"><span>{label}</span><h2>{title}</h2><p>{body}</p></div>'


def interval(row):
    if min(row["deaths"]) == 0:
        return "Too few deaths for a two-sided estimate here"
    ratio, lo, hi = rate_ratio(row["deaths"], row["days"])
    return f"{ratio:.2f}× <small>95% CI {lo:.2f}–{hi:.2f}</small>"


def bar(value, scale, color):
    return f'<svg aria-hidden="true" width="100%" height="8"><rect width="100%" height="100%" rx="4" fill="#eaf0f3"/><rect width="{100 * value / scale:.3f}%" height="100%" rx="4" fill="{color}"/></svg>'


def headline(data):
    cards = ""
    for key, label in [
        ("ever", "Missed assessment"),
        ("never", "No matching flag"),
        ("all", "All dosed participants"),
    ]:
        d = data[key]
        body = ""
        for i, name in enumerate(ARM):
            n, e = d["n"][i], d["deaths"][i]
            body += f'<div class="dz-arm"><span>{name}</span><b>{e} / {n:,}</b><strong>{e / n * 100000:.1f}</strong>{bar(e / n * 100000, 450, COLORS[i])}</div>'
        cards += f'<article class="dz-panel"><h3>{label}</h3><div class="ma-big">{d["deaths"][0]} <small>vs</small> <em>{d["deaths"][1]}</em></div>{body}<div class="ma-ratio">Rate ratio · {interval(d)}</div></article>'
    return f"""<div class="ma-cards">{cards}</div>
    <p class="dz-fine">Bars show observed deaths per 100,000 people on the same scale. Ratios compare deaths per day of observation, vaccine divided by placebo. Intervals describe counting uncertainty only.</p>
    <div class="dz-selected"><p><strong>All nine deaths are in the trial records.</strong> The gaps concern diary entries or samples. The two subgroups formed after assignment and differ in opportunities to miss an assessment. Their mortality differences cannot establish what caused the deaths.</p></div>"""


def missed(r):
    rows = [
        [f"<small>{code}</small> {h(d['label'])}", d["flags_in_deaths"], d["deaths"]]
        for code, d in r["codes"].items()
        if d["deaths"]
    ]
    return f"""<div id="gaps">{heading("01 · Moderna P301", "What was missing?", "Twelve deviations involved nine people at eight sites. One person had both diary and sample issues. A person can appear on several rows.")}
    <div class="dz-columns"><article class="dz-panel">
    <h3>Seven people had diary gaps</h3>
    {grid(["Missed item", "Flags", "People"], rows)}
    <p>Seven people had one flag, one had two and one had three. No one in these nine had an entire diary flagged as missing.</p>
    </article><article class="dz-panel">
    <h3>What the underlying records show</h3>
    <p><b>Home diaries.</b> Six gaps in five people, three after each dose. On 18 of 42 expected days, all ten symptom checks and temperature were marked incomplete.</p>
    <p><b>30-minute check.</b> Seventeen of 22 items were marked incomplete. Both people had post-dose vital signs. The records cannot establish how long staff observed them.</p>
    <p><b>Samples.</b> Three people had four collection flags. Each date also had a lab result for the relevant material. One swab date had a separate missed test. The tests may involve different specimens or visits. Eight undated saliva omissions cite negative COVID-19 status. None can be tied to the flagged date.</p>
    <p><b>Why?</b> The 12 review notes document agreement on classification. None gives a reason for the gap. No gap date overlapped a recorded hospital stay or serious event interval. Eight of nine first gaps came before the first recorded serious event. Undocumented illness remains possible.</p>
    </article></div>
    <p class="dz-callout"><b>Did staff exclude these participants?</b> All 12 entries carry a “significant” flag and a separate “minor, include” instruction. Eight people remained in the per-protocol set. One missed dose two. The day-zero analysis keeps all nine.</p></div>"""


def plot(rows, limit=9):
    return "".join(
        f'<div class="ma-bar"><span>{h(name)}</span>{bar(n, limit, "#007566")}<b>{n}</b></div>'
        for name, n in rows
    )


def chooser(key, title, options, body):
    opts = "".join(
        f'<option value="{h(k)}">{h(v)}</option>' for k, v in options.items()
    )
    items = "".join(f'<div data-choice="{h(k)}">{body(k)}</div>' for k in options)
    return f'<div data-picker="{key}"><label>{title}<select name="{key}">{opts}</select></label><div aria-live="polite">{items}</div></div>'


def clinical(d):
    stats = d["profiles"]
    names = {
        "Death": "Cause unspecified",
        "Cardiac failure congestive": "Congestive heart failure",
        "Coronary artery disease + Diabetic complication": "Suspected coronary disease + probable diabetes complication",
        "Acute respiratory failure + Gastrointestinal haemorrhage + Multiple organ dysfunction syndrome": "GI bleeding + organ dysfunction + acute respiratory failure",
    }
    causes = sorted(
        [(names.get(key, key), n) for key, n in stats["review_causes"].items()],
        key=lambda row: -row[1],
    )

    def timing(key):
        return (
            f"<h4>{TIMES[key][0]}</h4>{plot(stats[key].items())}<p>{TIMES[key][1]}</p>"
        )

    times = chooser("clock", "Count days", {k: v[0] for k, v in TIMES.items()}, timing)
    return f"""<div class="ma-page" id="clinical">{heading("02 · Clinical records", "Who died, and when?", "Both arms are pooled for these breakdowns. Pooling reduces the risk of identifying the one placebo recipient. Each bar counts people, with a maximum of nine.")}
    <div class="dz-columns"><article class="dz-panel"><h3>Events recorded as fatal</h3>
    <p>Twelve fatal-event entries describe nine people. Each appears once below, with the FDA’s later update.</p>
    {plot(causes)}
    <p><b>One cause changed.</b> Two records said pending autopsy. FDA Table 37 updates one from head injury to toxicity to various agents after database lock. The table does not name the agents. One cause remains unknown.</p>
    <p>Five had a cardiac term. Cardiac arrest alone cannot identify the cause. Autopsy status was yes for two, no for three and unknown for four.</p>
    <p>Trial investigators assessed the events as unrelated. FDA reviewers reached the same conclusion. We lack independent death certificates. {link(d["sources"][0]["url"], "FDA Table 37")}</p></article>
    <article class="dz-panel"><h3>Timing of the nine deaths</h3><p>Day 0 is the reference date. Each row covers the elapsed days shown. Switch clocks to compare doses and missed assessments.</p>{times}
    <div class="ma-print">{grid(["Elapsed days", "Dose 1", "Latest", "Dose 2", "First gap"], [[k, *[stats[key][k] for key in ["since_first", "since_latest", "since_second", "since_flag"]]] for k in stats["since_first"]])}
    <p>One person received only dose one. No death in this subgroup fell within days 0–27 after the last injection. Two in each arm did in the complete cohort. All first gaps preceded fatal event onset by at least seven days.</p></div>
    </article></div>{demographics(stats)}</div>"""


def demographics(stats):
    def group(names):
        rows = []
        for key in names:
            for label, row in stats[key].items():
                rows.append(
                    [
                        h(label),
                        f"{row['deaths']} / {row['people']:,}",
                        f"{row['other_deaths']} / {row['other_people']:,}",
                    ]
                )
        return grid(["Group", "Flagged", "Others"], rows)

    return f"""<div class="dz-columns">
    <article class="dz-panel"><h3>Age, sex and trial risk factors</h3>
    <p>Deaths / people in each group. Each section counts the same cohort again. Conditions can overlap.</p>
    {group(["age", "sex", "screen", "risk"])}
    <p>Six had reached age 65. Eight were men. Five had at least one of the six conditions the trial used to flag risk.</p></article>
    <article class="dz-panel"><h3>Ongoing medical history</h3>
    <p>Recorded at or before dose one. These selected diagnoses come from a broader history than the trial’s six risk flags.</p>
    {group(["history"])}
    <p><strong>Three of four</strong> without a trial risk flag had an ongoing history entry. An empty record leaves health status uncertain.</p>
    </article></div>"""


def fractions(row):
    return [
        f"{d} / {n:,}"
        for d, n in zip(row["deaths"], row.get("n", row.get("people")), strict=True)
    ]


def timing_tests(d, r):
    t = d["follow_up"]

    def rate_table(gap):
        rows = t["time"][gap]

        def cell(record, i):
            return f"{record['deaths'][i]} / {record['days'][i]:,}"

        return (
            grid(
                ["Days at risk", *ARM],
                [
                    [label, cell(rows[k], 0), cell(rows[k], 1)]
                    for k, label in [
                        ("after", f"Gap + {gap}d onward"),
                        ("other", "All other time"),
                    ]
                ],
            )
            + f"<p><b>After gap · </b>{interval(rows['after'])}</p>"
        )

    split = chooser(
        "delay",
        "Start counting after the first missed assessment",
        {k: (k + " day" if k == "1" else k + " days") for k in t["time"]},
        rate_table,
    )
    review = r["review"]["timing"]
    land = grid(
        ["Start day", *ARM],
        [[k, *fractions(row["prior"])] for k, row in t["landmarks"].items()],
    )
    use = grid(
        ["Rule", *ARM],
        [
            [label, *fractions(row)]
            for label, row in [
                ("Any qualifying flag", t["ever"]),
                ("Gap within follow-up", t["in_window"]),
                (
                    "Reviewed by end of follow-up and before death",
                    review["also_before_death"],
                ),
                ("In efficacy set", t["per_protocol"]),
            ]
        ],
    )
    extension = grid(
        ["Deaths counted", "Flagged", "All"],
        [
            [label, pair(row["ever"]), pair(row["all"])]
            for label, row in [
                (
                    "Blinded until exit",
                    {"ever": t["ever"]["deaths"], "all": t["all"]["deaths"]},
                ),
                ("Include death after exit", t["known_deaths"]["before_disclosure"]),
                ("Through 26 March 2021", t["known_deaths"]["through_cutoff"]),
                ("All available dates", t["known_deaths"]["all_dates"]),
            ]
        ],
    )
    return f"""<div class="ma-page" id="timing">{heading("03 · Sensitivity checks", "Does the timing rule change the result?", "A person has to remain under observation long enough to miss an assessment. Grouping by any future flag can distort the comparison. These checks change one rule at a time.")}
    <div class="dz-columns"><article class="dz-panel"><h3>Move people only after a gap</h3>
    <p>Each cell shows deaths / person-days. Earlier days stay with all other time. Every observed day and every death counts once.</p>
    {split}<div class="ma-print">{rate_table("1")}{rate_table("28")}</div>
    <p>These are exact conditional 95% intervals under a Poisson model. They do not account for searching many subgroups or for differences in illness, follow-up and testing.</p></article>
    <article class="dz-panel"><h3>Freeze membership on a fixed day</h3>
    <p>Among those still observed that morning who already had a gap, each row shows later deaths / people including that day. Rows overlap.</p>
    {land}
    <p>Day 0 includes only pre-dose flags. The start day changes who qualifies and how much time remains.</p></article>
    <article class="dz-panel"><h3>Deviation date or review date?</h3>
    <p>Each row shows deaths / participants under a different definition. The 12 gap dates preceded death, but five review decisions came afterward.</p>{use}
    <p>All {review["dated_flags"]:,} flags had review dates. Five dates preceded the corresponding gap. Requiring review on or after the gap and dose one gives 6 / 1,389 vs 0 / 1,420. Review dates cannot tell us when staff first knew.</p>
    </article>
    <article class="dz-panel"><h3>Extend the death search</h3>
    <p>Deaths by original assignment, vaccine vs placebo. Keep the same Part A flags throughout.</p>
    {extension}
    <p>One additional placebo death after study exit accounts for the difference from the reported 16 vs 16. The last two rows include unblinded follow-up, crossover and unequal observation. The last also includes dates after the common cutoff.</p>
    </article></div>
    <p class="dz-callout"><b>Reading the comparison.</b> Only one placebo death sets the reference rate in the flagged group. Which people missed a test could reflect illness, what testing was required, or contact with the study. These exploratory checks cannot restore randomization within the subgroup.</p></div>"""


def compare(t, p, a):
    q = p["diary"]
    summary = grid(
        ["Which records count?", *ARM],
        [
            [label, *fractions(row)]
            for label, row in [
                ("Moderna · trial flags", t["ever"]),
                ("Moderna · ≥2 consecutive diary days", t["consecutive"]),
                ("Pfizer · six deviations", p["direct"]),
                ("Pfizer · add missed illness visit", p["including_illness_visit"]),
                ("Pfizer · all dosed", p),
                ("Pfizer · monitored subset", q),
                (
                    "Pfizer · ≥2 consecutive diary days",
                    q["thresholds"]["consecutive_2"],
                ),
                ("Pfizer · seven missed days", q["thresholds"]["7"]),
            ]
        ],
    )
    az = grid(
        ["Diary analysis", *ARM],
        [
            [
                h(f"{r['domain'].capitalize()} · {r['dose']}"),
                *[
                    f"{n} ({pct:.1f}%)"
                    for n, pct in zip(r["gap"], r["gap_pct"], strict=True)
                ],
            ]
            for r in a["diary"]["rows"]
            if r["dose"] != "any"
        ],
    )
    return f"""<div class="ma-page" id="trials">{heading("04 · Cross-trial check", "Does it recur in other trials?", "The definitions differ. Pfizer collected daily entries from a subset. AstraZeneca released counts that cannot link a missing entry to a death. Compare within each trial.")}
    <div class="dz-columns"><article class="dz-panel"><h3>Pfizer · a smaller imbalance</h3>
    <p>Blinded deaths / participants. The rows overlap. The diary rule requires missing days within one dose.</p>{summary}
    <p>Pfizer labelled the six terms non-important. Three vaccine recipients missed diaries at least 28 days before death. One placebo recipient had a missing swab on the date of death. Requiring an earlier gap gives <b>3 vs 0</b>. Everyone outside the six-term group had <b>13 vs 14</b> deaths.</p>
    <p>The four deaths after consecutive diary gaps occurred at least 28 days later. The remainder of the monitored subset had 4 vs 3 deaths.</p>
    </article><article class="dz-panel"><h3>AstraZeneca · linkage unavailable</h3>
    <p>Of {pair(a["diary"]["people"])} people in the diary substudy, these counts were absent from each reaction analysis denominator. Reasons are unavailable.</p>{az}
    <p>Partial diaries can still qualify. Dose two gaps can include people who never received dose two. The safety population had {pair(a["safety"]["deaths"])} deaths in {pair(a["safety"]["people"])} people across follow-up including unblinding.</p>
    <h3>One incomplete death date</h3>
    <p>{h(a["mortality_figure"]["note"])} {link("https://www.mdpi.com/2076-393X/12/8/883", "Figure 2")}</p></article></div>
    <div class="dz-callout"><strong>Pfizer diary cross-check.</strong> Of 935 doses missing all ten daily symptom entries for seven days, 686 had all-negative summary entries and 249 were marked incomplete. The temperature entries were also missing. No dated unscheduled symptom or temperature assessment was found that week. In 685 of the 686 negative summaries, investigators later recorded no medication for fever or pain, compared with 3 of 249 incomplete summaries. That answer cannot establish absence of symptoms. The original coding rule remains unresolved. None of the 686 weeks entered FDA Tables 26–29. <a href="../diary-audit/">Check Pfizer’s 686 weeks and recalculate rates ↗</a> · <a href="../pfizer-events/">Trace the 84 adverse events ↗</a></div></div>"""


def page():
    d, r, p, a = [read(key) for key in FILES]
    tabs = "".join(
        f'<a href="#{key}">{label}</a>'
        for key, label in [
            ("gaps", "Missing items"),
            ("clinical", "Causes & timing"),
            ("timing", "Sensitivity checks"),
            ("trials", "Other trials"),
        ]
    )
    data = "".join(
        f'<a href="{name}.json" download>{label} ↓</a>'
        for name, label in zip(
            FILES, ["Moderna", "Gap checks", "Pfizer", "AstraZeneca"], strict=True
        )
    )
    return f"""<div class="wrap dz ma">
    <div class="dz-head"><div><span>Trial audit · 29 Dec 2026</span><h1>{TITLE}</h1></div>
    <div class="dz-links"><a href="../diary-audit/">Pfizer diary audit ↗</a><a href="../trial-day-zero/?product=Moderna">Day 0 dashboard</a><button type="button" data-copy>Copy link</button><button type="button" id="ma-print">Print / PDF</button></div></div>
    <p class="dz-lead">Moderna’s blinded trial recorded 31 deaths from dose one through each participant’s last blinded day, up to 26 March 2021. Nine people who died had a significant missing assessment flag.</p>
    <div role="navigation" aria-label="Assessment analysis" class="ma-nav">{tabs}</div>
    {headline(d["follow_up"])}{missed(r)}{clinical(d)}{timing_tests(d, r)}{compare(d["follow_up"], p, a)}
    <div class="dz-panel ma-method"><h3>Reproduce the counts</h3>
    <p>We matched all 31 death dates to fatal records and cross-checked age, sex, arm, dose count and relative day against FDA Table 37. The FDA counts injection day as day one. We use day zero. We reconciled 176,395 general history entries across the source and analysis files.</p>
    <div class="dz-links">{link(GIT + "docs/MISSING_ASSESSMENTS.md", "Methods & code")}{data}</div>
    </div></div>"""


def export(dest):
    for name in FILES:
        file = name + ".json"
        (dest / file).write_bytes((ROOT / file).read_bytes())
