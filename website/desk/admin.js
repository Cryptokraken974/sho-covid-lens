"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const labels = {
    pending: "New",
    assessed: "Assessed",
    archived: "Archived",
  };
  const actions = {
    save: "Save privately",
    archive: "Archive",
    restore: "Restore",
    assess: "Publish citation",
  };
  const stageGroups = { all: "All papers", ...labels };
  const historyLabels = {
    ...labels,
    queued: "Previously queued",
    running: "Previous screening",
    review: "Screening recorded",
    failed: "Screening incomplete",
  };
  let state,
    chosen = null,
    dirty = false,
    busy = false;
  const fmt = (t) =>
    new Date(t).toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    });
  const create = (tag, text, cls) => {
    const e = document.createElement(tag);
    e.textContent = text;
    if (cls) e.className = cls;
    return e;
  };
  function notice(text = "") {
    $("alert").hidden = !text;
    $("alert").textContent = text;
  }
  async function request(action, extra = {}) {
    const res = await fetch("/inbox", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Inbox-Request": "1" },
      credentials: "omit",
      redirect: "error",
      cache: "no-store",
      body: JSON.stringify({ action, ...extra }),
    });
    if (res.status === 403 || res.status === 401) {
      $("desk").hidden = true;
      $("connecting").hidden = false;
      $("connecting").textContent =
        "Reconnect with the authorized account and reload.";
      throw new Error("Identity could not be verified.");
    }
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || "Request failed.");
    return body;
  }
  async function run(fn) {
    if (busy) return;
    busy = true;
    notice();
    try {
      await fn();
    } catch (err) {
      notice(err.message);
    } finally {
      busy = false;
    }
  }
  const okToLeave = () => !dirty || confirm("Discard unsaved edits?");
  function stageMatch(j, filter) {
    return filter === "all" || filter === j.state;
  }
  function showList() {
    const q = $("search").value.toLowerCase().trim();
    const items = state.items.filter(
      (j) =>
        stageMatch(j, $("stage").value) &&
        [j.title, j.identifier, j.url, j.id, j.notes, j.reason]
          .join(" ")
          .toLowerCase()
          .includes(q),
    );
    $("items").replaceChildren();
    $("counts").replaceChildren();
    for (const [key, name] of Object.entries(stageGroups)) {
      const b = create("button", name);
      b.prepend(
        create("strong", state.items.filter((j) => stageMatch(j, key)).length),
      );
      b.setAttribute("aria-pressed", String($("stage").value === key));
      b.onclick = () => {
        if (okToLeave()) {
          $("stage").value = key;
          chosen = null;
          dirty = false;
          showList();
          showDetail();
        }
      };
      $("counts").append(b);
    }
    if (!items.includes(chosen) && !dirty) chosen = items[0] || null;
    for (const j of items) {
      const b = create("button", j.title, "item");
      b.append(create("small", labels[j.state] + " · " + fmt(j.updated)));
      b.setAttribute("aria-current", String(chosen === j));
      b.onclick = () => {
        if (chosen !== j && !okToLeave()) return;
        if (chosen !== j) {
          dirty = false;
          chosen = j;
          showList();
          showDetail();
        }
        if (innerWidth < 750) $("detail").scrollIntoView();
      };
      $("items").append(b);
    }
    if (!items.length)
      $("items").append(
        create(
          "p",
          state.items.length
            ? "No matching submissions."
            : "New submissions will appear here.",
          "muted",
        ),
      );
  }
  function checkboxes(where, options, selected) {
    $(where).replaceChildren();
    for (const [id, title] of Object.entries(options)) {
      const label = create("label", ""),
        c = create("input", "");
      c.type = "checkbox";
      c.value = id;
      c.checked = selected.includes(id);
      label.append(c, document.createTextNode(title));
      $(where).append(label);
    }
  }
  const checked = (where) =>
    [...$(where).querySelectorAll("input:checked")].map((e) => e.value);
  function reportCount() {
    const list = checked("reportList");
    $("reportCount").textContent =
      list.length === 1
        ? "Report · " + state.reports[list[0]]
        : list.length
          ? list.length + " linked reports"
          : "Choose related reports (optional)";
  }
  function showDetail() {
    $("record").hidden = !chosen;
    $("empty").hidden = !!chosen;
    if (!chosen) return;
    const j = chosen;
    $("status").textContent = labels[j.state];
    $("date").textContent = "Received " + fmt(j.created);
    $("paperTitle").textContent = j.title;
    $("url").textContent = j.url + " ↗";
    $("url").href = j.url;
    $("reason").textContent = j.reason || "No relevance note supplied.";
    $("analysis").hidden = !j.result;
    $("result").textContent = j.result;
    $("conflict").hidden = !j.conflict;
    $("title").value = j.title;
    $("source").value = j.identifier || j.url;
    $("notes").value = j.notes;
    $("edit").open = false;
    $("reports").open = false;
    checkboxes("reportList", state.reports, j.reports);
    reportCount();
    const archived = j.state === "archived";
    $("fields").disabled = archived;
    $("buttons").replaceChildren();
    const opts = archived
      ? ["restore"]
      : ["save", ...(j.conflict ? [] : ["assess"]), "archive"];
    for (const a of opts) {
      const b = create(
        "button",
        actions[a],
        a === "save" ? "btn primary" : "btn outline",
      );
      b.dataset.action = a;
      b.onclick = () => run(() => change(a));
      $("buttons").append(b);
    }
    $("hint").textContent = archived
      ? "Hidden from the library. Restore to reconsider this submission."
      : j.public
        ? "This citation is public. Archive it to hide it from the library."
        : "Review the source manually. Notes and visitor comments stay private. Publishing a citation leaves the reports unchanged.";
    $("history").replaceChildren(
      ...j.history.map((h) =>
        create(
          "p",
          fmt(h.at) +
            " · " +
            historyLabels[h.state] +
            (h.note ? "\n" + h.note : ""),
        ),
      ),
    );
  }
  async function change(action) {
    const j = chosen;
    const body = {
      id: j.id,
      rev: j.rev,
      title: $("title").value.trim(),
      source: $("source").value.trim(),
      notes: $("notes").value.trim(),
      reports: checked("reportList"),
    };
    if (action === "assess") {
      if (!body.notes)
        throw new Error(
          "Write a private assessment before publishing the citation.",
        );
      if (
        !confirm(
          "Publish this title, source link and report associations in the public library? Verify that they contain no sensitive information. The scientific reports will stay unchanged.",
        )
      )
        return;
      body.confirm = true;
    }
    if (
      action === "archive" &&
      !confirm("Archive the submission and hide its public citation, if any?")
    )
      return;
    await request(action, body);
    dirty = false;
    $("stage").value = "all";
    $("search").value = "";
    await refresh();
    $("loadInfo").textContent = "Saved · " + labels[chosen.state];
  }
  async function refresh() {
    const id = chosen?.id;
    state = await request("list");
    chosen = state.items.find((i) => i.id === id) || null;
    $("connecting").hidden = true;
    $("desk").hidden = false;
    $("loadInfo").textContent = "Updated " + fmt(new Date());
    dirty = false;
    showList();
    showDetail();
  }
  for (const [key, label] of Object.entries(stageGroups))
    $("stage").add(new Option(label, key));
  $("search").oninput = () => {
    showList();
    if (!dirty) showDetail();
  };
  $("stage").onchange = () => {
    showList();
    if (!dirty) showDetail();
  };
  $("refresh").onclick = () =>
    run(async () => {
      if (okToLeave()) await refresh();
    });
  $("fields").oninput = () => {
    dirty = true;
    reportCount();
  };
  window.addEventListener("beforeunload", (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = true;
    }
  });
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) location.reload();
  });
  run(async () => {
    try {
      await refresh();
    } finally {
      if ($("desk").hidden)
        $("connecting").textContent = "Reload to reconnect to the inbox.";
    }
  });
})();
