"use strict";
(() => {
  const id = (key) => document.getElementById("af-" + key);
  const list = id("list");
  const order = Array.from(list.children);
  const q = id("search"),
    topic = id("topic"),
    sort = id("sort");
  const labels = Array.from(document.querySelectorAll(".af-options button"));
  const text = (value) =>
    value
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  const data = order.map((row) => ({
    row,
    index: text(row.textContent),
    date: row.querySelector(".af-line>span").textContent.split(" · ")[0],
  }));
  let label = "";
  const visible = () => order.filter((row) => !row.hidden);
  function render() {
    const terms = text(q.value).split(/\s+/);
    const sorted = data.slice();
    if (sort.value !== "editorial")
      sorted.sort(
        (a, b) =>
          (Date.parse(a.date) - Date.parse(b.date)) *
          (sort.value === "old" ? 1 : -1),
      );
    labels.forEach((button) =>
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.label === label),
      ),
    );
    for (const { row, index } of sorted) {
      row.hidden =
        (label && row.dataset.verdict !== label) ||
        (topic.value && row.dataset.topic !== topic.value) ||
        !terms.every((word) => index.includes(word));
      list.append(row);
    }
    id("count").textContent =
      visible().length + " of " + order.length + " checks";
    document.querySelector(".af-none").hidden = visible().length > 0;
  }
  function reset() {
    q.value = topic.value = label = "";
    sort.value = "editorial";
    render();
  }
  function reveal() {
    const row = order.find((item) => "#" + item.id === location.hash);
    if (!row) return;
    if (row.hidden) reset();
    row.open = true;
    row.scrollIntoView({ block: "start" });
  }
  const filters = () => {
    history.replaceState(null, "", location.pathname);
    render();
  };
  topic.onchange = sort.onchange = q.oninput = filters;
  id("reset").onclick = () => {
    reset();
    filters();
  };
  labels.forEach(
    (b) =>
      (b.onclick = () => {
        label = b.dataset.label;
        filters();
      }),
  );
  document.querySelector(".af-tools").hidden = false;
  window.addEventListener("hashchange", reveal);
  document.querySelectorAll(".af a[href^='#']").forEach((a) =>
    a.addEventListener("click", () => {
      if (a.hash === location.hash) reveal();
    }),
  );
  let saved = [];
  window.addEventListener("beforeprint", () => {
    if (saved.length) return;
    saved = Array.from(document.querySelectorAll(".af details")).map((node) => [
      node,
      node.hidden,
      node.open,
    ]);
    for (const [node] of saved) {
      node.hidden = false;
      node.open = true;
    }
  });
  window.addEventListener("afterprint", () => {
    for (const [node, hidden, open] of saved) {
      node.hidden = hidden;
      node.open = open;
    }
    saved = [];
  });
  id("print").onclick = () => window.print();
  render();
  reveal();
})();
