"""Visual summaries for the public evidence explorer."""

import json
import math
from collections import Counter
from html import escape as h
from urllib.parse import urlencode, urlparse

from charts_mortality import charts as mortality
from charts_safety import charts as safety
from charts_trials import charts as trials
from sentences import SENTENCES

PATHS = {
    "Overview": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "Reports": "M4 3v18h17M9 16v-5m5 5V4m5 12V8",
    "Statements": "M4 5h16v13H9l-5 4zm4 5h8m-8 4h5",
    "Papers": "M14 2H5v20h14V7l-5-5Zm0 0v5h5M9 12h6m-6 4h6",
    "Method": "M12 6C8 3 6 3 2 4v15c4-1 6-1 10 2 4-3 6-3 10-2V4c-4-1-6-1-10 2v15",
    "search": "M10 3a7 7 0 1 0 .01 0M15 15l6 6",
    "close": "m6 6 12 12M6 18 18 6",
    "back": "m14 6-6 6 6 6",
    "next": "m10 6 6 6-6 6",
    "arrow": "M4 12h16m-6-6 6 6-6 6",
    "link": "M6 18 18 6M7 6h11v11",
    "trend": "M2 14h5l4-10 4 16 3-9h4",
    "date": "M3 5h18v16H3zM7 3v4M17 3v4M3 10h18",
    "Trials": "M8 3h8m-6 0v7L4 20a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1L14 10V3M8 14h8",
    "Safety": "M12 2c2 2 5 3 8 4v5c0 5-3 9-8 11-5-2-8-6-8-11V6c3-1 6-2 8-4ZM8 12l3 3 5-6",
    "chart": "M3 20h18M6 16v-5m6 5V4m6 12V9",
    "table": "M3 4h18v16H3zM3 10h18M3 15h18M11 4v16",
    "download": "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    "info": "M12 2a10 10 0 1 0 .01 0M12 11v5m0-9v.3",
    "copy": "M8 8h13v13H8zM15 5V3H3v12h2",
    "check": "M5 12l5 5 9-10",
}
PATHS["Mortality"] = PATHS["trend"]
PATHS["Public statements"] = PATHS["Statements"]


def icon(symbol):
    return f'<svg class="glyph" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="{PATHS[symbol]}"/></svg>'


def payload(d):
    return h(
        json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        quote=True,
    )


def statement_views(records, base):
    fields = (
        ("verdict", "Assessment", "Assessment of the original wording"),
        ("topic", "Topic", "Statements by subject"),
        ("kind", "Speaker", "Statements by speaker role"),
    )
    return [
        {
            "tab": tab,
            "title": title,
            "kind": "bars",
            "scope": f"{len(records)} selected public statements · 11 countries and EU institutions",
            "unit": "Statements",
            "note": "The sample is selected. Counts cannot rank countries, speakers or outlets.",
            "source": "Statement index",
            "url": base + "statements/",
            "decimals": 0,
            "rows": [
                {"label": k, "value": n}
                for k, n in Counter(r[key] for r in records).most_common()
            ],
        }
        for key, tab, title in fields
    ]


def get_views(data, records, base):
    groups = {"public-statements": statement_views(records, base)}
    for fn in (mortality, safety, trials):
        groups.update(fn(data))
    for slug, views in groups.items():
        assert len(views) >= 2 and len({c["tab"] for c in views}) == len(views), slug
        for c in views:
            c["sentence"] = SENTENCES[slug][c["tab"]]
            assert c["kind"] in {"line", "bars", "interval"}, slug
            assert (
                urlparse(c["url"]).scheme == "https" and not urlparse(c["url"]).username
            )
            for key in ["tab", "title", "scope", "unit", "note", "source", "rows"]:
                assert c[key], (slug, key)
            for row in c["rows"]:
                assert row["label"] and math.isfinite(row["value"]), slug
                if c["kind"] == "interval":
                    assert row["lo"] <= row["value"] <= row["hi"], slug
                if "secondary" in row:
                    assert math.isfinite(row["secondary"]) and len(c["legend"]) == 2, (
                        slug
                    )
                if c["kind"] == "bars":
                    assert min(row["value"], row.get("secondary", 0)) >= 0
    return groups


