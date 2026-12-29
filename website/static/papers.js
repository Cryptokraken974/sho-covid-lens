"use strict";

(() => {
  const root = "/covid19/";
  const endpoint = root + "papers.php";
  const get = (name) => document.getElementById("paper-" + name);
  const search = get("search");
  const kind = get("kind");
  const year = get("year");
  const reportFilter = get("filter-report");
  const sort = get("sort");
  const form = get("form");
  const source = get("source");
  const title = get("title");
  const report = get("report");
  const send = get("send");
  const pageSize = 10;
  const stages = ["All", "Cited", "Assessed"];
  const clean = (s) =>
    String(s ?? "")
      .normalize("NFKD")
      .toLowerCase()
      .replace(/\p{M}/gu, "")
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  const byName = new Intl.Collator("en", { sensitivity: "base", numeric: true });

  let papers = [];
  let reports = new Map();
  let nonce = "";
  let stage = "All";
  let page = 1;
  let checked = null;
  let busy = false;
  let loaded = 0;
  let ready = false;

  function add(host, tag, text, cls = "") {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    host.append(node);
    return node;
  }

  function showText(node, text) {
    node.textContent = text;
    node.hidden = !text;
  }

  function publicUrl(value) {
    try {
      const url = new URL(value);
      if (url.protocol === "https:" && !url.username && !url.password) return url;
    } catch {
      /* Leave unrecognised values as plain text. */
    }
    return null;
  }

  function external(host, text, url) {
    const link = publicUrl(url);
    if (!link) return add(host, "span", text);
    const a = add(host, "a", text);
    a.href = link.href;
    a.target = "_blank";
    a.rel = "noopener noreferrer nofollow";
    return a;
  }

  function reportPath(id) {
    const path = ["flu", "mortality", "fauci", "synthetic", "trial-data", "trial-day-zero", "missing-assessments", "diary-audit", "pfizer-events", "heart-attacks", "mi-followup", "request-45"].includes(id)
      ? id
      : "reports/" + encodeURIComponent(id);
    return root + path + "/";
  }

  function renderPaper(host, paper) {
    const card = add(host, "article", "", "paper-result");
    card.dataset.stage = paper.stage;
    const mark = add(card, "span", "", "paper-icon");
    mark.append(get("document-icon").content.cloneNode(true));
    const content = add(card, "div", "", "paper-record");
    const badges = add(
      content,
      "div",
      [paper.kind, paper.year].filter(Boolean).join(" · "),
      "paper-badges",
    );
    add(badges, "span", paper.stage);
    external(add(content, "h3"), paper.title, paper.url);
    const refs = add(content, "p", "", "paper-reference");
    if (paper.doi) external(refs, "DOI " + paper.doi, "https://doi.org/" + paper.doi);
    if (paper.pmid)
      external(refs, "PMID " + paper.pmid, "https://pubmed.ncbi.nlm.nih.gov/" + paper.pmid + "/");
    if (paper.pmcid)
      external(
        refs,
        "Full text · " + paper.pmcid,
        "https://pmc.ncbi.nlm.nih.gov/articles/" + paper.pmcid + "/",
      );
    if (paper.trial) external(refs, paper.trial, "https://clinicaltrials.gov/study/" + paper.trial);
    if (!refs.childElementCount)
      refs.textContent = publicUrl(paper.url)?.hostname.replace(/^www\./, "") || "";
    const links = (paper.reports || []).filter((id) => reports.has(id));
    if (links.length) {
      const list = add(content, "div", "", "paper-links");
      add(list, "span", "Related");
      for (const id of links) {
        const a = add(list, "a", reports.get(id) + "\u00a0→");
        a.href = reportPath(id);
      }
    }
  }

  // Only public library controls belong in the address, never the submission form.
  function viewUrl() {
    const url = new URL(root + "papers/", location.origin);
    for (const [key, val] of [
      ["report", reportFilter.value],
      ["q", search.value.trim()],
      ["kind", kind.value],
      ["year", year.value],
      ["stage", stage === "All" ? "" : stage],
      ["sort", sort.value === "recent" ? "" : sort.value],
      ["page", page > 1 ? page : ""],
    ])
      if (val) url.searchParams.set(key, val);
    url.hash = "library";
    return url.href;
  }

  function readView() {
    const params = new URLSearchParams(location.search);
    for (const [key, control] of [
      ["report", reportFilter],
      ["kind", kind],
      ["year", year],
      ["sort", sort],
    ]) {
      control.value = params.get(key) || "";
      if (control.selectedIndex < 0) control.selectedIndex = 0;
    }
    search.value = (params.get("q") || "").slice(0, search.maxLength);
    stage = stages.find((s) => s.toLowerCase() === params.get("stage")?.toLowerCase()) || "All";
    const requestedPage = Number(params.get("page"));
    page = Number.isSafeInteger(requestedPage) ? requestedPage : 1;
    renderLibrary();
  }

  function renderLibrary() {
    const scope = reportFilter.value;
    const related = get("related");
    related.hidden = !scope;
    if (scope) {
      related.textContent = "Open " + reports.get(scope) + "\u00a0→";
      related.href = reportPath(scope);
    }
    get("all").setAttribute("aria-pressed", String(!scope));
    if (!checked && !busy && !source.value) report.value = scope;
    const terms = clean(search.value).split(" ").filter(Boolean);
    const candidates = papers.filter(
      ({ paper, index }) =>
        (!scope || paper.reports.includes(scope)) &&
        (!kind.value || paper.kind === kind.value) &&
        (!year.value || (paper.year || "unknown") === year.value) &&
        terms.every((term) => index.includes(term)),
    );
    for (const button of get("stages").children) {
      const value = button.dataset.stage;
      const count =
        value === "All"
          ? candidates.length
          : candidates.filter(({ paper }) => paper.stage === value).length;
      button.setAttribute("aria-pressed", String(value === stage));
      button.querySelector("span").textContent = count.toLocaleString("en");
    }
    const items = candidates.filter(({ paper }) => stage === "All" || paper.stage === stage);
    items.sort(({ paper: a }, { paper: b }) => {
      if (sort.value !== "title") {
        const y = Number(a.year) || 0,
          z = Number(b.year) || 0;
        if (!!y !== !!z) return y ? -1 : 1;
        if (y !== z) return sort.value === "oldest" ? y - z : z - y;
      }
      return byName.compare(a.title, b.title);
    });
    const pages = Math.ceil(items.length / pageSize);
    page = Math.max(1, Math.min(page, pages));
    const start = (page - 1) * pageSize;
    const end = Math.min(items.length, start + pageSize);
    get("count").textContent = items.length
      ? "Showing " +
        (start + 1) +
        "–" +
        end +
        " of " +
        items.length.toLocaleString("en") +
        (items.length === 1 ? " source" : " sources")
      : "No matching sources";
    get("reset").hidden =
      !search.value && !kind.value && !year.value && stage === "All" && sort.value === "recent";
    get("view-url").value = viewUrl();
    get("copy").hidden = false;
    const results = get("results");
    results.replaceChildren();
    for (const { paper } of items.slice(start, end)) renderPaper(results, paper);
    if (!items.length) {
      const empty = add(results, "div", "", "paper-empty");
      add(empty, "h3", "Can’t find a paper?");
      add(
        empty,
        "p",
        scope
          ? "Try the same search across all reports."
          : "Try an identifier or clear your filters.",
      );
      if (scope) {
        const button = add(empty, "button", "Search all sources", "btn outline");
        button.type = "button";
        button.onclick = () => get("all").click();
      }
      if (nonce) {
        const button = add(empty, "button", "Check a new paper", "btn outline");
        button.type = "button";
        button.onclick = () => {
          if (
            !busy &&
            !checked &&
            !source.value &&
            get("answer").hidden &&
            /^(?:https:\/\/|doi:|10\.\d{4,9}\/|pmid:|pmc\d|nct\d|\d{5,9}$)/i.test(
              search.value.trim(),
            )
          )
            source.value = search.value.trim().slice(0, 1024);
          const target = document.getElementById("submit");
          target.scrollIntoView({ block: "start" });
          if (!busy && !checked && get("answer").hidden) source.focus({ preventScroll: true });
        };
      }
    }
    get("paging").hidden = pages <= 1;
    const chooser = get("page");
    if (chooser.options.length !== pages) {
      chooser.replaceChildren();
      for (let i = 1; i <= pages; ++i) chooser.add(new Option(i + " of " + pages, i));
    }
    chooser.value = page;
    get("previous").disabled = page <= 1;
    get("next").disabled = page >= pages;
  }

  function updateView(nextPage) {
    page = nextPage;
    renderLibrary();
    history.replaceState(null, "", get("view-url").value);
  }

  function filter() {
    updateView(1);
  }

  function turn(nextPage) {
    updateView(nextPage);
    get("count").focus({ preventScroll: true });
    get("count").scrollIntoView({ block: "start" });
  }

  get("previous").onclick = () => turn(page - 1);
  get("next").onclick = () => turn(page + 1);
  get("page").onchange = () => turn(Number(get("page").value));
  get("all").onclick = () => {
    reportFilter.value = "";
    filter();
    search.focus();
  };
  get("reset").onclick = () => {
    search.value = kind.value = year.value = "";
    sort.value = "recent";
    stage = "All";
    filter();
    search.focus();
  };
  search.oninput = filter;
  for (const item of [kind, year, reportFilter, sort]) item.onchange = filter;
  window.addEventListener("popstate", () => {
    if (ready) readView();
  });
  // Keep the selected report and any unfinished submission when jumping from the header.
  document
    .querySelector('header a[href$="/papers/#submit"]')
    ?.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      location.hash = "submit";
      document.getElementById("submit").scrollIntoView();
    });

  for (const value of stages) {
    const button = add(get("stages"), "button", value + " ");
    button.type = "button";
    button.dataset.stage = value;
    add(button, "span");
    button.onclick = () => {
      stage = value;
      filter();
    };
  }

  function options(select, choices) {
    const original = select.value;
    select.replaceChildren(select.options[0]);
    for (const [value, text] of choices) select.add(new Option(text, value));
    if (Array.from(select.options).some((option) => option.value === original))
      select.value = original;
  }

  function showCatalogue(payload) {
    if (!Array.isArray(payload?.papers) || !payload.reports) throw new Error("Missing library");
    reports = new Map(Object.entries(payload.reports));
    papers = payload.papers.map((paper) => ({
      paper,
      index: clean(
        [
          paper.title,
          paper.year,
          paper.kind,
          paper.stage,
          paper.url,
          paper.doi && "DOI " + paper.doi,
          paper.pmid && "PMID " + paper.pmid,
          paper.pmcid,
          paper.trial,
          ...(paper.aliases || []),
        ]
          .filter(Boolean)
          .join(" "),
      ),
    }));
    get("total").textContent = papers.length.toLocaleString("en");
    const kinds = [...new Set(papers.map(({ paper }) => paper.kind).filter(Boolean))].sort(
      byName.compare,
    );
    options(
      kind,
      kinds.map((k) => [k, k]),
    );
    const allReports = [...reports.entries()].sort((a, b) => byName.compare(a[1], b[1]));
    const years = [...new Set(papers.map(({ paper }) => paper.year || "unknown"))].sort(
      (a, b) => (Number(b) || 0) - (Number(a) || 0),
    );
    options(
      year,
      years.map((y) => [y, y === "unknown" ? "Undated" : y]),
    );
    options(
      reportFilter,
      allReports.map(([id, name]) => [
        id,
        name + " · " + papers.filter(({ paper }) => paper.reports.includes(id)).length,
      ]),
    );
    options(report, allReports);
    ready = true;
    readView();
    if (location.hash === "#submit") document.getElementById("submit").scrollIntoView();
  }

  async function load() {
    get("retry").hidden = true;
    get("load-error").hidden = true;
    get("service").hidden = true;
    get("fields").disabled = true;
    nonce = "";
    try {
      const response = await fetch(endpoint, { cache: "no-store" });
      if (!response.ok) throw new Error();
      const payload = await response.json();
      if (!payload?.nonce) throw new Error();
      nonce = payload.nonce;
      showCatalogue(payload);
      loaded = performance.now();
      get("fields").disabled = false;
    } catch {
      nonce = "";
      try {
        const response = await fetch(root + "catalogue.json", { cache: "no-store" });
        if (!response.ok) throw new Error();
        showCatalogue(await response.json());
        showText(
          get("load-error"),
          "Showing the last published library. Recent entries may be missing.",
        );
      } catch {
        get("count").textContent = "Library unavailable";
        showText(get("load-error"), "The paper library could not be loaded.");
      }
      showText(get("service"), "Submissions are temporarily unavailable. Please try again later.");
      get("retry").hidden = false;
    }
  }
  get("retry").onclick = load;

  function setStep(info) {
    checked = info;
    get("start").hidden = !!checked;
    source.disabled = !!checked;
    get("verified").hidden = !checked;
    get("source-label").textContent = checked?.source || "";
    get("details").hidden = !checked;
    for (const element of get("details").querySelectorAll("input,textarea,select"))
      element.disabled = !checked;
    get("consent").checked = false;
    get("similar").hidden = true;
    send.textContent = checked ? "Submit paper" : "Check for duplicates";
    showText(get("error"), "");
  }

  function finish(duplicate, paper) {
    form.hidden = true;
    get("answer").hidden = false;
    get("match").replaceChildren();
    if (duplicate) {
      get("feedback").textContent = paper ? "Already in the library" : "Already submitted";
      get("explanation").textContent = paper
        ? "You can open the existing source below."
        : "A reviewer already has this source. Pending submissions are private.";
      if (paper) renderPaper(get("match"), paper);
    } else {
      get("feedback").textContent = "Paper submitted";
      get("explanation").textContent =
        "A reviewer will check the source. It stays private until approved.";
    }
    get("answer").focus();
  }

  get("edit").onclick = () => {
    setStep(null);
    source.focus();
  };
  get("another").onclick = () => {
    form.reset();
    report.value = reportFilter.value;
    setStep(null);
    form.hidden = false;
    get("answer").hidden = true;
    source.focus();
  };
  title.oninput = () => {
    const similar = get("similar");
    const key = clean(title.value);
    const match =
      key.length >= 5 &&
      papers.find(
        ({ paper }) => clean(paper.title).replaceAll(" ", "") === key.replaceAll(" ", ""),
      );
    similar.replaceChildren();
    similar.hidden = !match;
    if (match) {
      add(similar, "strong", "A source has this title. Check that yours is different.");
      external(similar, match.paper.title, match.paper.url);
    }
  };

  form.onsubmit = async (event) => {
    event.preventDefault();
    if (busy || !nonce || form.hidden) return;
    if (!source.value.trim()) {
      showText(get("error"), "Enter an identifier or a public HTTPS link.");
      source.focus();
      return;
    }
    if (checked && title.value.trim().length < 5) {
      showText(get("error"), "Enter a paper title of at least five characters.");
      title.focus();
      return;
    }
    const checking = !checked;
    const request = checking
      ? { action: "check", source: source.value.trim(), nonce }
      : {
          action: "submit",
          nonce,
          source: checked.source,
          token: checked.token,
          title: title.value.trim(),
          reason: get("reason").value.trim(),
          report: report.value,
          consent: get("consent").checked,
          website: form.elements.namedItem("website").value,
        };
    busy = true;
    get("fields").disabled = true;
    showText(get("error"), "");
    send.textContent = checking ? "Checking…" : "Submitting…";
    let focus;
    try {
      const delay = 3100 - (performance.now() - loaded);
      if (!checking && delay > 0) await new Promise((resolve) => setTimeout(resolve, delay));
      const response = await fetch(endpoint, {
        method: "POST",
        cache: "no-store",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
      });
      const reply = await response.json().catch(() => null);
      if (reply?.duplicate === true && (response.ok || response.status === 409)) {
        finish(true, reply.paper);
        return;
      }
      if (!response.ok || (checking ? !reply?.token : reply?.ok !== true)) {
        if (!checking && [400, 403, 410].includes(response.status)) setStep(null);
        showText(get("error"), reply?.error || "Could not confirm the request. Please try again.");
        return;
      }
      if (checking) {
        setStep({ source: request.source, token: reply.token });
        focus = title;
      } else {
        finish(false, null);
      }
    } catch {
      showText(
        get("error"),
        "Could not reach the review service. Check your connection and try again.",
      );
    } finally {
      busy = false;
      get("fields").disabled = false;
      send.textContent = checked ? "Submit paper" : "Check for duplicates";
      if (focus) focus.focus();
    }
  };
  load();
})();
