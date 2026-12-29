"use strict";
(() => {
  const links = Array.from(document.querySelectorAll("[data-dz-product]"));
  const panels = Array.from(document.querySelectorAll("[data-trial]"));
  const current = () => panels.find((p) => !p.hidden);
  function select(panel, group, windowName) {
    const pop = panel.querySelector("[data-pop]");
    if (!pop) return;
    const time = panel.querySelector("[data-follow]");
    const options = Array.from(panel.querySelectorAll(".dz-selection"));
    const valid = options.filter((r) => r.dataset.group === group);
    if (!valid.length) return select(panel, "all", windowName);
    pop.value = group;
    for (const opt of time.options)
      opt.disabled = !valid.some((r) => r.dataset.window === opt.value);
    const target =
      valid.find((r) => r.dataset.window === windowName) ||
      valid.find((r) => r.dataset.window === "blind") ||
      valid[0];
    time.value = target.dataset.window;
    panel.querySelector("[data-origin]").textContent =
      group === "itt" ? "From randomization" : "From first dose";
    options.forEach((row) => (row.hidden = row !== target));
    panel.querySelector("[data-chosen]").textContent =
      pop.selectedOptions[0].textContent;
  }
  const az = document.getElementById("dz-az");
  const expand = document.getElementById("dz-all");
  function azQuery(key) {
    const url = new URL(location.href);
    url.searchParams.set("table", key);
    history.pushState(null, "", url);
    load();
  }
  az.addEventListener("change", () => azQuery(az.value));
  expand.addEventListener("click", () =>
    azQuery(expand.getAttribute("aria-expanded") === "true" ? az.value : "all"),
  );
  function load() {
    const url = new URL(location.href);
    const product = url.searchParams.get("product");
    const table = url.searchParams.get("table") || "0";
    if (table !== "all") az.value = table;
    if (az.selectedIndex < 0) az.selectedIndex = 0;
    expand.setAttribute("aria-expanded", String(table === "all"));
    expand.textContent =
      table === "all" ? "Selected table only" : "Show all tables";
    for (const n of document.querySelectorAll("[data-az-index]"))
      n.hidden = table !== "all" && n.dataset.azIndex !== az.value;
    const trial = panels.find((p) => p.dataset.trial === product) || panels[0];
    panels.forEach((panel) => {
      panel.hidden = panel !== trial;
      if (panel !== trial) select(panel, "all", "blind");
    });
    links.forEach((a) =>
      a.setAttribute(
        "aria-current",
        String(a.dataset.dzProduct === trial.dataset.trial),
      ),
    );
    select(
      trial,
      url.searchParams.get("group") || "all",
      url.searchParams.get("window") || "blind",
    );
  }
  function change(panel, group, when) {
    select(panel, group, when);
    const url = new URL(location.href);
    url.search = "";
    url.searchParams.set("product", panel.dataset.trial);
    if (panel.querySelector("[data-pop]")) {
      url.searchParams.set("group", panel.querySelector("[data-pop]").value);
      url.searchParams.set(
        "window",
        panel.querySelector("[data-follow]").value,
      );
    }
    url.hash = "";
    history.pushState(null, "", url);
    load();
  }
  for (const a of links)
    a.addEventListener("click", (e) => {
      if (e.ctrlKey || e.shiftKey || e.altKey || e.metaKey || e.button !== 0)
        return;
      e.preventDefault();
      const curr = current();
      change(
        panels.find((p) => p.dataset.trial === a.dataset.dzProduct),
        curr.querySelector("[data-pop]")?.value || "all",
        curr.querySelector("[data-follow]")?.value || "blind",
      );
    });
  for (const panel of panels) {
    const pop = panel.querySelector("[data-pop]");
    if (!pop) continue;
    const time = panel.querySelector("[data-follow]");
    for (const input of [pop, time])
      input.addEventListener("change", () =>
        change(panel, pop.value, time.value),
      );
    panel
      .querySelector("[data-clear]")
      .addEventListener("click", () => change(panel, "all", "blind"));
  }
  document.getElementById("dz-print").onclick = () => window.print();
  window.addEventListener("popstate", load);
  load();
})();