def revision_data(data):
    ons = json.loads((data / "outcomes" / "ons.json").read_text())
    out = {}
    for mode in ("covid", "all", "other"):
        rows = ons["series"][f"Both|All|{mode}|3plus"]
        points = []
        for month, now in zip(ons["months"], rows, strict=True):
            if now[3] is None:
                continue
            before = now[7] if len(now) > 7 else now
            assert now[1] == before[1] and not now[6] and not before[6]
            points.append(
                {
                    "date": month,
                    "now": now[3:6],
                    "before": before[3:6],
                    "deaths": now[1],
                    "time": [now[2], before[2]],
                    "row": now[0],
                }
            )
        assert len(points) == 20
        out[mode] = points
    return out


def revision(data, base):
    return f"""<section class="revision viz" data-series="{payload(revision_data(data))}">
<div class="flex between"><div class="flag"><i></i>ONS · England</div>
<div class="flex cause-actions"><button type="button" class="ons-download" aria-label="Download mortality revisions CSV" title="Download mortality revisions CSV">{icon("download")}</button><select id="cause" aria-label="Cause of death"><option value="covid">COVID-19</option><option value="all">All causes</option><option value="other">Non-COVID</option></select></div></div>
<h2>Mortality rate revisions</h2>
<p class="scope">The lines compare original and corrected rates for the same people 21+ days after dose 3 or a booster.<br>Age-standardised deaths per 100,000 person-years</p>
<div class="reading">
<span class="readout"><i class="swatch fixed"></i>Corrected <strong id="rateNow"></strong></span>
<span class="readout"><i class="swatch superseded"></i>Original <strong id="rateWas"></strong></span>
<output id="period" for="month"></output>
</div>
<div class="curve"><div id="trajectory" aria-hidden="true"></div>
<input type="range" min="0" max="19" value="13" id="month" aria-label="Inspect month" aria-describedby="intervals"></div>
<div class="axis-meta"><span id="intervals"></span>
<details class="context"><summary>{icon("info")} Why it changed</summary><div><b id="month-data"></b>ONS corrected the time people spent in each group after fourth doses. The death counts stayed the same. Both lines describe the same group. These rates cannot estimate a vaccine effect. <a href="{base}statements/uk-ons-third/">Open the check →</a> · <a href="https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/deaths/datasets/deathsbyvaccinationstatusengland/deathsoccurringbetween1april2021and31may2023" rel="noopener noreferrer" target="_blank">ONS tables ↗</a></div></details>
</div></section>"""


def ring(records, base, linked=True):
    counts = Counter(r["verdict"] for r in records)
    n = len(records)
    arcs = []
    buttons = []
    cursor = -25
    for v in ("Overstated", "Qualified", "Contradicted", "Revised", "Unresolved"):
        value = counts[v]
        fraction = 100 * value / n
        target = base + "statements/?" + urlencode({"verdict": v})
        css = "tone-" + v
        track = f'<circle cx="100" cy="100" r="80" pathLength="100" stroke-dasharray="{fraction - 0.6:.4f} {100 - fraction + 0.6:.4f}" stroke-dashoffset="{-cursor:.4f}" class="{css}"/>'
        if linked:
            arcs.append(
                f'<a href="{target}" data-segment="{v}" tabindex="-1" aria-hidden="true">{track}</a>'
            )
        else:
            arcs.append(f'<g data-segment="{v}">{track}</g>')
        inner = (
            f'<i class="swatch {css}"></i><span>{v}</span><b>{value}</b>{icon("next")}'
        )
        buttons.append(
            f'<a href="{target}" data-slice="{v}">{inner}</a>'
            if linked
            else f'<button type="button" aria-pressed="false" data-slice="{v}">{inner}</button>'
        )
        cursor += fraction
    return f"""<div class="ring-group">
<div class="wheel"><svg viewBox="0 0 200 200" fill="none" aria-hidden="true">{"".join(arcs)}</svg>
<div><strong>{n}</strong><span>statements</span></div></div>
<div class="ring-list">{"".join(buttons)}</div></div>"""


