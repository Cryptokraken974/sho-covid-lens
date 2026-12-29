(() => {
  const page = document.querySelector(".dy");
  const content = JSON.parse(document.getElementById("dy-data").textContent);
  const fields = Object.fromEntries(
    [...page.querySelectorAll("select")].map((s) => [s.name, s]),
  );
  const fmt = new Intl.NumberFormat("en-US");
  const get = (id) => document.getElementById("dy-" + id);
  const armNames = ["Pfizer", "Placebo"];
  const colors = ["#007566", "#495ba4"];
  const tag = (name, text, css) => {
    const node = document.createElement(name);
    if (text !== undefined) node.textContent = text;
    if (css) node.className = css;
    return node;
  };
  const percentage = (n, d) => (d ? ((n * 100) / d).toFixed(2) + "%" : "—");
  const label = (f) => f.selectedOptions[0].textContent;
  function bar(n, scale, color) {
    const vector = document.createElementNS(
      "http://www.w3.org/2000/svg",
      "svg",
    );
    vector.setAttribute("aria-hidden", "true");
    for (const [w, fill] of [
      [100, "#e8eef1"],
      [Math.max(0, Math.min(100, (n * 100) / scale)), color],
    ]) {
      const shape = document.createElementNS(vector.namespaceURI, "rect");
      shape.setAttribute("height", "100%");
      shape.setAttribute("width", w + "%");
      shape.setAttribute("rx", 3);
      shape.setAttribute("fill", fill);
      vector.append(shape);
    }
    return vector;
  }
  function chart(title, events, total, scale = 1) {
    const row = tag("div", undefined, "dy-pair");
    row.append(tag("strong", title));
    for (const [i, name] of armNames.entries()) {
      const n = events[i],
        d = total[i],
        item = tag("div", undefined, "dy-arm");
      item.append(
        tag("span", name),
        bar(d ? n / d : 0, scale, colors[i]),
        tag("small", fmt.format(n) + " / " + fmt.format(d)),
        tag("b", percentage(n, d)),
      );
      row.append(item);
    }
    return row;
  }
  function renderTrial() {
    const filters = {
      dose: Number(fields.dose.value),
      sex: fields.sex.value,
      age: fields.age.value,
    };
    function select(change = {}) {
      const match = { ...filters, ...change };
      return content.weeks.find(
        (r) =>
          r.dose === match.dose && r.age === match.age && r.sex === match.sex,
      );
    }
    const r = select(),
      v = r.outcomes[fields.outcome.value];
    const sum = (x) => x[0] + x[1];
    const add = (a, b) => a.map((n, i) => n + b[i]);
    const lead = tag("p");
    lead.append(
      tag(
        "strong",
        fmt.format(sum(r.negative)) +
          " negative weeks · " +
          fmt.format(sum(r.people)) +
          " people",
      ),
      document.createTextNode(
        " · " +
          fmt.format(sum(r.empty)) +
          " completely missed out of " +
          fmt.format(sum(r.n)) +
          " monitored weeks. Of those coded negative, " +
          sum(r.ae_in_negative) +
          " had a separate adverse event and " +
          sum(v.ae_in_negative) +
          " had a term matching the selected outcome.",
      ),
    );
    get("n").replaceChildren(lead);
    const groups = [];
    for (const key of ["dose", "sex", "age"]) {
      for (const opt of Array.from(fields[key].options).slice(1)) {
        const value = key === "dose" ? Number(opt.value) : opt.value;
        const t = select({ [key]: value });
        groups.push({
          name: (key === "age" ? "Age " : "") + opt.textContent,
          t,
          chosen: value === filters[key],
        });
      }
    }
    const scale = Math.max(
      0.01,
      ...groups.flatMap(({ t }) =>
        t.negative.map((n, i) => (t.n[i] ? n / t.n[i] : 0)),
      ),
    );
    const block = groups.map(({ name, t, chosen }) => {
      const plot = chart(name, t.negative, t.n, scale);
      if (chosen) plot.classList.add("dy-chosen");
      return plot;
    });
    get("groups").replaceChildren(...block);
    get("rate-title").textContent =
      label(fields.outcome) + " · " + label(fields.dose).toLowerCase();
    const pairs = [
      chart("Known diary data", v.yes, r.known),
      chart("Scheduled daily responses only", v.raw, r.known),
      chart(
        "If missing negatives were counted",
        v.yes,
        add(r.known, r.negative),
      ),
      chart("All 77 items completed", v.complete, r.complete),
    ];
    const tip = tag("p", undefined, "dy-note");
    tip.append(tag("b", "Extreme range with incomplete weeks"));
    for (const [i, arm] of armNames.entries()) {
      tip.append(
        tag(
          "span",
          arm +
            "   " +
            percentage(v.yes[i], r.n[i]) +
            " – " +
            percentage(v.yes[i] + v.incomplete_no[i], r.n[i]),
        ),
      );
    }
    tip.append(
      tag(
        "small",
        "From no extra reactions to one in every incomplete week without a recorded reaction. The bars above run from 0 to 100%.",
      ),
    );
    const heading = tag("h3", "Separate adverse-event reports");
    const text = tag(
      "p",
      "Any dated adverse event in a week coded negative. These reports come from a different log and are independent of the reaction selector.",
    );
    get("rates").replaceChildren(
      ...pairs,
      tip,
      heading,
      text,
      chart("Weeks with at least one event", r.ae_in_negative, r.negative),
    );
  }
  function renderHospital() {
    const stratum = content.hospital[Number(fields.population.value)];
    const rows = stratum.rows
      .filter((r) => r.dose === Number(fields.injection.value))
      .map((r) => [r.product, r]);
    rows.push(
      ["Positive test before vaccination", stratum.before],
      ["Positive test after vaccination", stratum.after],
    );
    const max = Math.max(1, ...rows.map(([, r]) => r.high || 0));
    const nodes = [];
    for (const [name, r] of rows) {
      const row = tag("div", undefined, "dy-hrow");
      row.append(
        tag("span", name),
        tag(
          "b",
          r.estimate === null
            ? "Unavailable"
            : r.estimate + " (" + r.low + "–" + r.high + ")",
        ),
      );
      if (r.estimate !== null)
        row.append(bar(r.estimate, max, r.product ? "#007566" : "#6c5597"));
      const value =
        r.irr === null
          ? "Rate ratio unavailable"
          : "Rate ratio " +
            r.irr.toFixed(2) +
            " (" +
            r.irr_low.toFixed(2) +
            "–" +
            r.irr_high.toFixed(2) +
            ")";
      row.append(
        tag(
          "small",
          value +
            " · " +
            (r.events === null ? "Count unavailable" : r.events + " events"),
        ),
      );
      nodes.push(row);
    }
    get("hospital").replaceChildren(...nodes);
  }
  function restore() {
    const params = new URLSearchParams(location.search);
    for (const [name, field] of Object.entries(fields)) {
      field.value = params.get(name) || field.options[0].value;
      if (field.selectedIndex < 0) field.selectedIndex = 0;
    }
    renderTrial();
    renderHospital();
  }
  function save() {
    const url = new URL(location.href);
    for (const [k, field] of Object.entries(fields)) {
      if (field.selectedIndex > 0) url.searchParams.set(k, field.value);
      else url.searchParams.delete(k);
    }
    history.pushState(null, "", url);
    restore();
  }
  for (const field of Object.values(fields))
    field.addEventListener("change", save);
  get("reset").addEventListener("click", () => {
    for (const f of ["age", "sex", "dose", "outcome"])
      fields[f].selectedIndex = 0;
    save();
  });
  get("print").addEventListener("click", () => window.print());
  window.addEventListener("popstate", restore);
  restore();
  page.classList.add("dy-active");
})();
