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
const labels = {
  pending: "Awaiting moderation",
  declined: "Declined",
  published: "Open for review",
  corrected: "Finding corrected",
  unresolved: "Unresolved",
  upheld: "Finding stands",
};
const types = {
  data: "Data or calculation",
  method: "Method",
  source: "Source",
  interpretation: "Interpretation",
  other: "Other evidence",
};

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

async function api(search = "", options = {}) {
  const response = await fetch(base + "challenges.php" + search, {
    ...options,
    credentials: "omit",
    cache: "no-store",
  });
  let entry;
  try {
    entry = await response.json();
  } catch {
    throw new Error(
      "Review is temporarily unavailable. Please try again later.",
    );
  }
  if (!response.ok)
    throw new Error(
      entry.error || "Could not complete the request. Please try again.",
    );
  return entry;
}
function add(parent, tag, text, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  parent.append(node);
  return node;
}
function date(iso) {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}
function details(box, item) {
  add(box, "strong", labels[item.status] || "Submitted", "status");
  add(box, "small", "Updated " + date(item.updated));
  if (item.response) {
    add(box, "h3", "Reviewer response");
    add(box, "p", item.response);
  }
}

async function discussion() {
  const host = el("public"),
    id = host.dataset.finding;
  try {
    const { items } = await api(id ? "?finding=" + encodeURIComponent(id) : "");
    if (!items.length) {
      host.textContent = "No published challenges yet.";
      return;
    }
    const titles = await (await fetch(base + "titles.json")).json();
    host.replaceChildren();
    for (const item of items) {
      const box = add(host, "article", "", "challenge");
      if (!id && Object.hasOwn(titles, item.finding)) {
        const { title, section } = titles[item.finding];
        const link = add(box, "a", title + " →");
        link.href =
          base + section + "/" + encodeURIComponent(item.finding) + "/";
      }
      add(box, "h3", types[item.type] + " · " + date(item.submitted));
      add(box, "p", item.argument);
      const url = new URL(item.evidence);
      if (url.protocol === "https:" && !url.username && !url.password) {
        const link = add(box, "a", "Evidence at " + url.hostname + " ↗");
        link.href = url.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer nofollow ugc";
      }
      add(box, "h3", "Proposed change");
      add(box, "p", item.correction);
      details(box, item);
    }
  } catch {
    host.textContent =
      "Unable to load public challenges. Please try again later.";
  }
}
if (el("public")) discussion();

if (el("submit")) {
  const form = el("submit"),
    submit = form.querySelector("[type=submit]");
  function update() {
    const choice = el("finding").selectedOptions[0];
    const link = el("selected");
    link.hidden = !choice?.value;
    if (choice?.value)
      link.href =
        base +
        (choice.parentElement.label === "Reports"
          ? "reports/"
          : "statements/") +
        encodeURIComponent(choice.value) +
        "/";
  }
  if (query.has("finding")) el("finding").value = query.get("finding");
  update();
  el("finding").addEventListener("change", update);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (submit.disabled) return;
    submit.disabled = true;
    submit.textContent = "Submitting…";
    el("error").textContent = "";
    try {
      const r = await api("", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
      });
      if (!/^[a-f0-9]{32}$/.test(r.id))
        throw new Error("Unable to confirm submission. Please try again.");
      form.hidden = true;
      el("confirmation").hidden = false;
      el("code").value = r.id;
      el("follow").href = base + "review/#" + r.id;
      el("receiptHelp").textContent =
        (labels[r.status] || "Received") +
        ". You can check the reviewer’s response with this receipt. Keep it somewhere safe.";
      el("confirmation").focus();
      window.scrollTo({ top: 0, behavior: "instant" });
    } catch (err) {
      el("error").textContent = err.message;
      submit.disabled = false;
      submit.textContent = "Submit for review →";
    }
  });
  submit.disabled = false;
}
if (el("lookup")) {
  const form = el("lookup"),
    box = el("status");
  async function check(e) {
    e?.preventDefault();
    const id = el("receipt").value.trim();
    if (!/^[a-f0-9]{32}$/.test(id)) return;
    box.textContent = "Checking…";
    try {
      const r = await api("", { headers: { "X-Review-Receipt": id } });
      if (r.id !== id) throw new Error("Unable to retrieve status.");
      box.replaceChildren();
      details(box, r);
    } catch (err) {
      box.textContent = err.message;
    }
  }
  form.addEventListener("submit", check);
  if (/^#[a-f0-9]{32}$/.test(location.hash)) {
    el("receipt").value = location.hash.slice(1);
    history.replaceState(null, "", location.pathname + "#track");
    el("track").scrollIntoView();
    check();
  }
}
