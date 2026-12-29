"use strict";
(() => {
  const root = el("infection-risk"),
    $ = (k) => el("rp-" + k);
  const list = (sel) => [...root.querySelectorAll(sel)];
  const measures = {
    hospital: "Hospital admission",
    icu: "Intensive care",
    death: "Death",
  };
  const groups = {
    age: "Age",
    sex: "Sex",
    health: "Medical risk",
    period: "Study period",
  };
  const dimensions = ["age", "sex", "health"],
    both = ["covid", "flu"];
  const keys = ["cov", "infl"];
  const nl = "nl-seasonal-2015";
  const examples = {
    nl: ["nl-covid-2", nl, "age", "hospital"],
    hk: ["hk-omicron-2", "hk-h3n2-2-3", "period", "death"],
    qatar: ["qatar-2020", nl, "age", "hospital"],
    uae: ["uae-ifr-20210101", nl, "period", "death"],
    sex: ["indiana-covid", nl, "sex", "hospital", "18+"],
    risk: [
      "dk-covid-wave2",
      nl,
      "health",
      "death",
      "51–60",
      "No recorded comorbidity",
    ],
    kids: ["de-covid-children", nl, "age", "hospital", "0–4"],
    icu: ["qatar-2020", "eng-flu-2014", "period", "icu"],
    fluRisk: [
      "nl-covid-2",
      nl,
      "health",
      "hospital",
      "65–69",
      "Low medical risk",
    ],
  };
  const names = ["COVID-19", "Seasonal flu"];
  const allNames = {
    age: "All ages",
    sex: "Both sexes",
    health: "All risk groups",
  };
  const num = (v) =>
    v == null
      ? "—"
      : v.toLocaleString("en-US", {
          maximumFractionDigits: v >= 100 ? 0 : v >= 10 ? 1 : v >= 1 ? 2 : 4,
        });
  const val = (k, v) => (v === "All" ? allNames[k] : v);
  const unique = (items) => Array.from(new Set(items));
  const short = (d) =>
    d.country === "United Arab Emirates"
      ? "UAE"
      : d.id === "indiana-covid"
        ? "Indiana, US"
        : d.country;
  const studyName = (d) =>
    short(d) +
    " · " +
    d.period +
    (d.id.startsWith("hk-h3n2")
      ? " · H3N2"
      : d.id.startsWith("eng-flu")
        ? " · ICU/HDU"
        : d.id.includes("-ifr-")
          ? " · IFR"
          : "");
  const sameGroup = (a, b) => dimensions.every((k) => a[k] === b[k]);
  const find = (d, s, metric) =>
    d.rows.find((r) => sameGroup(r, s) && r.outcome === metric);
  const matches = (r, s, except) =>
    dimensions.every((k) => k === except || r[k] === s[k]);
  const press = (b, active) => b.setAttribute("aria-pressed", String(active));
  const unit = "per 100,000 infections";
  let catalog, studies, state, tableRows;
  function tag(parent, type, text, cls) {
    const n = document.createElement(type);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    parent.append(n);
    return n;
  }
  function link(p, label, url) {
    const a = tag(p, "a", label + " ↗");
    a.href = url;
    a.rel = "noreferrer noopener";
    a.target = "_blank";
  }
  function svg(parent, name, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    parent.append(node);
    return node;
  }
  function ci(row) {
    return row && row.lo != null
      ? row.kind + " " + num(row.lo) + "–" + num(row.hi)
      : "";
  }
  function family(id) {
    return (
      [
        "nl-covid-",
        "qatar-ifr-",
        "uae-ifr-",
        "eng-flu-",
        "hk-omicron-",
        "hk-h3n2-",
        "dk-covid-",
      ].find((k) => id.startsWith(k)) || id
    );
  }
  function order(a, b) {
    // Denmark's Omicron survey followed both earlier waves.
    const key = (s) => s.id.replace("dk-covid-omicron", "dk-covid-wave3");
    return key(a).localeCompare(key(b), "en", { numeric: true });
  }
  function familyStudies(study) {
    return catalog.filter((d) => family(d.id) === family(study.id)).sort(order);
  }
  function label(d, m) {
    if (d.id === "qatar-2020" && m === "hospital") return "Acute-care beds";
    if (d.id.startsWith("eng-flu")) return "ICU + high-dependency care";
    if (m === "death") {
      if (d.id.startsWith("nl-covid")) return "All-cause excess deaths";
      if (d.id.startsWith("hk-h3n2")) return "Excess deaths";
      if (d.id.startsWith("dk-covid")) return "30-day deaths";
      if (d.id === nl) return "Modelled flu deaths";
    }
    if (m === "hospital" && d.id.startsWith("hk-h3n2"))
      return "Excess respiratory admissions";
    return "";
  }
  function options(k) {
    const categories = unique(studies.flatMap((d) => d.rows.map((r) => r[k])));
    const ageNum = (v) => (v.startsWith("<") ? -1 : parseInt(v, 10));
    return categories.sort((a, b) =>
      a === "All"
        ? -1
        : b === "All"
          ? 1
          : k === "age"
            ? ageNum(a) - ageNum(b) || a.localeCompare(b)
            : a.localeCompare(b),
    );
  }
  function pick(preset) {
    const [covid, flu, by, metric, age = "All", health = "All"] =
      examples[preset];
    restore({ covid, flu, by, metric, age, health, sex: "All" });
  }
  function restore(input) {
    const [covid, flu] = both.map(
      (name, i) =>
        catalog.find((d) => d.virus === names[i] && d.id === input[name])?.id ||
        examples.nl[i],
    );
    state = {
      covid,
      flu,
      by: Object.hasOwn(groups, input.by) ? input.by : "age",
      metric: Object.hasOwn(measures, input.metric) ? input.metric : "hospital",
      scale: ["linear", "log"].includes(input.scale) ? input.scale : "auto",
      format: input.format === "table" ? "table" : "plot",
    };
    studies = both.map((k) => catalog.find((d) => d.id === state[k]));
    for (const k of dimensions) {
      const opts = options(k);
      state[k] = opts.includes(input[k]) ? input[k] : opts[0];
    }
    render();
  }
  function chooseStudy(k, id) {
    const d = catalog.find((s) => s.id === id);
    const s = { ...state, [k]: id };
    if (!d.rows.some((r) => sameGroup(r, s))) {
      // Choose an actual starting profile for a new study. Within a study an
      // unsupported combination always stays missing. Never backfill from totals.
      const best =
        d.rows.find((r) => dimensions.every((axis) => r[axis] === "All")) ||
        d.rows.find(
          (r) =>
            r.sex === "All" &&
            r.health === "All" &&
            ["0–17", "18+", "3+"].includes(r.age),
        ) ||
        d.rows.find(
          (r) =>
            r.sex === "All" &&
            r.health === "No recorded comorbidity" &&
            r.age === "51–60",
        ) ||
        d.rows[0];
      for (const field of dimensions) s[field] = best[field];
    }
    const available = d.rows.filter((r) => sameGroup(s, r));
    if (!available.some((r) => r.outcome === s.metric))
      s.metric = available[0].outcome;
    if (
      d.id.startsWith("eng-flu") ||
      d.id.startsWith("uae-ifr-") ||
      d.id.startsWith("qatar-ifr-") ||
      d.id.startsWith("hk-h3n2")
    )
      s.by = "period";
    else if (d.id === "es-covid-first" && s.sex === "All") s.by = "sex";
    else if (k === "covid") s.by = "age";
    restore(s);
  }
  function controls() {
    for (const k of both) $(k).value = state[k];
    for (const k of dimensions) {
      const values = options(k),
        select = $(k);
      select.replaceChildren(
        ...values.map((v) => {
          const available = studies.some((s) =>
            s.rows.some((r) => r[k] === v && matches(r, state, k)),
          );
          return new Option(
            val(k, v) +
              (available || v === state[k] ? "" : " · needs other filters"),
            v,
          );
        }),
      );
      select.value = state[k];
      select.disabled = values.length < 2;
    }
    $("metric").value = state.metric;
    for (const b of list("[data-example]")) {
      const [covid, flu, by, m, a = "All", h = "All"] =
        examples[b.dataset.example];
      press(
        b,
        covid === state.covid &&
          flu === state.flu &&
          by === state.by &&
          state.age === a &&
          state.health === h &&
          m === state.metric &&
          state.sex === "All",
      );
    }
    for (const b of list("[data-group]"))
      press(b, b.dataset.group === state.by);
    for (const b of list("[data-format]"))
      press(b, b.dataset.format === state.format);
    const [a, b] = studies;
    const text =
      a.country === b.country
        ? "Same country, different periods and methods."
        : "Different populations, periods and methods.";
    $("scope").textContent =
      text +
      " These estimates cannot establish which virus was riskier for the same people.";
  }
  function summary() {
    const box = $("rates");
    box.replaceChildren();
    const presence = studies.map((d) =>
      d.rows.some((r) => sameGroup(r, state)),
    );
    for (const [m, title] of Object.entries(measures)) {
      const card = tag(box, "button", null, "viz rp-card");
      card.type = "button";
      card.dataset.outcome = m;
      card.onclick = () => {
        change({ metric: m });
        root
          .querySelector('[data-outcome="' + m + '"]')
          .focus({ preventScroll: true });
      };
      press(card, state.metric === m);
      const titleRow = tag(card, "span", null, "rp-card-title");
      tag(titleRow, "strong", title);
      tag(titleRow, "span", "↘");
      const pair = studies.map((d) => find(d, state, m)),
        top = Math.max(...pair.map((r) => r?.value || 0));
      pair.forEach((r, i) => {
        const line = tag(card, "span", null, "rp-summary " + keys[i]);
        const heading = tag(line, "span", null, "rp-summary-label");
        tag(heading, "b", names[i]);
        tag(heading, "strong", num(r?.value));
        const track = svg(line, "svg", { "aria-hidden": true });
        if (r)
          svg(track, "rect", {
            width: (top ? (100 * r.value) / top : 0) + "%",
            height: "100%",
            rx: 3,
          });
        const qualifier = r ? label(studies[i], m) : "";
        const message = !r
          ? presence[i]
            ? "Outcome unavailable"
            : "Group unavailable"
          : [qualifier, ci(r)].filter(Boolean).join(" · ") ||
            "No interval reported";
        tag(line, "small", message);
      });
    }
    let msg;
    if (!presence.some(Boolean))
      msg =
        "Neither source reports this combination. Try one of the groups below or reset the filters.";
    else if (!presence[0] || !presence[1])
      msg =
        "Only " +
        names[presence[0] ? 0 : 1] +
        " has this group. " +
        (state.sex !== "All"
          ? "No sex-specific seasonal flu estimate was available."
          : "Age bands and health categories must match exactly.");
    else if (state.flu.startsWith("eng-flu"))
      msg =
        "England combined intensive care with high-dependency care, which includes patients needing less support than intensive care.";
    else if (state.covid.startsWith("uae-"))
      msg =
        "UAE death rates come from a global model with no UAE antibody survey in its inventory. The flu data are from " +
        studies[1].country +
        ".";
    else if (state.covid === "qatar-2020")
      msg =
        "Qatar included some precautionary admissions. Transfers can appear in both acute care and ICU. Flu data are from " +
        studies[1].country +
        ".";
    else if (state.covid.startsWith("nl-covid-") && state.flu === nl)
      msg =
        "The Dutch COVID-19 study counted excess deaths from all causes. The flu model estimated deaths attributable to influenza.";
    else if (state.covid.startsWith("qatar-"))
      msg =
        "The flu estimate comes from " +
        studies[1].country +
        ". We found no matching all-infection flu series for " +
        studies[0].country +
        ".";
    else
      msg =
        "Each card compares estimates per 100,000 infections on its own scale. The studies use different outcome definitions.";
    const guide = $("advice");
    guide.replaceChildren();
    tag(guide, "span", msg);
    const actions = tag(guide, "span", null, "rp-links");
    if (!presence.some(Boolean)) {
      const offered = new Set();
      for (const d of studies)
        for (const r of d.rows) {
          const keep = dimensions.filter((k) => r[k] === state[k]);
          if (keep.length !== 2) continue;
          const field = dimensions.find((k) => !keep.includes(k));
          const item = val(field, r[field]);
          if (offered.size >= 5 || offered.has(item)) continue;
          offered.add(item);
          tag(
            actions,
            "button",
            (field === "age" ? "Age " : "") + item + " →",
          ).onclick = () =>
            change({ [field]: r[field], metric: r.outcome, by: field });
        }
    }
    if (state.metric === "icu" && state.flu === nl)
      tag(actions, "button", "England ICU & HDU →").onclick = () => pick("icu");
    if (state.sex === "All" && options("sex").length === 1)
      tag(actions, "button", "Sex data →").onclick = () => pick("sex");
    if (!state.health.includes("medical risk") && state.flu === nl)
      tag(actions, "button", "Flu risk groups →").onclick = () =>
        pick("fluRisk");
    if (state.flu !== nl)
      tag(actions, "button", "Dutch age groups →").onclick = () => pick("nl");
  }
  function describe() {
    const holder = $("sources");
    holder.replaceChildren();
    studies.forEach((d, i) => {
      const area = tag(holder, "section", null, keys[i]);
      tag(area, "b", d.virus + " · " + d.country);
      tag(area, "small", d.period);
      tag(area, "small", d.title);
      const r = find(d, state, state.metric);
      tag(
        area,
        "p",
        d.definitions[state.metric] ||
          "This study did not report this outcome.",
      );
      if (r) {
        const paired = r.events != null && r.infections != null;
        const message = paired
          ? num(r.events) + " / " + num(r.infections)
          : r.infections != null
            ? num(r.infections)
            : "Published rate or model";
        const reading = tag(area, "div", null, "rp-reading");
        tag(reading, "strong", message);
        tag(
          reading,
          "small",
          paired
            ? "Outcomes / estimated infections"
            : r.infections != null
              ? "Estimated infections · no paired count"
              : "Paired counts unavailable",
        );
        if (r.detail) tag(reading, "p", r.detail);
      } else if (d.definitions[state.metric])
        tag(area, "p", "This group has no estimate for the selected outcome.");
      const details = tag(area, "details");
      tag(details, "summary", "Denominator & limits");
      tag(details, "p", d.method);
      tag(details, "p", d.note);
      const links = tag(area, "div", null, "rp-source-links");
      link(links, d.source, d.url);
      if (d.dataUrl && d.dataUrl !== d.url)
        link(links, "Source data", d.dataUrl);
    });
  }
  function breakdown() {
    const { by, metric } = state;
    // Dates are local to a study. The other virus has no corresponding date.
    if (by === "period")
      return studies.flatMap((d, i) =>
        familyStudies(d)
          .map((s) => {
            const r = find(s, state, metric);
            return {
              name: s.period,
              id: s.id,
              patch: { [both[i]]: s.id },
              active: s.id === d.id,
              entries: [{ s, i, r }],
            };
          })
          .filter((x) => x.entries[0].r),
      );
    // Only groupings reported for the other selected dimensions qualify.
    const rows = options(by)
      .filter((v) => v !== "All")
      .map((v) => {
        const patch = { [by]: v };
        const entries = studies.map((s, i) => ({
          s,
          i,
          r: find(s, { ...state, ...patch }, metric),
        }));
        return { name: v, id: v, patch, active: state[by] === v, entries };
      })
      .filter((x) => x.entries.some((e) => e.r));
    if (by !== "age") return rows;
    // Totals remain selectable in the controls, separate from their component bands.
    const totals = ["0–17", "18+", "17–72", "3+"];
    return rows.filter((x) => !totals.includes(x.name));
  }
  function axes(points) {
    const values = points.flatMap((r) => [r.lo ?? r.value, r.hi ?? r.value]);
    const min = Math.min(...values),
      max = Math.max(...values) || 1;
    const allowed = min > 0 && max > min;
    const log =
      allowed &&
      (state.scale === "log" || (state.scale === "auto" && max / min > 100));
    const top = log
      ? Math.ceil(Math.log10(max))
      : Math.ceil(max / Math.pow(10, Math.floor(Math.log10(max)))) *
        Math.pow(10, Math.floor(Math.log10(max)));
    const bottom = log ? Math.floor(Math.log10(min)) : 0;
    const coord = (v) =>
      (100 * ((log ? Math.log10(v) : v) - bottom)) / (top - bottom) + "%";
    const ticks = log
      ? [10 ** bottom, 10 ** Math.round((top + bottom) / 2), 10 ** top]
      : [0, top / 2, top];
    const b = $("scale");
    b.hidden = !allowed || state.format === "table";
    press(b, log);
    b.onclick = () => change({ scale: log ? "linear" : "log" });
    return { log, coord, ticks: unique(ticks) };
  }
  function selectRow(x) {
    change(x.patch);
    list("[data-row]")
      .find((n) => n.dataset.row === x.id)
      ?.focus({ preventScroll: true });
  }
  function button(p, x, cls) {
    const b = tag(p, "button", null, cls);
    b.type = "button";
    b.dataset.row = x.id;
    press(b, x.active);
    b.onclick = () => selectRow(x);
    b.onkeydown = (e) => {
      if (!["ArrowUp", "ArrowDown"].includes(e.key)) return;
      e.preventDefault();
      const items = list("[data-row]");
      items[
        (items.indexOf(b) + (e.key === "ArrowUp" ? -1 : 1) + items.length) %
          items.length
      ].focus();
    };
    return b;
  }
  function plot(axis) {
    const holder = $("plot");
    const labels = tag(holder, "div", null, "rp-line rp-axis");
    tag(labels, "span", groups[state.by]);
    const ticks = tag(labels, "span");
    // Use a full-width scale with one central label only when it falls at halfway.
    for (const v of axis.ticks)
      if ([0, 50, 100].includes(parseFloat(axis.coord(v))))
        tag(ticks, "span", num(v));
    tag(labels, "span", "Per 100k");
    for (const x of tableRows) {
      const row = button(holder, x, "rp-line rp-point");
      const desc = tag(row, "span", x.name);
      if (state.by === "period")
        tag(desc, "small", x.entries[0].s.virus, keys[x.entries[0].i]);
      const lane = tag(row, "span", null, "rp-lane");
      const values = tag(row, "span", null, "rp-values");
      const tooltip = [x.name];
      x.entries.forEach(({ s, i, r }, j) => {
        const value = num(r?.value);
        const detail = [s.virus, value, ci(r), label(s, state.metric)]
          .filter(Boolean)
          .join(" · ");
        tooltip.push(detail);
        tag(values, "span", value, keys[i]);
        const y = x.entries.length === 1 ? 19 : 10 + 18 * j;
        if (!r) return;
        const canvas = svg(lane, "svg", {
          height: "38",
          width: "100%",
          class: keys[i],
          "aria-hidden": true,
        });
        if (r.lo != null) {
          svg(canvas, "line", {
            x1: axis.coord(r.lo),
            x2: axis.coord(r.hi),
            y1: y,
            y2: y,
            "stroke-width": 3,
            "stroke-linecap": "round",
            opacity: 0.54,
          });
          for (const n of [r.lo, r.hi])
            svg(canvas, "line", {
              x1: axis.coord(n),
              x2: axis.coord(n),
              y1: y - 4,
              y2: y + 4,
            });
        }
        svg(canvas, "circle", { cx: axis.coord(r.value), cy: y, r: 5 });
      });
      row.title = tooltip.join("\n");
      row.setAttribute("aria-label", tooltip.join(". ") + ". Select group");
    }
  }
  function table() {
    const scroller = tag($("plot"), "div", null, "table-scroll");
    const sheet = tag(scroller, "table");
    sheet.setAttribute("aria-label", $("chart-title").textContent + " " + unit);
    const head = tag(tag(sheet, "thead"), "tr");
    for (const h of [
      groups[state.by],
      "Virus",
      "Per 100k",
      "Interval",
      "Outcomes",
      "Infections",
    ])
      tag(head, "th", h);
    const body = tag(sheet, "tbody");
    for (const x of tableRows)
      x.entries.forEach(({ s, i, r }, j) => {
        const row = tag(body, "tr");
        if (j === 0) {
          const h = tag(row, "th");
          h.rowSpan = x.entries.length;
          button(h, x, "rp-group").textContent = x.name;
        }
        tag(row, "td", s.virus, keys[i]);
        for (const field of [
          num(r?.value),
          ci(r) || "—",
          num(r?.events),
          num(r?.infections),
        ])
          tag(row, "td", field);
      });
  }
  function display() {
    const { by, metric } = state;
    const holder = $("plot");
    holder.replaceChildren();
    tableRows = breakdown();
    const points = tableRows.flatMap((x) =>
      x.entries.map((e) => e.r).filter(Boolean),
    );
    const axis = axes(points);
    $("chart-title").textContent =
      measures[metric] + " by " + groups[by].toLowerCase();
    const fixed = dimensions
      .filter((k) => k !== by)
      .map(
        (k) =>
          (k === "age" && state.age !== "All" ? "Age " : "") + val(k, state[k]),
      );
    const shown = unique(
      tableRows.flatMap((x) => x.entries.filter((e) => e.r).map((e) => e.i)),
    );
    const intro = shown.length === 1 ? names[shown[0]] + " only. " : "";
    const warnings = [];
    if (
      by === "age" &&
      state.flu === nl &&
      state.health === "All" &&
      shown.includes(1)
    )
      warnings.push(
        "Dutch flu age bands are approximations using model weights.",
      );
    if (
      by === "age" &&
      shown.length === 2 &&
      tableRows.some((x) => x.entries.some((e) => !e.r))
    )
      warnings.push(
        "Age bands can overlap across studies. Only identical labels share a row.",
      );
    if (by === "period" && state.covid.startsWith("dk-covid-"))
      warnings.push("The Danish definition of comorbidity changed in 2022.");
    if (by === "period" && state.flu.startsWith("hk-h3n2") && shown.includes(1))
      warnings.push("Flu dates span overlapping blood collection rounds.");
    if (
      state.metric === "death" &&
      state.covid === "qatar-2020" &&
      by === "age"
    )
      warnings.push("The model rounded deaths below age 20 to zero.");
    if (
      state.metric === "icu" &&
      state.flu.startsWith("eng-flu") &&
      shown.includes(1)
    )
      warnings.push("The flu series includes high-dependency care.");
    if (
      state.metric === "death" &&
      state.covid.startsWith("nl-covid-") &&
      shown.includes(0)
    )
      warnings.push("COVID-19 uses excess deaths from all causes.");
    const hint =
      state.format === "table"
        ? "Select a group to inspect the source."
        : (axis.log ? "Equal distances represent equal ratios. " : "") +
          (points.some((r) => r.lo != null)
            ? "Lines show reported uncertainty where available. "
            : "") +
          "Select a row for details.";
    $("explanation").textContent =
      intro +
      "Estimates " +
      unit +
      " · " +
      fixed.join(" · ") +
      ". " +
      [...warnings, hint].join(" ");
    if (!points.length) {
      $("explanation").textContent =
        "No " +
        groups[by].toLowerCase() +
        " breakdown for these filters and this outcome. The cards above show any available totals.";
      const box = tag(holder, "div", null, "rp-empty");
      tag(box, "strong", "Explore groups with published estimates");
      const links = tag(box, "div", null, "rp-links");
      for (const [k, l] of [
        ["sex", "Adults by sex"],
        ["risk", "COVID-19 by comorbidity"],
        ["fluRisk", "Flu by medical risk"],
        ["icu", "ICU & HDU by period"],
        ["nl", "Dutch age groups"],
      ])
        tag(links, "button", l + " →").onclick = () => pick(k);
    } else if (state.format === "table") table();
    else plot(axis);
  }
  function download() {
    const keys = [
      "age",
      "sex",
      "health",
      "outcome",
      "value",
      "lo",
      "hi",
      "kind",
      "events",
      "infections",
      "detail",
    ];
    const out = [
      [
        "view",
        "id",
        "virus",
        "country",
        "period",
        ...keys,
        "unit",
        "definition",
        "method",
        "note",
        "source",
        "url",
        "dataUrl",
        "status",
      ],
    ];
    function add(view, s, m, group, r) {
      const item = r || { ...group, outcome: m };
      out.push([
        view,
        s.id,
        s.virus,
        s.country,
        s.period,
        ...keys.map((k) => item[k]),
        unit,
        s.definitions[m],
        s.method,
        s.note,
        s.source,
        s.url,
        s.dataUrl,
        r ? "Available" : "Unavailable",
      ]);
    }
    for (const s of studies)
      for (const m of Object.keys(measures))
        add("selection", s, m, state, find(s, state, m));
    for (const x of tableRows)
      for (const { s, r } of x.entries)
        add(state.by, s, state.metric, { ...state, ...x.patch }, r);
    const body = out
      .map((row) =>
        row
          .map((v) => '"' + String(v ?? "").replaceAll('"', '""') + '"')
          .join(","),
      )
      .join("\r\n");
    const url = URL.createObjectURL(
      new Blob(["\uFEFF" + body], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "infection-risks.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }
  function render() {
    controls();
    summary();
    display();
    describe();
    history.replaceState(null, "", "#" + new URLSearchParams(state));
  }
  function change(patch) {
    restore({ ...state, ...patch });
  }
  async function load() {
    const response = await fetch("rates.json?v=" + root.dataset.version, {
      credentials: "omit",
    });
    if (!response.ok) throw Error("Missing infection data");
    catalog = await response.json();
    both.forEach((k, i) => {
      const select = $(k);
      for (const s of catalog
        .filter((s) => s.virus === names[i])
        .sort((a, b) => short(a).localeCompare(short(b)) || order(a, b)))
        select.add(new Option(studyName(s), s.id));
      select.onchange = () => chooseStudy(k, select.value);
    });
    for (const k of [...dimensions, "metric"])
      $(k).onchange = () => {
        const patch = { [k]: $(k).value };
        if (k !== "metric") {
          const profile = { ...state, ...patch };
          const supported = studies.flatMap((d) =>
            d.rows.filter((r) => sameGroup(profile, r)),
          );
          if (
            supported.length &&
            !supported.some((r) => r.outcome === state.metric)
          )
            patch.metric = supported[0].outcome;
          if (k === "sex" && patch.sex !== "All") patch.by = "sex";
          if (k === "health" && patch.health !== "All") patch.by = "health";
        }
        change(patch);
      };
    for (const b of list("[data-example]"))
      b.onclick = () => pick(b.dataset.example);
    for (const b of list("[data-group]"))
      b.onclick = () => change({ by: b.dataset.group });
    for (const b of list("[data-format]"))
      b.onclick = () => change({ format: b.dataset.format });
    $("download").onclick = download;
    $("reset").onclick = () => pick("nl");
    const read = () =>
      restore(Object.fromEntries(new URLSearchParams(location.hash.slice(1))));
    window.addEventListener("hashchange", read);
    read();
    $("ready").hidden = false;
    $("loading").hidden = true;
  }
  load().catch((error) => {
    $("loading").textContent =
      "Could not load the estimates. Reload the page or download the source tables below.";
    console.error(error);
  });
})();
