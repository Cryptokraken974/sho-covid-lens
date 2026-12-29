"""Publish only the verified infection-denominated aggregate tables."""

import csv
import json
import math
import re
from html import escape
from pathlib import Path
from urllib.parse import urlparse

from visuals import icon

SOURCES = ("covid", "gulf", "seasons", "observations")
DIMS = ("age", "sex", "health", "outcome")
OUTCOMES = ("hospital", "icu", "death")


def collect(data: Path):
    result = []
    for key in SOURCES:
        with (data / "respiratory" / f"{key}.json").open() as f:
            studies = json.load(f)
        for study in studies:
            assert re.fullmatch(r"[a-z0-9-]+", study["id"])
            assert study["virus"] in ("COVID-19", "Seasonal flu")
            for attr in (
                "country",
                "period",
                "title",
                "source",
                "method",
                "note",
                "rows",
            ):
                assert study[attr]
            for attr in ("url", "dataUrl"):
                u = urlparse(study.get(attr, study["url"]))
                assert u.scheme == "https" and u.hostname and not u.username
            seen = set()
            for row in study["rows"]:
                cell = tuple(row[d] for d in DIMS)
                assert all(cell) and cell not in seen, (study["id"], cell)
                seen.add(cell)
                assert row["sex"] in ("All", "Male", "Female")
                assert (
                    row["outcome"] in OUTCOMES and study["definitions"][row["outcome"]]
                )
                assert 0 <= row["value"] <= 100000
                if row["lo"] is None:
                    assert row["hi"] is None
                else:
                    assert row["kind"] and 0 <= row["lo"] <= row["value"] <= row["hi"]
                assert all(
                    row[k] is None or (math.isfinite(row[k]) and row[k] >= 0)
                    for k in ("events", "infections")
                )
                assert row["infections"] != 0
            result.append(study)
    assert len({s["id"] for s in result}) == len(result)
    return result


