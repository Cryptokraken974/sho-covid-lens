"""Public explorer markup. Export only the reviewed aggregate columns."""

import json

from charts_flu import charts
from respiratory import modes
from visuals import chart_panel, icon

LINKS = (
    (
        "mortality",
        "All-cause mortality",
        "Vaccinated vs unvaccinated · from day 0",
        "trend",
    ),
    (
        "flu",
        "COVID-19 vs flu",
        "Hospital, ICU and death per 100,000 infections",
        "chart",
    ),
)
DATASETS = ("daily", "trials", *(f"weekly{i}" for i in range(6)))
CORE = ["product", "age", "sex", "period", "window", "dose"]
FIELDS = ["vDeaths", "vTime", "cDeaths", "cTime"]
MATCH = ["R", "S", "varianceTerm", "vExcludedTime", "vExcludedDeaths", "weight"]


def export(data, out):
    # The browser only needs grouped numbers, no source metadata or record IDs.
    dest = out / "mortality"
    dest.mkdir(exist_ok=True)
    for name in DATASETS:
        trial = name == "trials"
        dims = CORE + (
            ["health", "prior"]
            if trial
            else ["health"]
            if name.startswith("weekly")
            else []
        )
        keys = dims + FIELDS + (["vN", "cN"] if trial else MATCH)
        source = json.loads((data / "dayzero" / f"explorer_{name}.json").read_text())
        assert source["columns"] == keys
        rows = source["rows"]
        n = len(dims)
        labels = [list(dict.fromkeys(r[k] for r in rows)) for k in range(n)]
        assert all(isinstance(s, str) and len(s) < 32 for axis in labels for s in axis)
        assert len({tuple(r[:n]) for r in rows}) == len(rows)
        table = []
        for r in rows:
            assert len(r) == len(keys) and all(
                type(x) in (float, int) and x >= 0 for x in r[n:]
            )
            if trial:
                assert min(r[-2:]) >= 100
            else:
                assert r[n + 1] + r[-3] >= 100
            table.append([axis.index(x) for axis, x in zip(labels, r)] + r[n:])
        public = {"columns": keys, "labels": labels, "rows": table}
        (dest / (name + ".json")).write_text(
            json.dumps(
                public, allow_nan=False, ensure_ascii=False, separators=(",", ":")
            )
        )


def shortcuts(base):
    return (
        '<div class="explorer-links">'
        + "".join(
            f'<a href="{base}{path}/"><span>{icon(symbol)}</span><div><b>{title}</b><small>{sub}</small></div>{icon("arrow")}</a>'
            for path, title, sub, symbol in LINKS
        )
        + "</div>"
    )


def explore_header(base, flu=False):
    key, label = (
        ("mortality", "All-cause mortality") if flu else ("flu", "COVID-19 vs flu")
    )
    return f"""<div class="flex between xtrail"><a href="{base}" class="return">{icon("back")} Overview</a>
    <a href="{base}{key}/">{label} {icon("arrow")}</a></div>"""


def influenza(base, git):
    views = charts()
    return f"""<div class="wrap compare">{explore_header(base, True)}
    <div class="headrow flex between"><div><h1>COVID-19 vs seasonal flu</h1>
    <p>Emergency care · Stockholm, Sweden · 2021–22
    <a class="source-jump" href="{base}papers/?report=flu#library">{icon("Papers")} Flu sources {icon("arrow")}</a></p></div>{modes(base, True)}</div>
    <div class="pagegrid"><div>{chart_panel(views, "seasonal-flu")}
    <noscript>Enable JavaScript to see the charts or open the linked study.</noscript></div>
    <aside class="viz flu-guide"><div class="flag">Who was compared?</div>
    <div class="samples"><div><strong>4,833</strong>COVID-19</div><div><strong>1,099</strong>Seasonal flu</div></div>
    <p>All participants were adults who sought emergency care and tested positive. These percentages do not measure the risk for everyone infected.</p>
    <p>ICU admission is the measure of severe illness here. The death count includes all causes within 30 days of the emergency visit.</p>
    <p>The vaccination filters belong to a separate dataset.</p>
    <button type="button" class="btn outline" data-copy>Copy link</button><a href="{git}/blob/main/research/docs/FLU.md">Study design &amp; calculations {icon("link")}</a>
    <a href="{base}papers/?report=flu#submit" class="btn primary">Submit a paper {icon("arrow")}</a></aside></div></div>"""