def verdicts(records, base):
    return f"""<section class="summary-viz viz">
<div class="flex between"><div class="flag">{icon("Statements")} Public statements</div><a class="circle-link" aria-label="All statements" href="{base}statements/">{icon("link")}</a></div>
<h2>Assessment breakdown</h2>
<p class="scope">The ring groups selected statements from 11 countries and EU institutions by assessment.</p>
{ring(records, base)}
<div class="ring-footer"><a href="{base}method/#ratings">Assessment guide</a>
<a href="{base}statements/">All statements {icon("arrow")}</a></div></section>"""


def mini(view):
    rows = view["rows"]
    count = len(rows)
    width = 125
    height = 50
    gap = width / count
    points = []
    if view["kind"] == "line":
        top = max(r["value"] for r in rows) or 1
        coords = [
            f"{(width - 6) * i / (count - 1) + 3:.2f},{height - (height - 5) * r['value'] / top:.2f}"
            for i, r in enumerate(rows)
        ]
        points = [
            f'<polygon points="3,50 {" ".join(coords)} 122,50" opacity=".14"/>',
            f'<polyline points="{" ".join(coords)}" fill="none" stroke="currentColor" stroke-width="2.1"/>',
        ]
        points.extend(
            f'<circle cx="{xy.split(",")[0]}" cy="{xy.split(",")[1]}" r="2.4"/>'
            for xy in coords
        )
    elif view["kind"] == "interval":
        low = min(r["lo"] for r in rows)
        high = max(r["hi"] for r in rows)

        if "reference" in view:
            low = min(view["reference"], low)
            high = max(view["reference"], high)

        def x(v):
            if low > 0 and high / low > 120:
                return 6 + (width - 12) * math.log(v / low) / math.log(high / low)
            return 6 + (width - 12) * (v - low) / (high - low or 1)

        for i, r in enumerate(rows):
            y = (i + 0.5) * height / count
            points.append(
                f'<path d="M{x(r["lo"]):.1f} {y:.1f}H{x(r["hi"]):.1f}" fill="none" stroke="currentColor" stroke-width="2.6" opacity=".5"/><circle cx="{x(r["value"]):.1f}" cy="{y:.1f}" r="{min(3.9, 17 / count):.1f}"/>'
            )
    else:
        pair = "secondary" in rows[0]
        top = max(max(r["value"], r.get("secondary", 0)) for r in rows) or 1
        w = min(17, gap * (0.36 if pair else 0.64))
        for i, r in enumerate(rows):
            for j, key in enumerate(["value", "secondary"] if pair else ["value"]):
                v = r[key] / top * height
                x = (i + 0.5) * gap - (w + 1 if pair else w / 2) + j * (w + 2)
                points.append(
                    f'<rect x="{x:.1f}" width="{w:.1f}" rx="{min(w / 3, 3):.1f}" y="{height - v:.2f}" height="{v:.2f}" opacity="{0.4 if j else 1}"/>'
                )
    return f'<svg viewBox="0 0 125 52" class="mini" aria-hidden="true" fill="currentColor">{"".join(points)}</svg>'


