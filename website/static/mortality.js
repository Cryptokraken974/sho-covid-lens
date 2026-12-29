"use strict";
(() => {
  const root = el("explorer"),
    $ = (k) => el("mx-" + k),
    all = (selector) => Array.from(root.querySelectorAll(selector));
  const sources = ["daily", "weekly", "trials"],
    defaults = {
      age: "All",
      sex: "All",
      product: "All three",
      period: "All",
      window: "0+",
      dose: "First",
      health: "All",
      prior: "All",
    };
  const dimensions = Object.keys(defaults);
  const sex = ["All", "Female", "Male"],
    scores = ["0", "1", "2", "3", "4", "5+"];
  const brands = ["All three", "Pfizer", "Moderna", "AstraZeneca"];
  const days = ["0+", "0", "1–6", "0–6", "7–13", "0–13", "14–27"];
  const half = ["All", "2021 H1", "2021 H2", "2022 H1", "2022 H2"];
  const doses = ["First", "Dose 1", "Dose 2", "Dose 3", "Dose 4"];
  const options = {
    daily: {
      age: [
        "All",
        "5–11",
        "12–17",
        "18–29",
        "30–39",
        "40–49",
        "50–59",
        "60–69",
        "70–79",
        "80+",
      ],
      sex,
      period: half,
      product: brands,
      dose: ["Latest", ...doses, "Dose 5+"],
      window: [...days, "28–89", "90–179", "180+"],
      health: ["Unavailable"],
      prior: ["Unavailable"],
    },
    weekly: {
      age: [
        "All",
        "7–16",
        "17–26",
        "27–36",
        "37–46",
        "47–56",
        "57–66",
        "67–76",
        "77–86",
        "87–101",
        "87–91",
        "92–96",
        "97–101",
      ],
      sex,
      period: [...half, "2023 H1", "2023 H2"],
      product: brands,
      dose: [...doses, "Dose 5"],
      window: ["0+", "0", "1", "2+"],
      health: scores,
      prior: ["Recorded positive"],
    },
    trials: {
      age: ["All", "12–17", "18–39", "40–59", "60–74", "75+"],
      sex,
      period: ["All", "2020", "2021"],
      product: ["Pfizer", "Moderna"],
      dose: doses.slice(0, 3),
      window: [...days, "28+"],
      health: ["All", "None recorded", "Risk recorded"],
      prior: ["All", "Baseline negative", "Baseline positive", "Unknown"],
    },
  };
  const hints = {
    daily:
      "The injection date counts as day 0. For health history or infection status, choose Prior infection or Placebo trials.",
    weekly:
      "Only people with a prior positive test. Week 0 can include days before the dose. The exact injection day is unknown.",
    trials:
      "Compare vaccine and placebo assignments from injection day. Baseline tests can miss earlier infections.",
  };
  const graphOptions = {
    window: "Time after vaccination",
    age: "Age in 2021",
    period: "Calendar period",
    dose: "Dose number",
  };
  const params = new URLSearchParams(location.hash.slice(1));
  const accept = (items, value) => (items.includes(value) ? value : items[0]);
  let source = accept(sources, params.get("source")),
    split = accept(Object.keys(graphOptions), params.get("by"));
  let format = accept(["plot", "table"], params.get("show")),
    data,
    request = 0,
    exportRows = [];
  const weekly = () => source === "weekly",
    trial = () => source === "trials";
  const values = () =>
    Object.fromEntries(dimensions.map((k) => [k, $(k).value]));
  const clock = () => (weekly() ? "week" : "day");
  const method = () => (trial() ? "trial" : $("method").value);
  const titles = () =>
    trial() ? ["Vaccine arm", "Placebo arm"] : ["Vaccinated", "Unvaccinated"];
  const cache = new Map();
  const whole = (n) => n.toLocaleString("en-US");
  const number = (x) =>
    x == null
      ? "—"
      : x === 0
        ? "0"
        : x < 0.01
          ? "<0.01"
          : x.toLocaleString("en-US", {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            });
  const sentenceNum = (x) => (x > 0 && x < 0.01 ? "less than 0.01" : number(x));
  function node(parent, name, text, cls) {
    const n = document.createElement(name);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    parent.append(n);
    return n;
  }
  function bar(parent, value, limit, group) {
    const ns = "http://www.w3.org/2000/svg";
    const graphic = document.createElementNS(ns, "svg"),
      rect = document.createElementNS(ns, "rect");
    graphic.setAttribute("aria-hidden", "true");
    graphic.setAttribute("class", "mx-bar group" + group);
    rect.setAttribute("width", (limit ? (100 * value) / limit : 0) + "%");
    rect.setAttribute("height", "100%");
    rect.setAttribute("rx", "3");
    graphic.append(rect);
    parent.append(graphic);
  }
  function label(k, v) {
    if (k === "window") {
      const t = weekly() ? "Week" : "Day";
      if (v === "0+") return t + " 0 onward";
      if (v === "0") return weekly() ? "Week 0 only" : "Day 0 only";
      return t + (v === "1" ? "" : "s") + " " + v;
    }
    if (k === "health" && weekly()) return "DCCI " + v;
    if (k === "age" && v === "All")
      return trial()
        ? $("product").value === "Moderna"
          ? "All ages · 18+"
          : "All ages · 12+"
        : weekly()
          ? "All ages · 7–101"
          : "All ages · 5+";
    if (k === "period" && v === "All")
      return trial() ? "2020–21" : weekly() ? "2021–23" : "2020–22";
    if (k === "dose")
      return { First: "From first dose", Latest: "Any dose" }[v] || v;
    if (v === "Unavailable") return "Not recorded";
    if (v === "All")
      return (
        { sex: "Both sexes", health: "All risk groups", prior: "All results" }[
          k
        ] || v
      );
    return v;
  }
  function setSource(next, input = {}) {
    source = next;
    for (const b of all("[data-cohort]"))
      b.setAttribute("aria-pressed", b.dataset.cohort === source);
    el("cohort-hint").textContent = hints[source];
    $("lead").textContent = trial()
      ? "Vaccine vs placebo assignment · blinded follow-up"
      : weekly()
        ? "Vaccinated vs unvaccinated · from the injection week"
        : "Vaccinated vs unvaccinated · day 0 included";
    for (const k of dimensions) {
      const list = options[source][k],
        select = $(k);
      select.replaceChildren(...list.map((v) => new Option(label(k, v), v)));
      select.disabled = list.length === 1;
      select.value = accept(list, input[k]);
    }
    $("method").hidden = trial();
    $("method").value = accept(["matched", "crude"], input.method);
    $("window").previousElementSibling.textContent = weekly()
      ? "Weeks after dose"
      : "Days after dose";
    refresh();
  }
  function key(s) {
    return source + (weekly() ? scores.indexOf(s.health) : "");
  }
  function prepare(raw) {
    const { columns, labels, rows } = raw,
      idx = new Map(),
      dims = columns.slice(0, labels.length);
    for (const row of rows) idx.set(row.slice(0, dims.length).join("/"), row);
    return (s) => {
      const row = idx.get(
        dims.map((k, i) => labels[i].indexOf(s[k])).join("/"),
      );
      if (!row) return null;
      return Object.fromEntries(
        columns.slice(dims.length).map((c, i) => [c, row[i + dims.length]]),
      );
    };
  }
  async function refresh() {
    const id = ++request,
      s = values(),
      dataset = key(s);
    root.querySelector("[data-copy]").disabled = true;
    $("age").options[0].textContent = label("age", "All");
    $("health-note").textContent = trial()
      ? (s.product === "Pfizer"
          ? "Pfizer uses a comorbidity flag and age-specific obesity screen."
          : "Moderna uses trial risk flags and BMI. Ages 18+ only.") +
        " A clear screen cannot rule out every condition."
      : weekly()
        ? "DCCI is a score from selected diagnoses. Zero can also reflect missing care records. Continuous follow-up is unverified."
        : "";
    if (!cache.has(dataset)) {
      $("display").hidden = true;
      $("status").hidden = false;
      $("status").textContent = "Loading comparisons…";
      try {
        const res = await fetch(dataset + ".json?v=" + root.dataset.version, {
          credentials: "omit",
        });
        if (!res.ok) throw Error();
        const table = prepare(await res.json());
        cache.set(dataset, table);
      } catch {
        if (id === request) {
          $("status").textContent = "The comparison could not be loaded. ";
          node($("status"), "button", "Try again").onclick = refresh;
        }
        return;
      }
    }
    if (id !== request) return;
    data = cache.get(dataset);
    root.querySelector("[data-copy]").disabled = false;
    $("status").hidden = true;
    $("display").hidden = false;
    render();
  }
  // Exact conditional Poisson interval for the two small trial counts.
  function exact(a, b, x, y) {
    const invert = (k, target) => {
      let l = 0,
        h = 1;
      for (let j = 0; j < 60; j++) {
        const p = (l + h) / 2;
        let cdf = 0,
          coef = 1;
        for (let i = 0; i <= k; i++) {
          cdf += coef * p ** i * (1 - p) ** (a + b - i);
          coef *= (a + b - i) / (i + 1);
        }
        if (cdf > target) l = p;
        else h = p;
      }
      const p = (l + h) / 2;
      return ((p / (1 - p)) * y) / x;
    };
    return [a ? invert(a - 1, 0.975) : 0, b ? invert(a, 0.025) : Infinity];
  }
  function estimate(s) {
    const raw = data(s);
    if (!raw || !(raw.vTime && raw.cTime)) return { raw };
    const {
      vDeaths: a,
      cDeaths: b,
      vTime: x,
      cTime: y,
      R,
      S,
      varianceTerm: z,
      weight: w,
    } = raw;
    const matched = method() === "matched";
    const factor = 365250 / (weekly() ? 7 : 1);
    const rates = (matched ? [R / w, S / w] : [a / x, b / y]).map(
      (v) => v * factor,
    );
    const ratio = rates[1] ? rates[0] / rates[1] : null;
    let ci = null;
    if (trial() && (a || b)) ci = exact(a, b, x, y);
    else if (!trial() && a >= 10 && b >= 10 && ratio > 0) {
      const error = Math.exp(
        1.95996398454 * Math.sqrt(matched ? z / (R * S) : 1 / a + 1 / b),
      );
      ci = [ratio / error, ratio * error];
    }
    return { raw, rates, ratio, ci };
  }
  const timeUnit = () => "person-" + clock() + "s";
  const interval = (ci) =>
    ci ? ci.map((x) => (x === Infinity ? "∞" : number(x))).join(" – ") : "";
  function main(s, v) {
    const { raw: r, rates, ratio, ci } = v,
      target = $("rates"),
      names = titles();
    target.replaceChildren();
    $("heading").textContent = label("window", s.window);
    $("strata").textContent = [
      s.product,
      label("dose", s.dose),
      label("age", s.age),
      label("sex", s.sex),
      label("period", s.period),
      ...(trial()
        ? [s.health, s.prior]
        : weekly()
          ? [label("health", s.health)]
          : []),
    ].join(" · ");
    $("warning").textContent = trial()
      ? "Rates compare trial assignments. Some Moderna participants received outside vaccines."
      : weekly()
        ? "These rates assume follow-up. Continuous residence and observation cannot be verified, so the gap cannot establish cause."
        : "Illness can delay vaccination. We cannot tell which event came first on the same day. These rates cannot establish cause.";
    if (!rates) {
      node(
        target,
        "strong",
        r ? "No shared observation time" : "No published comparison",
        "mx-missing",
      );
      $("summary").textContent = r
        ? "The two groups have no comparable time for these filters. Try a wider age group or period."
        : (trial()
            ? "The combination is unavailable or has fewer than 100 people per arm."
            : "This selection is unavailable or below 100 vaccinated person-" +
              clock() +
              "s.") + " Try a wider age group or period.";
      return;
    }
    node(target, "p", "Deaths per 1,000 person-years", "mx-unit");
    rates.forEach((value, i) => {
      const p = node(target, "div", null, "mx-line");
      const heading = node(p, "div", null, "flex between");
      node(heading, "b", names[i]);
      node(heading, "strong", number(value));
      bar(p, value, Math.max(...rates), i);
      const n = i ? r.cDeaths : r.vDeaths;
      node(
        p,
        "small",
        whole(n) +
          (n === 1 ? " death" : " deaths") +
          " · " +
          whole(i ? r.cTime : r.vTime) +
          " " +
          timeUnit() +
          (trial() ? " · " + whole(i ? r.cN : r.vN) + " people" : ""),
      );
    });
    const rr = node(target, "div", null, "mx-rr");
    node(rr, "span", "Rate ratio");
    node(rr, "strong", number(ratio));
    node(rr, "span", ci ? "95% CI  " + interval(ci) : "95% CI unavailable");
    $("summary").textContent =
      ratio == null
        ? !r.vDeaths
          ? "Neither group recorded a death. A rate ratio cannot be estimated."
          : "No deaths were recorded in the comparison group, so the ratio is undefined."
        : !r.vDeaths
          ? "No deaths were recorded in the " +
            names[0].toLowerCase() +
            " group. Risk remains uncertain."
          : "The " +
            (method() === "matched" ? "matched " : "observed ") +
            "rate for " +
            (trial() ? "the vaccine arm" : "vaccinated time") +
            " was " +
            sentenceNum(ratio) +
            " times the rate for " +
            (trial() ? "the placebo arm." : "unvaccinated time.");
  }
  function rows(s, selected) {
    for (const b of all("[data-split]"))
      b.setAttribute("aria-pressed", b.dataset.split === split);
    for (const b of all("[data-mx-format]"))
      b.setAttribute("aria-pressed", b.dataset.mxFormat === format);
    const cat =
      split === "age" && trial() ? "Age at entry" : graphOptions[split];
    $("title").textContent = cat;
    const desc = {
      window:
        "Each pair compares rates on matching calendar " +
        clock() +
        "s, grouped by time since the dose.",
      age: "Each pair compares mortality within one age group.",
      period: "Each pair compares mortality during the same calendar period.",
      dose: trial()
        ? "Each pair starts at the corresponding study injection in both arms."
        : "Each pair compares time at one dose number with time still unvaccinated.",
    };
    if (trial())
      desc.window =
        "Each pair compares the two arms over the same days since their study injections.";
    if (weekly()) desc.age += " Ages 87–101 are shown in three bands.";
    $("caption").textContent = desc[split];
    const legend = $("legend");
    legend.replaceChildren();
    node(
      legend,
      "strong",
      { trial: "Deaths", matched: "Matched deaths", crude: "Crude deaths" }[
        method()
      ] + " per 1,000 person-years",
    );
    const names = titles();
    names.forEach((v, i) => node(legend, "span", v, "mx-key group" + i));
    const list = options[source][split].filter(
      (v) =>
        !["All", "First", "Latest", "0+", "0–6", "0–13"].includes(v) &&
        !(weekly() && v === "87–101") &&
        !(trial() && s.product === "Moderna" && v === "12–17"),
    );
    const pairs = list.map((v) => {
      const filters = { ...s, [split]: v };
      return { filters, value: estimate(filters), v };
    });
    const limit = Math.max(0, ...pairs.flatMap((p) => p.value.rates || []));
    const block = $("rows");
    block.replaceChildren();
    exportRows = [
      { filters: s, value: selected, which: "Selection" },
      ...pairs.map((p) => ({ ...p, which: cat })),
    ];
    $("csv").disabled = !exportRows.some((p) => p.value.rates);
    let t;
    if (format === "table") {
      const area = node(block, "div", null, "table-scroll");
      area.tabIndex = 0;
      const table = node(area, "table");
      const head = node(node(table, "thead"), "tr");
      [cat, ...names, "Ratio", "95% CI"].forEach(
        (name) => (node(head, "th", name).scope = "col"),
      );
      t = node(table, "tbody");
    }
    const tip = weekly() ? "week" : "day";
    const fallback =
      split === "dose" && source === "daily" ? "Latest" : defaults[split];
    $("all").textContent = {
      window: "All " + tip + "s from 0",
      period: "All periods",
      age: "All ages",
      dose: source === "daily" ? "Any dose" : "From first dose",
    }[split];
    $("all").onclick = () => choose(fallback);
    function choose(v) {
      $(split).value = v;
      render();
      const b = all("[data-piece]").find((btn) => btn.dataset.piece === v);
      if (b) b.focus({ preventScroll: true });
      if (innerWidth < 850)
        root.querySelector(".mx-main").scrollIntoView({ block: "start" });
    }
    for (const { v, value } of pairs) {
      const { rates, ratio, ci } = value,
        selected = s[split] === v;
      const title =
        split === "window"
          ? (weekly() ? "Wk " : v === "0" ? "Day " : "Days ") + v
          : v;
      const button = node(
        t ? node(node(t, "tr"), "th") : block,
        "button",
        null,
        "mx-pair",
      );
      button.dataset.piece = v;
      button.setAttribute("aria-pressed", selected);
      button.onclick = () => choose(selected ? fallback : v);
      node(button, "span", title, "mx-name");
      if (t) {
        for (const str of [
          number(rates?.[0]),
          number(rates?.[1]),
          number(ratio),
          interval(ci) || "—",
        ])
          node(button.closest("tr"), "td", str);
      } else if (!rates) {
        node(
          button,
          "small",
          value.raw ? "No overlap" : "Unavailable",
          "mx-blank",
        );
      } else {
        const bars = node(button, "span", null, "mx-bars");
        const nums = node(button, "span", null, "mx-nums");
        rates.forEach((rate, i) => {
          bar(bars, rate, limit, i);
          node(nums, "span", number(rate), "group" + i);
        });
      }
      button.setAttribute(
        "aria-label",
        title +
          " · " +
          (rates
            ? names[0] +
              " " +
              number(rates[0]) +
              ", " +
              names[1] +
              " " +
              number(rates[1])
            : "Unavailable"),
      );
    }
    if (pairs.some((p) => !p.value.rates))
      node(
        block,
        "p",
        "Unavailable rows lack enough comparable data. A dash never means zero deaths.",
        "mx-gap",
      );
  }
  function notes(s, v) {
    const src = $("source");
    src.href = trial()
      ? "https://github.com/Cryptokraken974/sho-covid-lens/blob/main/research/docs/EXPLORER_TRIALS.md"
      : weekly()
        ? "https://www.nzip.cz/data/2135-covid-19-prehled-populace"
        : "https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data";
    src.textContent =
      (trial()
        ? "Trial sources"
        : weekly()
          ? "Czech register"
          : "Dated Czech records") + " ↗";
    let rule =
      s.dose === "First"
        ? "Time starts at the first injection and stays with that product through later doses."
        : s.dose === "Latest"
          ? "Each dose resets day zero and updates the vaccine brand."
          : "Counting starts with the selected dose and ends before the next one.";
    if (s.dose === "Dose 5+")
      rule = "Counting restarts at each dose from the fifth onward.";
    if (trial()) rule += " The product is the assigned vaccine in that trial.";
    const caution = trial()
      ? "Later doses select survivors who returned. The trial subgroups can be small."
      : "Health differences and incomplete records can shift these rates. The comparison cannot show whether vaccination caused or prevented a death.";
    $("note").textContent = rule + " " + caution;
    const how = weekly()
      ? "First recorded infection, known test type and survival to entry at least four weeks later and in a later calendar year. Both groups must be undosed before entry. Matching uses calendar week, five-year birth band, sex, DCCI and 13-week blocks of first positivity. The working file contains 16,726 more rows than documented. The difference is unresolved."
      : trial()
        ? "The two arms include injected trial participants, grouped by assignment. Observation ends at death, exit or the blinded cutoff. Health screens differ by trial. We show exact conditional 95% intervals where possible."
        : "Observation runs from 27 December 2020 through 31 December 2022. Both groups share calendar day, birth year and sex. Health history, prior infection and continuous residence are unknown. Later doses include updated formulations.";
    let interpretation = trial()
      ? ""
      : " Undosed time ends before the first injection " +
        clock() +
        ". Age is the age reached in 2021. H1 includes the first half of each year and H2 the second." +
        (weekly()
          ? " Weeks follow their Monday."
          : " The first half of 2021 includes the last five days of 2020.") +
        " " +
        (method() === "matched"
          ? "Matched rates weight each shared group the same way on both sides, so the raw counts alone cannot reproduce them."
          : "Crude rates divide deaths by time in shared groups without adjusting for the mix of people.") +
        " Approximate 95% intervals require at least 10 deaths on each side.";
    $("methodology").textContent =
      how +
      interpretation +
      " Rates put different observation times on one scale. They are not annual probabilities. Comparison groups can recur across rows.";
    $("overlap").textContent =
      !trial() && v.raw
        ? whole(v.raw.vExcludedTime) +
          " vaccinated person-" +
          clock() +
          (v.raw.vExcludedTime === 1 ? "" : "s") +
          " and " +
          whole(v.raw.vExcludedDeaths) +
          (v.raw.vExcludedDeaths === 1 ? " death" : " deaths") +
          " had no unvaccinated comparison and were excluded from the rates."
        : "";
  }
  function render() {
    const s = values(),
      v = estimate(s);
    const share = new URLSearchParams({ source });
    for (const k of dimensions)
      if (options[source][k][0] !== s[k]) share.set(k, s[k]);
    if (split !== "window") share.set("by", split);
    if (format !== "plot") share.set("show", format);
    if (method() === "crude") share.set("method", "crude");
    history.replaceState(null, "", "#" + share);
    main(s, v);
    rows(s, v);
    notes(s, v);
  }
  $("csv").onclick = () => {
    const names = titles();
    const table = [
      [
        "Group",
        "Source",
        "Method",
        "Unit",
        "Time unit",
        ...dimensions,
        "Status",
        names[0] + " rate",
        names[1] + " rate",
        "Rate ratio",
        "Lower 95%",
        "Upper 95%",
        ...["Deaths", "Time"].flatMap((k) => names.map((v) => v + " " + k)),
        ...(trial()
          ? ["Vaccine N", "Placebo N"]
          : [
              "Weighted vaccinated deaths",
              "Weighted unvaccinated deaths",
              "Variance term",
              "Shared weight",
              "Unmatched vaccinated time",
              "Unmatched vaccinated deaths",
            ]),
        "Source link",
        "Interpretation",
        "Method notes",
      ],
    ];
    for (const { filters, value, which } of exportRows) {
      const { raw: r, rates, ratio, ci } = value;
      table.push([
        which,
        source,
        method(),
        "Deaths per 1000 person-years",
        timeUnit(),
        ...dimensions.map((k) => filters[k]),
        rates ? "Available" : r ? "No overlap" : "Unavailable",
        rates?.[0],
        rates?.[1],
        ratio,
        ci?.[0],
        ci?.[1],
        r?.vDeaths,
        r?.cDeaths,
        r?.vTime,
        r?.cTime,
        ...(trial()
          ? [r?.vN, r?.cN]
          : [
              r?.R,
              r?.S,
              r?.varianceTerm,
              r?.weight,
              r?.vExcludedTime,
              r?.vExcludedDeaths,
            ]),
        $("source").href,
        $("warning").textContent,
        $("methodology").textContent,
      ]);
    }
    const csv = table
      .map((row) =>
        row
          .map((cell) =>
            cell == null
              ? ""
              : typeof cell === "number"
                ? String(cell)
                : '"' + String(cell).replaceAll('"', '""') + '"',
          )
          .join(","),
      )
      .join("\r\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }),
    );
    link.download = "mortality-" + source + "-" + split + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
  };
  all("[data-cohort]").forEach(
    (b) =>
      (b.onclick = () => {
        if (source === b.dataset.cohort) return;
        const s = values();
        setSource(b.dataset.cohort, { product: s.product, sex: s.sex });
      }),
  );
  $("see").onclick = () =>
    root.querySelector(".mx-main").scrollIntoView({ block: "start" });
  $("reset").onclick = () => {
    split = "window";
    format = "plot";
    setSource(source);
  };
  for (const k of dimensions) $(k).onchange = refresh;
  $("method").onchange = render;
  all("[data-split]").forEach(
    (b) =>
      (b.onclick = () => {
        split = b.dataset.split;
        render();
      }),
  );
  all("[data-mx-format]").forEach(
    (b) =>
      (b.onclick = () => {
        format = b.dataset.mxFormat;
        render();
      }),
  );
  window.addEventListener("hashchange", () => {
    const input = Object.fromEntries(
      new URLSearchParams(location.hash.slice(1)),
    );
    split = accept(Object.keys(graphOptions), input.by);
    format = accept(["plot", "table"], input.show);
    setSource(accept(sources, input.source), input);
  });
  setSource(source, Object.fromEntries(params));
})();
