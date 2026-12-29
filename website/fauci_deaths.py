"""Static, accessible comparison for the archived CDC death series."""

import csv
import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "research/data/fauci/cdc-deaths.json"


def export(folder):
    """Export the frozen CDC observations, with original precision and zeroes."""
    data = json.loads(FILE.read_text(encoding="utf-8"))
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / "cdc-deaths.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(data["columns"])
        writer.writerows(data["rows"])


def _track(amount, tone):
    return f"""<svg aria-hidden="true" focusable="false" viewBox="0 0 1000 12" preserveAspectRatio="none">
<rect width="1000" height="12" class="fd-rail"/>
<rect width="{amount * 1000:.4f}" height="12" class="fd-{tone}"/></svg>"""


def _ages(name, groups):
    def row(age, group):
        return f"""<tr><th scope="row">{age.replace('-', '–')}</th>
<td>{group['v_deaths']:,}</td><td>{group['u_deaths']:,}</td>
<td>{group['v_weekly']:.3f}</td><td>{group['u_weekly']:.3f}</td></tr>"""

    body = "".join(row(a, g) for a, g in groups.items() if a != "all_ages_adj")
    return f"""<table><caption>{name} 2021</caption>
<thead><tr><th scope="col" rowspan="2">Age</th><th colspan="2" scope="colgroup">Deaths</th>
<th colspan="2" scope="colgroup">Weekly rate</th></tr>
<tr><th scope="col">Vacc.</th><th scope="col">Unvacc.</th>
<th scope="col">Vacc.</th><th scope="col">Unvacc.</th></tr></thead>
<tbody>{body}</tbody></table>"""


def render():
    months = json.loads(FILE.read_text(encoding="utf-8"))["months"]
    june = months["JUN 2021"]["all_ages_adj"]
    may = months["MAY 2021"]["all_ages_adj"]
    v, u = june["v_deaths"], june["u_deaths"]
    vr, ur = june["v_weekly"], june["u_weekly"]
    total = v + u
    mv, mu = may["v_deaths"], may["u_deaths"]
    return f"""<section class="fd-card" aria-labelledby="fd-heading">
<div class="fd-top"><span>June 2021 · Ages 12+ · 30 US jurisdictions</span>
<a href="/covid19/fauci/cdc-deaths.csv" download>Weekly data ↓ CSV</a></div>
<h3 id="fd-heading">COVID-19 deaths by vaccination status</h3>
<div class="fd-grid">
<section class="fd-share"><h4>Share of reported deaths</h4>
<p>Of {total:,} COVID-associated deaths in the two groups, {u / total:.1%} were among unvaccinated people.</p>
<div class="fd-bar">{_track(v / total, "v")}</div>
<div class="fd-key"><div><strong>{v / total:.1%}</strong>Vaccinated<br>{v:,} deaths</div>
<div><strong>{u / total:.1%}</strong>Unvaccinated<br>{u:,} deaths</div></div></section>
<section class="fd-rates"><h4>Age-adjusted rates</h4>
<p>Per 100,000 people in each group, the average weekly rate was {june['u_to_v']:.2f}× as high among unvaccinated people.</p>
<div class="fd-rate"><span>Vaccinated <b>{vr:.3f}</b></span>{_track(vr / ur, 'v')}</div>
<div class="fd-rate"><span>Unvaccinated <b>{ur:.3f}</b></span>{_track(1, 'u')}</div></section>
</div>
<p class="fd-may"><b>May 2021</b> · {mv:,} vaccinated and {mu:,} unvaccinated deaths.
The unvaccinated share was {mu/(mv+mu):.1%}. The corresponding weekly rates were {may['v_weekly']:.3f} and {may['u_weekly']:.3f} per 100,000 ({may['u_to_v']:.2f}×).</p>
<p class="fd-note">CDC groups deaths by the week of the positive specimen. May covers 2–29 May and June covers 30 May–3 July.
Vaccinated means the primary series was complete at least 14 days earlier. Unvaccinated means no dose was verified.
CDC excluded partial vaccination and the first 14 days after completion. This comparison cannot measure effects from day zero.</p>
<details><summary>Compare six age groups and check the calculation</summary>
<p>Age-specific rates are weekly averages per 100,000 in each vaccination group. Zero recorded deaths can occur in small samples even when risk exists.</p>
<div class="fd-tables">{_ages("June", months["JUN 2021"])}{_ages("May", months["MAY 2021"])}</div>
<p>Counts sum CDC weeks 18–21 and 22–26 separately. The overall rates average each week’s CDC rates standardized to the 2000 US population.
Ratios divide unrounded average rates. CDC capped vaccination coverage at 95% for denominator estimates.
Age adjustment leaves other differences between groups, including health status. These data cover participating jurisdictions and COVID-associated deaths only.</p>
</details></section>"""
