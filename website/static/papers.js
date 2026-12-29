"use strict";

(() => {
  const root = "/covid19/";
  const endpoint = root + "papers.php";
  const get = (name) => document.getElementById("paper-" + name);
  const search = get("search");
  const kind = get("kind");
  const reportFilter = get("filter-report");
  const sort = get("sort");
  const form = get("form");
  const source = get("source");
  const title = get("title");
  const report = get("report");
  const send = get("send");
  const requestedReport = new URLSearchParams(location.search).get("report") || "";
  const pageSize = 10;
  const stages = ["All", "Cited", "Assessed", "In review"];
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

  function sourceLink(host, paper) {
    const link = publicUrl(paper.url);
    if (!link) return add(host, "span", paper.title);
    const a = add(host, "a", paper.title);
    a.href = link.href;
    a.target = "_blank";
    a.rel = "noopener noreferrer nofollow";
    return a;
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
    sourceLink(add(content, "h3"), paper);
    const identifiers = [
      paper.doi && "DOI " + paper.doi,
      paper.pmid && "PMID " + paper.pmid,
      paper.pmcid,
      paper.trial,
    ].filter(Boolean);
    const publisher = publicUrl(paper.url)?.hostname.replace(/^www\./, "");
    if (identifiers.length || publisher)
      add(content, "p", identifiers.join(" · ") || publisher, "paper-reference");
    const links = (paper.reports || []).filter((id) => reports.has(id));
    if (links.length) {
      const list = add(content, "div", "", "paper-links");
      for (const id of links) {
        const path = id === "flu" || id === "mortality" ? id : "reports/" + encodeURIComponent(id);
        const a = add(list, "a", reports.get(id) + " →");
        a.href = root + path + "/";
      }
    }
  }

  function renderLibrary() {
    const terms = clean(search.value).split(" ").filter(Boolean);
    const candidates = papers.filter(
      ({ paper, index }) =>
        (!kind.value || paper.kind === kind.value) &&
        (!reportFilter.value || paper.reports.includes(reportFilter.value)) &&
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
    get("reset").hidden = !search.value && !kind.value && !reportFilter.value && stage === "All";
    const results = get("results");
    results.replaceChildren();
    for (const { paper } of items.slice(start, end)) renderPaper(results, paper);
    if (!items.length) {
      const empty = add(results, "div", "", "paper-empty");
      add(empty, "h3", "Can’t find a paper?");
      add(empty, "p", "Try its identifier or clear the filters to search all sources.");
      if (nonce) {
        const button = add(empty, "button", "Check a new paper", "btn outline");
        button.type = "button";
        button.onclick = () => {
          if (
            !busy &&
            !checked &&
            !source.value &&
            get("answer").hidden &&
            /^(?:https:\/\/|doi:|10\.\d{4,9}\/|pmid:|pmc\d|nct\d|\d{5,9}$)/i.test(search.value.trim())
          )
            source.value = search.value.trim().slice(0, 1024);
          const target = document.getElementById("submit");
          target.scrollIntoView({ block: "start" });
          if (!busy && !checked && get("answer").hidden) source.focus({ preventScroll: true });
        };
      }
    }
    get("paging").hidden = pages <= 1;
    get("page").textContent = page + " of " + pages;
    get("previous").disabled = page <= 1;
    get("next").disabled = page >= pages;
  }

  function filter() {
    page = 1;
    renderLibrary();
  }

  function turn(delta) {
    page += delta;
    renderLibrary();
    get("count").focus({ preventScroll: true });
    get("count").scrollIntoView({ block: "start" });
  }

  get("previous").onclick = () => turn(-1);
  get("next").onclick = () => turn(1);
  get("reset").onclick = () => {
    search.value = kind.value = reportFilter.value = "";
    stage = "All";
    filter();
    search.focus();
  };
  search.oninput = filter;
  for (const item of [kind, reportFilter, sort]) item.onchange = filter;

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
    if (Array.from(select.options).some((option) => option.value === original)) select.value = original;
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
          paper.url,
          paper.doi,
          paper.pmid && "PMID " + paper.pmid,
          paper.pmcid,
          paper.trial,
          ...(paper.aliases || []),
          ...paper.reports.map((id) => reports.get(id)),
        ]
          .filter(Boolean)
          .join(" "),
      ),
    }));
    for (const button of get("stages").children) {
      button.hidden =
        button.dataset.stage === "In review" &&
        !papers.some(({ paper }) => paper.stage === "In review");
      if (button.hidden && stage === button.dataset.stage) stage = "All";
    }
    const kinds = [...new Set(papers.map(({ paper }) => paper.kind).filter(Boolean))].sort(
      byName.compare,
    );
    options(
      kind,
      kinds.map((k) => [k, k]),
    );
    const allReports = [...reports.entries()].sort((a, b) => byName.compare(a[1], b[1]));
    options(reportFilter, allReports);
    options(report, allReports);
    if (reports.has(requestedReport)) report.value = requestedReport;
    renderLibrary();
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
      showCatalogue(payload);
      nonce = payload.nonce;
      loaded = performance.now();
      get("fields").disabled = false;
    } catch {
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
    if (reports.has(requestedReport)) report.value = requestedReport;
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
      papers.find(({ paper }) => clean(paper.title).replaceAll(" ", "") === key.replaceAll(" ", ""));
    similar.replaceChildren();
    similar.hidden = !match;
    if (match) {
      add(similar, "strong", "A source has this title. Check that yours is different.");
      sourceLink(similar, match.paper);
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