def explorer(base, git, version):
    filters = [
        ("age", "Age"),
        ("sex", "Sex"),
        ("product", "Vaccine"),
        ("dose", "Dose"),
        ("health", "Comorbidities"),
        ("prior", "Prior infection"),
        ("period", "Calendar period"),
        ("window", "Time after dose"),
    ]
    choices = "".join(
        f'<label><span>{name}</span><select id="mx-{key}" name="{key}" aria-label="{name}"></select></label>'
        for key, name in filters
    )
    sources = "".join(
        f'<button type="button" data-cohort="{code}" aria-pressed="false"><span>{name}</span><small>{sub}</small></button>'
        for code, name, sub in (
            ("daily", "Czech population", "Exact days · 2020–22"),
            ("weekly", "Prior infection", "Czech weeks · DCCI"),
            ("trials", "Placebo trials", "Exact days · health & tests"),
        )
    )

    def buttons(values, name):
        return "".join(
            f'<button type="button" data-{name}="{v}" aria-pressed="false">{label}</button>'
            for v, label in values
        )

    by = buttons(
        [
            ("window", "After dose"),
            ("age", "Age"),
            ("period", "Period"),
            ("dose", "Dose"),
        ],
        "split",
    )
    return f"""<div id="explorer" class="wrap compare" data-version="{version}">{explore_header(base)}
    <div class="headrow flex between"><div><h1>All-cause mortality</h1><p><span id="mx-lead">Vaccinated vs unvaccinated · day 0 included</span>
    <a class="source-jump" href="{base}papers/?report=mortality#library">{icon("Papers")} Browse sources {icon("arrow")}</a></p></div>
    <div class="flex x-actions"><button type="button" class="btn primary" id="mx-see">See rates ↓</button><button type="button" class="btn outline" data-copy>Copy link</button>
    <a href="{base}reports/day-zero-mortality/" class="btn outline">Report {icon("link")}</a></div></div>
    <section class="viz settings">
    <div class="cohorts" role="group" aria-label="Data source">{sources}</div>
    <div class="mx-hint"><p id="cohort-hint"></p><button id="mx-reset" type="button">Reset filters</button></div>
    <div id="mx-options">{choices}</div>
    <div id="mx-health-note"></div></section>
    <noscript>Enable JavaScript to filter the results or open the report above.</noscript>
    <p id="mx-status" role="status">Loading comparisons…</p>
    <div id="mx-display" hidden>
    <div class="mx-grid">
    <section class="viz mx-main">
    <div class="flex between"><div class="flag"><i></i> Selected group</div><select id="mx-method" aria-label="Rate method"><option value="matched">Matched rates</option><option value="crude">Crude rates</option></select></div>
    <h2 id="mx-heading"></h2><p id="mx-strata"></p>
    <div id="mx-rates" aria-live="polite"></div>
    <p id="mx-summary"></p>
    <div id="mx-warning"></div>
    </section>
    <section class="viz mx-chart">
    <div class="flex between chart-controls"><div role="group" class="segments" aria-label="Compare by">{by}</div>
    <div class="switch" role="group" aria-label="Display"><button data-mx-format="plot" aria-label="Chart" title="Chart" aria-pressed="true">{icon("chart")}</button><button data-mx-format="table" aria-label="Data table" title="Data table" aria-pressed="false">{icon("table")}</button></div></div>
    <h2 id="mx-title"></h2>
    <p id="mx-caption"></p><div id="mx-legend"></div>
    <div id="mx-rows"></div>
    <div class="chart-cite"><button type="button" id="mx-all"></button><button id="mx-csv" type="button">{icon("download")} CSV</button></div>
    </section></div>
    <section class="viz mx-methods">
    <div class="flex between"><div class="flag">{icon("info")} How to read this</div><a id="mx-source" rel="noopener noreferrer" target="_blank"></a></div>
    <p id="mx-note"></p><p><a href="{base}trial-day-zero/">Review trial exclusions and day 0 outcomes {icon("arrow")}</a></p><details><summary>Who was counted and how?</summary><p id="mx-methodology"></p><p id="mx-overlap"></p>
    <a href="{git}/blob/main/research/docs/EXPLORER.md">Calculations and sources {icon("link")}</a></details>
    <div class="flex between"><a href="{base}reports/dcci-follow-up/">Check follow-up {icon("arrow")}</a>
    <a href="{base}papers/?report=mortality#submit">Submit a paper {icon("arrow")}</a></div></section></div></div>
    <script defer src="{base}mortality.js?v={version}"></script>"""