def chart_panel(views, slug, small=False):
    tabs = "".join(
        f'<button type="button" aria-pressed="{str(i == 0).lower()}" data-view="{i}">{h(c["tab"])}</button>'
        for i, c in enumerate(views)
    )
    return f"""<section class="chart-panel viz {"compact-plot" if small else ""}" data-views="{payload(views)}" data-slug="{slug}">
<div class="flex between chart-controls">
<div class="segments" role="group" aria-label="Select measure">{tabs}</div>
<div class="switch" role="group" aria-label="Display"><button data-display="plot" aria-label="Chart" title="Chart" aria-pressed="true">{icon("chart")}</button><button data-display="table" aria-label="Data table" title="Data table" aria-pressed="false">{icon("table")}</button></div></div>
<div class="chart-caption"><h2>{h(views[0]["title"])}</h2><p>{h(views[0]["scope"])}</p></div>
<p class="read-guide takeaway">{h(views[0]["sentence"])}</p><div class="chart-guide"></div><div class="chart-body"></div><div class="chart-focus"></div>
<div class="plot-note">{icon("info")}<span>{h(views[0]["note"])}</span></div>
<div class="chart-cite"><a class="citation" href="{h(views[0]["url"])}" rel="noopener noreferrer" target="_blank">{h(views[0]["source"])} ↗</a><button type="button" class="csv">{icon("download")} CSV</button></div></section>"""


def group_bars(records):
    lists = []
    fields = [("topic", "Topic"), ("country", "Location"), ("kind", "Role")]
    switches = "".join(
        f'<button type="button" aria-pressed="{str(i == 0).lower()}" data-dimension="{key}">{text}</button>'
        for i, (key, text) in enumerate(fields)
    )
    for i, (key, _) in enumerate(fields):
        rows = Counter(r[key] for r in records).most_common()
        links = []
        for name, n in rows:
            links.append(f"""<button type="button" aria-pressed="false" data-select="{key}" data-option="{h(name)}"><span>{h(name)}</span>
            <svg aria-hidden="true" viewBox="0 0 100 8" preserveAspectRatio="none"><rect width="100" height="8" rx="2"/><rect width="{100 * n / rows[0][1]:.2f}" height="8" rx="2"/></svg><b>{n}</b></button>""")
        lists.append(
            f'<div class="distribution" data-dim="{key}" {"" if i == 0 else "hidden"}>{"".join(links)}</div>'
        )
    return f"""<section class="viz editorial-bars"><div class="flex between"><h2>Explore by</h2><div class="segments" role="group" aria-label="Statement breakdown">{switches}</div></div><p class="read-guide">Longer bars mean more statements in this selection.</p>{"".join(lists)}</section>"""


def navigation(base):
    return f"""<button class="launch" type="button" aria-label="Search all evidence" aria-keyshortcuts="/" title="Search all evidence (/)">{icon("search")}<kbd>/</kbd></button>
<dialog id="finder" aria-labelledby="finder-title"><form method="dialog">
<label id="finder-title" for="find-text">Find evidence</label>
<div class="flex between">{icon("search")}<input type="search" autofocus id="find-text" placeholder="Reports, papers, DOIs, names…" autocomplete="off">
<button class="circle-link" aria-label="Close search" type="button">{icon("close")}</button></div></form>
<a id="find-papers" href="{base}papers/#library">{icon("Papers")}<span>Browse all papers and sources</span>{icon("arrow")}</a>
<div id="hits" aria-live="polite"></div><small>↑ ↓ Navigate · Enter to open · Esc to close</small></dialog>"""


def pager(r, items, base, group):
    i = items.index(r)
    label = "report" if group == "reports" else "statement"

    def neighbor(pos, side):
        item = items[pos % len(items)]
        title = item.get("title", item.get("who"))
        return f'<a class="circle-link" href="{base}{group}/{item["id"]}/" title="{h(title)}" aria-label="{"Previous" if side == "back" else "Next"} {label}">{icon(side)}</a>'

    path = base + "#reports" if label == "report" else base + "statements/"
    return f"""<div class="trail flex between"><a href="{path}" class="return">{icon("back")} All {group}</a>
<div class="flex stepper">{neighbor(i - 1, "back")}<span>{i + 1} / {len(items)}</span>{neighbor(i + 1, "next")}</div></div>"""