def export(data, out):
    studies = collect(data)
    out.mkdir(exist_ok=True, parents=True)
    (out / "rates.json").write_text(
        json.dumps(studies, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    )
    with (out / "rates.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        first = ("id", "virus", "country", "period", "title")
        fields = (*DIMS, "events", "infections", "value", "lo", "hi", "kind", "detail")
        last = ("method", "note", "source", "url", "dataUrl")
        writer.writerow([*first, *fields, "unit", "definition", *last])
        for study in studies:
            for r in study["rows"]:
                writer.writerow(
                    [
                        *(study[key] for key in first),
                        *(r.get(key) for key in fields),
                        "per 100,000 estimated infections",
                        study["definitions"][r["outcome"]],
                        *(study.get(key) for key in last),
                    ]
                )
    return studies


def modes(base, patients=False):
    return (
        '<div class="risk-modes">'
        + "".join(
            f'<a href="{base}flu/{path}"'
            + (' aria-current="page"' if patients == bool(path) else "")
            + f">{text}</a>"
            for path, text in [
                ("", "Per 100,000 infections"),
                ("emergency/", "Emergency patients"),
            ]
        )
        + "</div>"
    )


def inventory(studies):
    def row(d):
        records = d["rows"]

        def link(k, text):
            return f'<a href="{escape(d[k])}" target="_blank" rel="noopener noreferrer">{escape(text)} ↗</a>'

        raw = (
            link("dataUrl", "Data")
            if d.get("dataUrl") and d["dataUrl"] != d["url"]
            else ""
        )
        counts = sum(
            r["events"] is not None and r["infections"] is not None for r in records
        )
        available = [
            title
            for dim, title in (
                ("age", "Age"),
                ("sex", "Sex"),
                ("health", "Medical risk"),
            )
            if len({r[dim] for r in records}) > 1
        ]
        outcomes = [
            title
            for k, title in (
                ("hospital", "Hospital"),
                ("icu", "ICU + HDU" if d["id"].startswith("eng-flu") else "ICU"),
                ("death", "Death"),
            )
            if any(r["outcome"] == k for r in records)
        ]
        return f"""<tr><th scope="row">{escape(d["country"])}<small>{escape(d["period"])}</small></th>
        <td>{escape(d["title"])}</td><td>{", ".join(outcomes)}</td><td>{", ".join(available) or "Overall only"}</td>
        <td>{counts} / {len(records)}</td><td>{link("url", "Study")} {raw}</td></tr>"""

    result = []
    for virus in ("COVID-19", "Seasonal flu"):
        series = sorted(
            (d for d in studies if d["virus"] == virus),
            key=lambda d: (d["country"], d["id"]),
        )
        result.append(f"""<div class="table-scroll" tabindex="0" role="region" aria-label="{virus} source tables"><table>
        <caption>{virus}</caption><thead><tr><th>Place &amp; period</th><th>Study</th><th>Outcomes</th><th>Breakdowns</th><th>Paired counts</th><th>Originals</th></tr></thead>
        <tbody>{"".join(row(d) for d in series)}</tbody></table></div>""")
    return "".join(result)


def comparison(base, git, version, trail, studies):
    n = sum(len(s["rows"]) for s in studies)

    def select(k, name):
        return f'<label class="risk-{k}"><span>{name}</span><select id="rp-{k}" name="{k}"></select></label>'

    presets = [
        ("nl", "Netherlands"),
        ("hk", "Hong Kong"),
        ("qatar", "Qatar"),
        ("uae", "UAE"),
        ("sex", "By sex"),
        ("risk", "Comorbidities"),
        ("fluRisk", "Flu risk groups"),
        ("kids", "Children"),
        ("icu", "ICU & HDU"),
    ]
    examples = "".join(
        f'<button type="button" data-example="{k}">{s}</button>' for k, s in presets
    )
    tabs = "".join(
        f'<button data-group="{k}" type="button">{s}</button>'
        for k, s in [
            ("age", "Age"),
            ("sex", "Sex"),
            ("health", "Medical risk"),
            ("period", "Period"),
        ]
    )
    data_link = git + "/blob/main/research/docs/RESPIRATORY.md"
    return f"""<div class="wrap compare" id="infection-risk" data-version="{version}">{trail}
    <div class="headrow flex between"><div><h1>COVID-19 vs seasonal flu</h1>
    <p>Estimated outcomes per 100,000 infections, including infections missed by testing.
    <a class="source-jump" href="{base}papers/?report=flu#library">{icon("Papers")} Browse sources {icon("arrow")}</a></p></div>
    {modes(base)}</div>
    <div id="rp-loading" role="status">Loading infection estimates…</div>
    <noscript>Enable JavaScript for filters or download the table below.</noscript>
    <div id="rp-ready" hidden>
      <section class="viz risk-filter">
        <div class="rp-examples"><strong>Explore</strong>{examples}</div>
        <div class="rp-fields">
        {select("covid", "COVID-19 · study &amp; period")}{select("flu", "Seasonal flu · study &amp; period")}
        {select("age", "Age")}{select("sex", "Sex")}{select("health", "Comorbidities")}
        </div>
        <div class="flex between rp-caption"><p id="rp-scope"></p><button type="button" id="rp-reset">Reset</button></div>
      </section>
      <div class="rp-unit"><b>Per 100,000 infections</b><span>Each outcome has its own scale. Select a card to explore.</span></div>
      <div id="rp-rates" aria-live="polite"></div>
      <div id="rp-advice"></div>
      <div class="risk-grid">
        <section class="viz rp-profile">
          <div class="flex between rp-controls"><div role="group" aria-label="Group by" class="segments">{tabs}</div>
          <div class="switch" role="group" aria-label="Display"><button data-format="plot" aria-label="Chart" title="Chart">{icon("chart")}</button>
          <button data-format="table" aria-label="Data table" title="Data table">{icon("table")}</button></div></div>
          <div class="flex between rp-h"><h2 id="rp-chart-title"></h2>
          <select aria-label="Outcome" id="rp-metric"><option value="hospital">Hospital admission</option><option value="icu">Intensive care</option><option value="death">Death</option></select></div>
          <p id="rp-explanation"></p>
          <div class="rp-key"><b class="cov">COVID-19</b><b class="infl">Seasonal flu</b><button type="button" id="rp-scale">Log scale</button></div>
          <div id="rp-plot"></div>
          <div class="chart-cite"><button type="button" data-copy>Copy link</button>
          <button id="rp-download" type="button">{icon("download")} Selection CSV</button></div>
        </section>
        <aside class="viz rp-audit"><div class="flag">{icon("info")} Behind the numbers</div>
        <div id="rp-sources"></div>
        <a href="{base}papers/?report=flu#submit" class="btn outline">Submit a paper {icon("arrow")}</a></aside>
      </div>
    </div>
    <section class="viz rp-data"><div class="flex between"><h2>Source tables</h2>
    <div class="flex"><a href="rates.csv" download>{icon("download")} All {n} estimates</a><a href="rates.json" download>JSON</a></div></div>
    <p>Use counts from the same population and period. Hospital, ICU and death records can overlap. A dash means the source lacks that estimate. Zero can reflect limited precision or few events.</p>
    <details id="rp-inventory"><summary>Original study tables and data coverage · {len(studies)} study periods</summary>
    <p>Paired counts show how many estimates include both an outcome count and an infection denominator. Counts can be modelled. Some studies only report rates. Separate breakdowns may come from different subgroups.</p>
    {inventory(studies)}</details>
    <details><summary>Two discrepancies in the source tables</summary>
    <p>Indiana reported 1,099 deaths overall, but 493 among males and 580 among females. We kept the 26 other deaths in the total without assigning them to a sex. <a href="https://scholarworks.indianapolis.iu.edu/server/api/core/bitstreams/315235b6-9146-4655-9980-8e9da57d15a3/content#page=11">Indiana Table 1 ↗</a></p>
    <p>A Welsh estimate applied 42 reports of flu-like illness among 2,306 survey respondents to a full year. The original survey measured one week of symptoms. We excluded this estimate. <a href="https://www.gov.wales/sites/default/files/publications/2023-07/science-evidence-advice-the-social-cost-of-a-covid-infection-october-2022.pdf#page=32">Welsh appendix ↗</a> · <a href="https://assets.publishing.service.gov.uk/media/5ae1a8ba40f0b60a9a985c94/Weekly_national_influenza_report_week_17_2018.pdf#page=2">Original week 16 result ↗</a></p></details>
    <details><summary>How the rates were calculated</summary>
    <p>Each card has its own scale. For paired counts, divide the number of outcomes by estimated infections and multiply by 100,000. Some studies modelled the rate directly. We keep published rates when printed counts are rounded. A rate is never used to invent a missing count.</p>
    <p>These are historical study estimates. Differences in immunity, age, access to care, hospital policy and death attribution affect the results. The dashboard does not calculate a relative risk across studies.</p></details>
    <a href="{data_link}">Methods, original datasets and exclusions {icon("link")}</a></section>
    </div><script defer src="{base}respiratory.js?v={version}"></script>"""
