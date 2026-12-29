"use strict";
(() => {
  const by = (id) => document.getElementById("sn-" + id);
  const rows = [...document.querySelectorAll(".sn-row")];
  const scenarios = [...document.querySelectorAll("[data-scenario]")];
  const controls = ["seed", "group", "find", "scope", "status"];
  const query = new URLSearchParams(location.search);
  let expand = query.get("files") === "all";
  function show() {
    const seed = by("seed").selectedOptions[0];
    by("other").textContent = "Seed " + seed.value;
    by("equal").textContent = seed.dataset.count + " / 191";
    document
      .querySelector("#replay .blue rect:last-child")
      .setAttribute("width", (Number(seed.dataset.count) * 1000) / 191);
    for (const panel of scenarios)
      panel.hidden = panel.dataset.scenario !== by("group").value;
    const search = by("find").value.toLowerCase().trim();
    const scope = by("scope").value,
      status = by("status").value;
    let count = 0;
    for (const row of rows) {
      const keep =
        (!scope || row.dataset.scope === scope) &&
        (!status || row.dataset.state === status) &&
        row.textContent.toLowerCase().includes(search);
      if (keep) count++;
      row.hidden = !keep || (!expand && count > 6);
    }
    const shown = expand ? count : Math.min(count, 6);
    by("total").textContent = count
      ? "Showing " + shown + " of " + count + " file" + (count === 1 ? "" : "s")
      : "No matching files";
    by("more").hidden = count <= 6;
    by("more").textContent = expand
      ? "Show fewer ↑"
      : "Show all " + count + " files ↓";
  }
  function update() {
    show();
    const url = new URL(location.href);
    for (const key of controls) {
      const val = by(key).value;
      if (
        val &&
        !(
          (key === "seed" && val === "65") ||
          (key === "group" && val === "all")
        )
      )
        url.searchParams.set(key, val);
      else url.searchParams.delete(key);
    }
    if (expand) url.searchParams.set("files", "all");
    else url.searchParams.delete("files");
    history.replaceState(null, "", url);
  }
  for (const key of controls) {
    const c = by(key),
      value = query.get(key);
    if (
      value &&
      (key === "find" || [...c.options].some((o) => o.value === value))
    )
      c.value = value;
    c.addEventListener("input", () => {
      if (!["group", "seed"].includes(key)) expand = false;
      update();
    });
  }
  by("more").addEventListener("click", () => {
    expand = !expand;
    update();
    if (!expand) by("total").scrollIntoView({ block: "center" });
  });
  by("reset").addEventListener("click", () => {
    for (const key of ["find", "scope", "status"]) by(key).value = "";
    expand = false;
    update();
  });
  by("print").addEventListener("click", () => window.print());
  show();
})();