def supporting(b, base):
    # Read pinned outcome estimates from the existing statement comparison dataset.
    key = b["id"]
    mapping = {
        "pcr": "real-world-outcomes",
        "waning": "real-world-outcomes",
        "admission": "real-world-outcomes",
        "death": "real-world-outcomes",
        "ons": "real-world-outcomes",
        "drees": "real-world-outcomes",
        "breakthrough": "ioannidis-and-raoult",
        "ifr": "ioannidis-and-raoult",
        "spread": "covid-vaccine-comparison",
        "child": "covid-vaccine-comparison",
        "trials": "vaccine-audit",
        "moderna": "vaccine-audit",
        "cove": "vaccine-audit",
        "az": "vaccine-audit",
        "heart": "real-world-outcomes",
        "clot": "real-world-outcomes",
        "zero": "day-zero-mortality",
        "tissue": "timing-and-ade",
        "blood": "timing-and-ade",
        "florida": "causes-of-death",
    }
    bars = {
        "pcr": (["Pfizer", "AstraZeneca"], "Lower odds of PCR positivity"),
        "waning": (["2–4 weeks", "25+ weeks"], "Effectiveness against symptoms"),
        "cove": (["Any infection", "Symptoms"], "Moderna efficacy"),
        "admission": (
            ["Pfizer", "Moderna", "AstraZeneca"],
            "Effectiveness against admission",
        ),
        "death": (
            ["Pfizer", "Moderna", "AstraZeneca"],
            "Effectiveness against in-hospital death",
        ),
        "spread": (
            ["Vaccinated index", "Unvaccinated index"],
            "Household contacts infected",
        ),
    }
    if key in bars:
        import re

        names, description = bars[key]
        nums = re.findall(r"([0-9.]+)%", b["metric"])
        content = f"<b>{description}</b>"
        for name, num in zip(names, nums, strict=True):
            assert 0 <= float(num) <= 100
            content += f"""<div class="ref-bar"><span>{name}</span><strong>{num}%</strong>
            <svg viewBox="0 0 100 5" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="5"/><rect width="{num}" height="5"/></svg></div>"""
    else:
        content = f'<strong class="metric">{h(b["metric"])}</strong>'
    return f"""<section class="viz supporting"><div class="flag">Related analysis</div>
<h2>{h(b["title"])}</h2>{content}<p>{h(b["detail"])}</p>
<details><summary>Scope and calculations</summary><p>{h(b["calculation"])}</p><p>Population, period or outcome may differ from the statement.</p></details>
<div class="flex between"><a href="{h(b["source"])}" target="_blank" rel="noopener noreferrer">Study {icon("link")}</a><a href="{base}reports/{mapping[key]}/">Explore report {icon("arrow")}</a></div></section>"""


def related_topic(records, r, base):
    """Offer adjacent checks without suggesting a representative sample."""
    same = [t for t in records if t["topic"] == r["topic"]]
    groups = Counter(t["verdict"] for t in same)
    path = base + "statements/?" + urlencode({"topic": r["topic"]})
    keys = [
        key
        for key in ("Overstated", "Qualified", "Contradicted", "Revised", "Unresolved")
        if groups[key]
    ]
    strips = []
    legend = []
    for key in keys:
        v = groups[key]
        target = h(path + "&verdict=" + key)
        strips.append(
            f'<a href="{target}" aria-label="{v} {key}" class="tone-{key}"><svg width="{100 * v / len(same):.3f}%" height="13" aria-hidden="true"><rect width="100%" height="13" rx="3"/></svg></a>'
        )
        legend.append(
            f'<a href="{target}"><i class="swatch tone-{key}"></i>{key} <strong>{v}</strong></a>'
        )
    return f"""<section class="viz related"><div class="flex between"><h2>{h(r["topic"])} · {len(same)} statement checks</h2><a href="{h(path)}">See all {icon("arrow")}</a></div>
    <p class="read-guide">Each colour shows the share of checks with that assessment.</p><div class="strip">{"".join(strips)}</div><div class="topic-legend">{"".join(legend)}</div></section>"""
