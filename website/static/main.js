"use strict";
const base = "/covid19/";
const el = (id) => document.getElementById(id);
const query = new URLSearchParams(location.search);
const fold = (s) =>
  s
    .normalize("NFKC")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/’/g, "'");
if (el("filters")) {
  const f = el("filters"),
    matches = Array.from(document.querySelectorAll(".result"), (row) => [
      row,
      fold(row.textContent + " " + Object.values(row.dataset).join(" ")),
    ]);
  const count = el("count");
  for (const field of f.elements)
    if (field.name && query.has(field.name))
      field.value = query.get(field.name);
  function apply(save) {
    const values = Array.from(new FormData(f)).filter(([, v]) => v.trim());
    let n = 0;
    for (const [row, index] of matches) {
      const keep = values.every(([k, v]) =>
        k === "q"
          ? fold(v.trim())
              .split(/\s+/)
              .every((term) => index.includes(term))
          : v === row.dataset[k],
      );
      row.hidden = !keep;
      if (keep) n++;
    }
    count.hidden = values.length === 0;
    count.textContent = n
      ? n + " of " + matches.length + " " + count.dataset.noun
      : "No matches. Reset the filters or try another search.";
    if (save) {
      const url = new URL(location.href);
      url.search = new URLSearchParams(values);
      history.replaceState(null, "", url);
    }
  }
  f.addEventListener("input", () => apply(true));
  f.addEventListener("reset", () => setTimeout(() => apply(true)));
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    apply(true);
  });
  apply(false);
}

document.querySelectorAll("[data-copy]").forEach((b) =>
  b.addEventListener("click", async () => {
    const value = b.dataset.copy ? el(b.dataset.copy).value : location.href;
    const before = b.textContent;
    try {
      await navigator.clipboard.writeText(value);
      b.textContent = "Copied";
      setTimeout(() => (b.textContent = before), 1800);
    } catch {
      window.prompt("Copy this text", value);
    }
  }),
);
function add(parent, tag, text, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}
