"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const labels = {
    pending: "New",
    queued: "Queued",
    running: "Processing",
    review: "Review results",
    failed: "Needs attention",
    assessed: "Assessed",
    archived: "Archived",
  };
  const actions = {
    save: "Save privately",
    queue: "Send to analysis",
    archive: "Archive",
    cancel: "Cancel job",
    restore: "Restore",
    assess: "Publish citation",
  };
  const stageGroups = {
    all: "All papers",
    pending: "New",
    active: "In analysis",
    action: "To review",
    assessed: "Assessed",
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
  function loggedOut() {
    state = null;
    chosen = null;
    dirty = false;
    $("desk").hidden = $("logout").hidden = true;
    $("login").hidden = false;
    $("login").reset();
    $("rotate").reset();
    $("items").replaceChildren();
    $("record").hidden = true;
    for (const id of ["paperTitle", "reason", "url", "result", "history"])
      $(id).replaceChildren();
    for (const id of ["source", "title", "notes"]) $(id).value = "";
    $("url").removeAttribute("href");
  }
  async function request(action, extra = {}) {
    const res = await fetch("../papers.php", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ action, csrf: state?.csrf, ...extra }),
    });
    const body = await res.json();
    if (res.status === 401) loggedOut();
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
    return (
      filter === "all" ||
      filter === j.state ||
      (filter === "active" && ["queued", "running"].includes(j.state)) ||
      (filter === "action" && ["review", "failed"].includes(j.state))
    );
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
    checkboxes(
      "targets",
      {
        reports: "Reports",
        conclusions: "Conclusions",
        dashboards: "Dashboards",
      },
      j.targets,
    );
    const archived = j.state === "archived",
      active = stageMatch(j, "active");
    $("fields").disabled = archived || active;
    $("buttons").replaceChildren();
    const opts = archived
      ? ["restore"]
      : active
        ? ["cancel", "archive"]
        : [
            "queue",
            "save",
            ...(["review", "failed", "assessed"].includes(j.state) &&
            !j.conflict
              ? ["assess"]
              : []),
            "archive",
          ];
    for (const a of opts) {
      const b = create(
        "button",
        actions[a],
        a === "queue" ? "btn primary" : "btn outline",
      );
      b.dataset.action = a;
      b.onclick = () => run(() => change(a));
      $("buttons").append(b);
    }
    $("hint").textContent = archived
      ? "Hidden from the library. Restore to reconsider this submission."
      : active
        ? "Refresh to check progress. Cancelling discards the result. A running check may still finish locally."
        : j.public
          ? "This citation is public. Reprocessing or archiving will hide it."
          : "Only approved citations enter the library. Notes, screening results and submission text stay private. Report changes require a separate release.";
    $("history").replaceChildren(
      ...j.history.map((h) =>
        create(
          "p",
          fmt(h.at) + " · " + labels[h.state] + (h.note ? "\n" + h.note : ""),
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
      targets: checked("targets"),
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
    if (
      action === "queue" &&
      !confirm(
        "Send this reference to the research platform for screening? The current citation will stay private until you publish it.",
      )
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
    $("login").hidden = true;
    $("desk").hidden = $("logout").hidden = false;
    $("worker").textContent = state.heartbeat
      ? (Date.now() - Date.parse(state.heartbeat) < 600000
          ? "Processor online"
          : "Processor last seen") +
        " · " +
        fmt(state.heartbeat)
      : "Waiting for the first processor check-in";
    $("loadInfo").textContent = "Updated " + fmt(new Date());
    dirty = false;
    showList();
    showDetail();
  }
  for (const [key, label] of Object.entries({ ...stageGroups, ...labels }))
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
  $("login").onsubmit = (e) => {
    e.preventDefault();
    run(async () => {
      const password = $("password").value;
      $("login").reset();
      await request("login", { password });
      await refresh();
    });
  };
  $("logout").onclick = () =>
    run(async () => {
      if (okToLeave()) {
        await request("logout");
        loggedOut();
        location.reload();
      }
    });
  $("rotate").onsubmit = (e) => {
    e.preventDefault();
    run(async () => {
      if (!okToLeave()) return;
      if ($("new").value !== $("repeat").value)
        throw new Error("The new passwords differ.");
      await request("rotate", {
        current: $("old").value,
        password: $("new").value,
      });
      loggedOut();
      notice("Password updated. Sign in again.");
    });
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
    } catch (e) {
      if (!e.message.includes("Sign in to manage")) throw e;
    }
  });
})();
