"use strict";
(() => {
  const el = (id) => document.getElementById("td-" + id);
  const links = [...document.querySelectorAll("[data-product]")];
  const panels = [...document.querySelectorAll("[data-findings]")];
  const fields = ["find", "brand", "area", "state"].map(el);
  let page = 0,
    rows,
    selected;
  const pageSize = 10;
  const fmt = (n) => (n == null ? "—" : n.toLocaleString("en-US"));
  function show(brand) {
    selected = links.some((a) => a.dataset.product === brand)
      ? brand
      : "Pfizer";
    for (const a of links)
      a.setAttribute("aria-current", String(a.dataset.product === selected));
    for (const p of panels) p.hidden = p.dataset.findings !== selected;
  }
  function load() {
    show(new URL(location.href).searchParams.get("product"));
  }
  load();
  window.addEventListener("popstate", load);
  el("print").onclick = () => window.print();
  for (const a of [...links, ...document.querySelectorAll("[data-jump]")]) {
    a.addEventListener("click", (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button !== 0)
        return;
      e.preventDefault();
      history.pushState(null, "", a.href);
      load();
      if (a.dataset.jump) document.getElementById("findings").scrollIntoView();
    });
  }
  function add(parent, tag, text = "", cls = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  }
  function row(r) {
    const detail = add(el("rows"), "details", "", "sn-row");
    detail.dataset.state = r.state;
    const summary = add(detail, "summary");
    const cell = add(summary, "span");
    add(cell, "b", [r.brand, r.trial, r.domain.toUpperCase()].join(" · "));
    add(cell, "small", [r.release, r.area, r.format.toUpperCase()].join(" · "));
    for (const [k, name] of [
      ["values", "Numbers"],
      ["windows", "32-row windows"],
    ]) {
      const col = add(summary, "span", fmt(r[k]));
      add(col, "small", name);
    }
    add(summary, "b", r.state, "sn-status");
    const box = add(detail, "div");
    if (r.title) add(box, "p", r.title);
    if (r.reason) add(box, "p", r.reason.trim());
    if (r.rows != null)
      add(
        box,
        "p",
        fmt(r.rows) +
          " rows · " +
          fmt(r.qualified_removed) +
          " qualified values excluded",
      );
    if (r.fields)
      add(
        box,
        "p",
        "Selected fields · " +
          r.fields +
          (r.groups ? " · Grouped by " + r.groups : ""),
      );
    if (r.checks != null)
      add(
        box,
        "p",
        fmt(r.prefixes) +
          " column starts · " +
          fmt(r.checks) +
          " comparisons · " +
          fmt(r.flags) +
          " flags",
      );
    if (r.formulas != null)
      add(
        box,
        "p",
        fmt(r.formulas) +
          " formula cells · " +
          fmt(r.random_formulas) +
          " direct random calls",
      );
    add(box, "p", r.member + " · " + fmt(r.bytes) + " bytes");
    add(
      box,
      "p",
      (r.id ? r.id + " · " : "") +
        (r.brand === "AstraZeneca" ? "Paper · " : "FDA file ID · ") +
        r.reference,
    );
    if (r.sha256) add(box, "small", "SHA-256 · " + r.sha256);
    const actions = add(box, "p", "", "sn-links");
    const permalink = add(actions, "a", "Link to this entry");
    permalink.href =
      "?" +
      new URLSearchParams({ product: r.brand, record: r.locator }) +
      "#files";
    const source = new URL(r.source);
    if (
      source.protocol === "https:" &&
      ["doi.org", "fdahhs.ent.box.com"].includes(source.hostname)
    ) {
      const a = add(
        actions,
        "a",
        r.brand === "AstraZeneca" ? "Study source ↗" : "FDA listing ↗",
      );
      a.href = source.href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
  }
  function render() {
    if (!rows) return;
    const [q, brand, area, state] = fields.map((f) => f.value.trim());
    const words = q.toLowerCase().split(/\s+/);
    const matches = rows.filter(
      (r) =>
        (!brand || r.brand === brand) &&
        (!area || r.area === area) &&
        (!state ||
          (state === "Reviewed" ? r.checks != null : r.state === state)) &&
        words.every((w) => r.text.includes(w)),
    );
    const start = page * pageSize;
    el("rows").replaceChildren();
    matches.slice(start, start + pageSize).forEach(row);
    el("total").textContent = matches.length
      ? start +
        1 +
        "–" +
        Math.min(start + pageSize, matches.length) +
        " of " +
        matches.length +
        " listings"
      : "No files match these filters.";
    el("prev").hidden = page === 0;
    el("next").hidden = start + pageSize >= matches.length;
  }
  for (const field of fields)
    field.addEventListener("input", () => {
      clearRecord();
      page = 0;
      render();
    });
  function clearRecord() {
    const url = new URL(location.href);
    if (url.searchParams.has("record")) {
      url.searchParams.delete("record");
      history.replaceState(null, "", url);
    }
  }
  function reset(brand = "", area = "", state = "") {
    clearRecord();
    fields.forEach((x) => (x.value = ""));
    el("brand").value = brand;
    el("area").value = area;
    el("state").value = state;
    page = 0;
    render();
  }
  el("reset").onclick = () => reset();
  el("pending").onclick = () => {
    reset("", "", "Unreviewed");
  };
  for (const a of document.querySelectorAll(".td a[data-area]"))
    a.onclick = () =>
      reset(
        a.dataset.maker || selected,
        a.dataset.area,
        a.dataset.maker ? "Reviewed" : "",
      );
  for (const [id, diff] of [
    ["prev", -1],
    ["next", 1],
  ])
    el(id).onclick = () => {
      page += diff;
      render();
      el("rows").querySelector("summary")?.focus({ preventScroll: true });
      el("total").scrollIntoView({ block: "start" });
    };
  fetch("coverage.json")
    .then((response) => {
      if (!response.ok) throw Error();
      return response.json();
    })
    .then((data) => {
      rows = data.map((r) => ({
        ...r,
        text: Object.values(r).join(" ").toLowerCase(),
      }));
      const locator = new URL(location.href).searchParams.get("record");
      const focus = rows.find((r) => r.locator === locator);
      if (focus) {
        el("find").value = focus.locator;
        el("brand").value = focus.brand;
      }
      render();
      if (focus) {
        const first = el("rows").querySelector("details");
        if (first) first.open = true;
      }
    })
    .catch(() => {
      el("total").textContent =
        "File index unavailable. Download the CSV to review all listings.";
    });
})();
