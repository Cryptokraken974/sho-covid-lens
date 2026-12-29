"use strict";
(() => {
  const all = (key, root = document) => Array.from(root.querySelectorAll(key));
  const one = (key, root = document) => root.querySelector(key);
  const fmt = (n, d = 0) =>
    n.toLocaleString("en-US", {
      minimumFractionDigits: d,
      maximumFractionDigits: d,
    });
  const pressed = (button, v) => button.setAttribute("aria-pressed", String(v));
  const sourceText = (value) =>
    fold(value)
      .replace(/\p{M}/gu, "")
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  const libraryPath = (text) =>
    base +
    "papers/" +
    (text ? "?q=" + encodeURIComponent(text) : "") +
    "#library";
  const svg = (p, tag, attrs, text = "") => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text) node.textContent = text;
    p.append(node);
    return node;
  };
  const param = (key, val) => {
    const url = new URL(location.href);
    if (val) url.searchParams.set(key, val);
    else url.searchParams.delete(key);
    history.replaceState(null, "", url);
  };
  function search() {
    const dialog = el("finder"),
      input = el("find-text"),
      papers = el("find-papers"),
      results = el("hits");
    let index,
      documents = [],
      focus = -1;
    function choose(i) {
      const links = all("a", results);
      if (!links.length) return;
      focus = (i + links.length) % links.length;
      links.forEach((a, i) => a.classList.toggle("chosen", i === focus));
      links[focus].scrollIntoView({ block: "nearest" });
      input.setAttribute("aria-activedescendant", links[focus].id);
    }
    function update() {
      const text = input.value.trim();
      papers.href = libraryPath(text);
      one("span", papers).textContent = text
        ? "Search the library for “" + text + "”"
        : "Browse all papers and sources";
      if (!index) return;
      const terms = fold(text).split(/\s+/);
      let hits = index.filter((r) => terms.every((t) => r.index.includes(t)));
      if (text) {
        const words = sourceText(text).split(" ").filter(Boolean);
        if (words.length)
          hits.push(
            ...documents.filter((r) => words.every((t) => r.index.includes(t))),
          );
        const score = (r) =>
          terms.reduce((s, t) => s + Number(fold(r.title).includes(t)), 0);
        hits.sort((a, b) => score(b) - score(a));
      }
      results.replaceChildren();
      focus = -1;
      input.removeAttribute("aria-activedescendant");
      if (!hits.length) {
        add(results, "p", "No matches. Try a keyword or study identifier.");
        return;
      }
      for (const [i, r] of hits.entries()) {
        const link = add(results, "a", "");
        link.id = "hit-" + i;
        link.href =
          r.section === "papers"
            ? libraryPath(r.id)
            : base +
              (r.section === "explorer" ? "" : r.section + "/") +
              r.id +
              "/";
        add(link, "b", r.title);
        if (r.section === "fauci") {
          link.href = base + "fauci/#" + r.id;
          add(link, "small", r.meta);
          continue;
        }
        if (r.section === "papers") {
          add(link, "small", r.meta);
          continue;
        }
        add(
          link,
          "small",
          (r.section === "explorer"
            ? "Dashboard"
            : r.section === "reports"
              ? "Report"
              : "Statement") +
            " · " +
            r.meta,
        );
      }
      results.scrollTop = 0;
    }
    const open = async () => {
      if (dialog.open) return;
      dialog.showModal();
      input.focus();
      input.select();
      if (!index) {
        results.textContent = "Loading…";
        // The live library also contains citations published since the last build.
        // Keep report and statement search independent of service availability.
        const catalogue = async (path) => {
          const response = await fetch(base + path);
          if (!response.ok) throw new Error("Cannot load papers");
          return response.json();
        };
        catalogue("papers.php")
          .catch(() => catalogue("catalogue.json"))
          .then((data) => {
            documents = data.papers.map((p) => ({
              section: "papers",
              title: p.title,
              id: p.doi || p.pmid || p.pmcid || p.trial || p.title,
              meta: [p.kind, p.year, p.doi || p.trial || p.pmcid || p.stage]
                .filter(Boolean)
                .join(" · "),
              index: sourceText(
                [
                  p.title,
                  p.kind,
                  p.year,
                  p.stage,
                  p.url,
                  p.doi && "DOI " + p.doi,
                  p.pmcid,
                  p.pmid && "PMID " + p.pmid,
                  p.trial,
                  ...p.aliases,
                ].join(" "),
              ),
            }));
            if (dialog.open && input.value.trim() && focus < 0) update();
          })
          .catch(() => {
            // The library link remains available and can load its static catalogue.
          });
        try {
          const response = await fetch(base + "search.json");
          index = (await response.json()).map((r) => ({
            ...r,
            index: fold([r.title, r.meta, r.keywords, r.id].join(" ")),
          }));
        } catch {
          results.textContent = "Search unavailable. Try again later.";
          return;
        }
      }
      update();
    };
    one(".launch").onclick = open;
    one("button", dialog).onclick = () => dialog.close();
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) dialog.close();
    });
    document.addEventListener("keydown", (e) => {
      if (e.target.closest("input,textarea,select,dialog,[contenteditable]"))
        return;
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        open();
      }
    });
    input.oninput = update;
    input.onkeydown = (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        choose(
          focus < 0
            ? e.key === "ArrowUp"
              ? -1
              : 0
            : focus + (e.key === "ArrowDown" ? 1 : -1),
        );
      } else if (e.key === "Enter") {
        e.preventDefault();
        (all("a", results)[Math.max(0, focus)] || papers).click();
      }
    };
    one("form", dialog).onsubmit = (e) => e.preventDefault();
  }

  function reportSources() {
    const form = el("source-filters");
    if (!form) return;
    const limit = 5,
      more = el("source-more"),
      link = el("sources-library"),
      initial = link.href,
      rows = all("#source-list li").map((row) => ({
        row,
        index: sourceText(
          [row.textContent, one("a", row).href, row.dataset.aliases].join(" "),
        ),
      }));
    let expanded = false;
    function render() {
      const params = new URL(initial);
      for (const [k, v] of new FormData(form))
        if (v.trim()) params.searchParams.set(k, v.trim());
      const filters = params.searchParams,
        words = sourceText(filters.get("q") || "").split(" ");
      let total = 0;
      for (const { row, index } of rows) {
        const match =
          ["kind", "stage"].every(
            (key) => !filters.has(key) || row.dataset[key] === filters.get(key),
          ) && words.every((word) => index.includes(word));
        if (match) total++;
        row.hidden = !match || (!expanded && total > limit);
      }
      link.href = params.href;
      one("button", form).hidden = params.href === initial;
      el("source-count").textContent = total
        ? "Showing " +
          (expanded ? total : Math.min(total, limit)) +
          " of " +
          total +
          (total === 1 ? " source" : " sources")
        : "No matching sources. Clear the filters or try another search.";
      more.hidden = total <= limit;
      more.textContent = expanded
        ? "Show fewer"
        : "Show all " + total + " sources ↓";
    }
    form.oninput = () => {
      expanded = false;
      render();
    };
    form.onreset = () => setTimeout(form.oninput);
    form.onsubmit = (e) => e.preventDefault();
    more.onclick = () => {
      expanded = !expanded;
      render();
      if (!expanded) form.scrollIntoView({ block: "start" });
    };
    form.hidden = el("source-controls").hidden = false;
    render();
  }

  function lists() {
    const form = el("filters");
    if (!form) return;
    const links = all("[data-select],[data-slice]", form.closest("main"));
    function mark() {
      const value = (k) => form.elements.namedItem(k)?.value || "";
      for (const a of links) {
        if (a.tagName !== "BUTTON") continue;
        pressed(
          a,
          a.dataset.slice
            ? value("verdict") === a.dataset.slice
            : value(a.dataset.select) === a.dataset.option,
        );
      }
      for (const group of all("[data-segment]")) {
        group.classList.toggle(
          "muted-segment",
          !!value("verdict") && group.dataset.segment !== value("verdict"),
        );
      }
      const matches = all(".result:not([hidden])");
      if (one(".live-total"))
        one(".live-total").textContent =
          matches.length + " of " + all(".result").length;
      for (const a of matches) {
        const href = new URL(a.href);
        const search = new URLSearchParams(new FormData(form));
        for (const k of [...search.keys()])
          if (!search.get(k)) search.delete(k);
        if (search.size) href.searchParams.set("return", search.toString());
        else href.searchParams.delete("return");
        a.href = href;
      }
    }
    function filter(k, v) {
      const field = form.elements.namedItem(k);
      if (!field) return;
      field.value = field.value === v ? "" : v;
      field.dispatchEvent(new Event("input", { bubbles: true }));
    }
    links
      .filter((a) => a.tagName === "BUTTON")
      .forEach(
        (a) =>
          (a.onclick = () =>
            filter(
              a.dataset.select || "verdict",
              a.dataset.option ?? a.dataset.slice,
            )),
      );
    all(".index [data-segment]").forEach(
      (a) => (a.onclick = () => filter("verdict", a.dataset.segment)),
    );
    const dim = (key) => {
      all("[data-dimension]").forEach((a) =>
        pressed(a, key === a.dataset.dimension),
      );
      all("[data-dim]").forEach((a) => (a.hidden = a.dataset.dim !== key));
    };
    all("[data-dimension]").forEach(
      (a) => (a.onclick = () => dim(a.dataset.dimension)),
    );
    for (const k of ["kind", "country"])
      if (form.elements.namedItem(k)?.value) dim(k);
    form.addEventListener("input", mark);
    form.addEventListener("reset", () => setTimeout(mark));
    mark();
  }

  function donuts() {
    for (const host of all(".ring-group")) {
      const total = one(".wheel strong", host),
        caption = one(".wheel span", host),
        n = Number(total.textContent);
      const segments = all("[data-segment]", host);
      const set = (v) => {
        for (const a of segments)
          a.classList.toggle("fade", !!v && a.dataset.segment !== v);
        for (const a of all("[data-slice]", host)) {
          const chosen = v === a.dataset.slice;
          a.classList.toggle("hot", chosen);
          if (chosen) {
            const x = Number(one("b", a).textContent);
            total.textContent = Math.round((100 * x) / n) + "%";
            caption.textContent = x + " of " + n;
          }
        }
        if (!v) {
          total.textContent = n;
          caption.textContent = "statements";
        }
      };
      for (const item of all("[data-slice],[data-segment]", host)) {
        const enter = () => set(item.dataset.slice || item.dataset.segment);
        item.onpointerenter = enter;
        item.onfocus = enter;
        item.onpointerleave = () => set();
        item.onblur = () => set();
      }
    }
  }

  function revision() {
    const host = one(".revision");
    if (!host) return;
    const data = JSON.parse(host.dataset.series),
      range = el("month"),
      cause = el("cause"),
      area = el("trajectory");
    if (Object.hasOwn(data, query.get("cause")))
      cause.value = query.get("cause");
    const timeLabel = (date, short = false) =>
      new Date(date + "-01T12:00Z").toLocaleDateString("en-US", {
        timeZone: "UTC",
        month: "short",
        year: short ? "2-digit" : "numeric",
      });
    const startIndex = data.covid.findIndex(
      (item) => item.date === query.get("month"),
    );
    if (startIndex >= 0) range.value = startIndex;
    let points, marker, x, y;
    one(".ons-download").onclick = () => {
      const rows = points.map((p) =>
        [
          p.date,
          cause.selectedOptions[0].textContent,
          p.deaths,
          p.time[0],
          ...p.now,
          p.time[1],
          ...p.before,
          p.row,
        ].join(","),
      );
      const heading =
        "Month,Cause,Deaths,Corrected person-years,Corrected ASMR,Lower 95%,Upper 95%,Original person-years,Original ASMR,Original lower 95%,Original upper 95%,ONS Table 1 row";
      const link = document.createElement("a");
      link.download =
        "England-ONS-third-dose-21plus-ASMR-per-100000-" + cause.value + ".csv";
      link.href = URL.createObjectURL(
        new Blob([[heading, ...rows].join("\r\n")], {
          type: "text/csv;charset=utf-8",
        }),
      );
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    function show() {
      const i = +range.value,
        p = points[i],
        when = timeLabel(p.date),
        after = fmt(p.now[0], 1),
        before = fmt(p.before[0], 1);
      el("period").textContent = when;
      el("rateNow").textContent = after;
      el("rateWas").textContent = before;
      el("month-data").textContent =
        when +
        " · " +
        fmt(p.deaths) +
        " deaths in both versions. Person-years changed from " +
        fmt(p.time[1]) +
        " to " +
        fmt(p.time[0]) +
        ".";
      el("intervals").textContent =
        "95% CI · " +
        fmt(p.now[1], 1) +
        "–" +
        fmt(p.now[2], 1) +
        " corrected · " +
        fmt(p.before[1], 1) +
        "–" +
        fmt(p.before[2], 1) +
        " original";
      range.setAttribute(
        "aria-valuetext",
        when + ", corrected " + after + ", original " + before,
      );
      marker.replaceChildren();
      svg(marker, "line", {
        x1: x(i),
        x2: x(i),
        y1: 6,
        y2: area.clientHeight - 27,
        stroke: "#d8f6e8",
        "stroke-dasharray": "3 4",
        opacity: 0.63,
      });
      for (const [k, c] of [
        ["before", "#75d3f0"],
        ["now", "#cefb83"],
      ]) {
        svg(marker, "circle", {
          cx: x(i),
          cy: y(p[k][0]),
          r: 10,
          fill: c,
          opacity: 0.2,
        });
        svg(marker, "circle", {
          cx: x(i),
          cy: y(p[k][0]),
          r: 4.7,
          stroke: "#103c3e",
          "stroke-width": 2,
          fill: c,
        });
      }
    }
    function draw() {
      points = data[cause.value];
      area.replaceChildren();
      const w = area.clientWidth,
        height = area.clientHeight,
        low = height - 27,
        left = 46,
        gap = (w - left - 12) / (points.length - 1);
      const top = cause.value === "covid" ? 160 : 2400;
      x = (i) => left + gap * i;
      y = (v) => low - ((low - 10) * v) / top;
      const root = svg(area, "svg", {
        width: w,
        height,
        viewBox: "0 0 " + w + " " + height,
      });
      const defs = svg(root, "defs", {}),
        g = svg(defs, "linearGradient", {
          id: "sweep",
          x1: 0,
          x2: 0,
          y1: 0,
          y2: 1,
        });
      svg(g, "stop", {
        offset: "0%",
        "stop-color": "#ccff80",
        "stop-opacity": 0.28,
      });
      svg(g, "stop", {
        offset: "100%",
        "stop-color": "#a8ee79",
        "stop-opacity": 0.01,
      });
      for (let i = 0; i < 5; i++) {
        const tick = (top * i) / 4;
        svg(root, "line", {
          x1: left,
          x2: w - 12,
          y1: y(tick),
          y2: y(tick),
          stroke: "#a1d6cd",
          opacity: 0.23,
          "stroke-dasharray": i ? "3 4" : "",
        });
        svg(
          root,
          "text",
          { x: left - 10, y: y(tick) + 4, "text-anchor": "end" },
          fmt(tick),
        );
      }
      for (const i of w > 555
        ? [0, 3, 6, 9, 12, 15, 19]
        : w > 385
          ? [0, 5, 10, 15, 19]
          : [0, 6, 12, 19]) {
        svg(
          root,
          "text",
          {
            x: x(i) + (i === 19 ? 9 : 0),
            y: height - 4,
            "text-anchor": i === 19 ? "end" : "middle",
          },
          timeLabel(points[i].date, true),
        );
      }
      for (const [key, c] of [
        ["now", "#cefb83"],
        ["before", "#75d3f0"],
      ]) {
        const path = points
          .map((p, i) => (i ? "L" : "M") + x(i) + " " + y(p[key][0]))
          .join(" ");
        if (key === "now")
          svg(root, "path", {
            d:
              path +
              " L" +
              x(points.length - 1) +
              " " +
              low +
              " L" +
              left +
              " " +
              low +
              " Z",
            fill: "url(#sweep)",
          });
        svg(root, "path", {
          d: path,
          stroke: c,
          "stroke-width": 2.7,
          "stroke-linejoin": "round",
          fill: "none",
          "stroke-dasharray": key === "now" ? "" : "6 5",
          class: "line-draw",
        });
        points.forEach((p, i) =>
          svg(root, "circle", {
            cx: x(i),
            cy: y(p[key][0]),
            r: key === "now" ? 2.7 : 2,
            fill: c,
          }),
        );
      }
      marker = svg(root, "g", {});
      show();
    }
    range.oninput = show;
    range.onchange = () => param("month", points[+range.value].date);
    range.onpointermove = (e) => {
      if (e.pointerType === "mouse" && !e.buttons) {
        const rect = range.getBoundingClientRect();
        range.value = Math.round(
          ((e.clientX - rect.left) * (points.length - 1)) / rect.width,
        );
        show();
      }
    };
    cause.onchange = () => {
      param("cause", cause.value === "covid" ? "" : cause.value);
      draw();
    };
    new ResizeObserver(draw).observe(area);
    draw();
  }

  function chart(root) {
    const data = JSON.parse(root.dataset.views),
      body = one(".chart-body", root),
      guide = one(".chart-guide", root),
      info = one(".chart-focus", root);
    let idx = data.findIndex((v, i) => String(i + 1) === query.get("view"));
    if (idx < 0) idx = 0;
    let scalePref = query.get("scale");
    let display = query.get("display") === "table" ? "table" : "plot";
    const values = (v) =>
      v.rows.flatMap((r) =>
        [r.value, r.lo, r.hi, r.secondary].filter(Number.isFinite),
      );
    function matrix(v) {
      const interval = v.kind === "interval",
        paired = !!v.legend;
      const cols = [
        "Group",
        ...(paired ? v.legend : ["Estimate"]),
        ...(interval ? ["Lower 95%", "Upper 95%"] : []),
      ];
      if (v.rows.some((r) => r.detail)) cols.push("Detail");
      return [
        cols,
        ...v.rows.map((r) => [
          r.label,
          r.value,
          ...(paired ? [r.secondary] : []),
          ...(interval ? [r.lo, r.hi] : []),
          ...(cols.at(-1) === "Detail" ? [r.detail || ""] : []),
        ]),
      ];
    }
    function save() {
      const v = data[idx];
      const escape = (x) =>
        typeof x === "number"
          ? String(x)
          : '"' +
            String(x)
              .replace(/^\s*([=+\-@])/, "'$1")
              .replaceAll('"', '""') +
            '"';
      const [head, ...rows] = matrix(v);
      const out = [
        [
          ...head,
          "Measure",
          "Unit",
          "Population and period",
          "Limit",
          "Source",
          "URL",
        ],
        ...rows.map((r) => [
          ...r,
          v.title,
          v.unit,
          v.scope,
          v.note,
          v.source,
          v.url,
        ]),
      ];
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob(
          ["\ufeff" + out.map((r) => r.map(escape).join(",")).join("\r\n")],
          { type: "text/csv;charset=utf-8" },
        ),
      );
      a.download = root.dataset.slug + "-" + (idx + 1) + ".csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    }
    function draw() {
      const v = data[idx],
        interval = v.kind === "interval",
        paired = !!v.legend;
      const num = (n) => fmt(n, v.decimals);
      all("[data-view]", root).forEach((b) =>
        pressed(b, +b.dataset.view === idx),
      );
      all("[data-display]", root).forEach((b) =>
        pressed(b, b.dataset.display === display),
      );
      one(".chart-caption h2", root).textContent = v.title;
      one(".chart-caption p", root).textContent = v.scope;
      one(".takeaway", root).textContent = v.sentence;
      one(".plot-note span", root).textContent = v.note;
      const link = one(".citation", root);
      link.href = v.url;
      link.textContent = v.source + " ↗";
      guide.replaceChildren();
      body.replaceChildren();
      info.replaceChildren();
      info.hidden = false;
      add(guide, "strong", v.unit);
      if (paired)
        v.legend.forEach((title, i) =>
          add(guide, "span", title, "series key" + i),
        );
      if (interval) add(guide, "span", "95% interval", "ci-key");
      if (Number.isFinite(v.reference))
        add(guide, "span", v.reference + " = no difference", "ref-key");
      if (display === "table") {
        const container = add(body, "div", "", "table-scroll");
        container.tabIndex = 0;
        const table = add(container, "table", "");
        const [columns, ...rows] = matrix(v);
        const hr = add(add(table, "thead", ""), "tr", "");
        for (const label of columns) add(hr, "th", label).scope = "col";
        const t = add(table, "tbody", "");
        for (const row of rows) {
          const tr = add(t, "tr", "");
          row.forEach((cell, j) =>
            add(
              tr,
              j ? "td" : "th",
              typeof cell === "number" ? num(cell) : cell,
            ),
          );
        }
        info.hidden = true;
        return;
      }
      const buttons = [];
      const select = (index) => {
        buttons.forEach((b, i) => pressed(b, i === index));
        const row = v.rows[index];
        info.replaceChildren();
        const label =
          row.label +
          " · " +
          (paired
            ? v.legend
                .map(
                  (item, k) => item + " " + num(k ? row.secondary : row.value),
                )
                .join(" / ")
            : num(row.value)) +
          (interval ? " (" + num(row.lo) + "–" + num(row.hi) + ")" : "");
        add(info, "b", label);
        if (row.detail) add(info, "span", row.detail);
      };
      const measured = values(v);
      if (Number.isFinite(v.reference)) measured.push(v.reference);
      const min = Math.min(...measured),
        max = Math.max(...measured);
      const canLog = interval && min > 0 && max / min > 20;
      const logScale =
        canLog && (scalePref === "log" || (!scalePref && max / min > 120));
      if (canLog) {
        const btn = add(guide, "button", "Log scale", "unit-toggle");
        btn.type = "button";
        pressed(btn, logScale);
        btn.title = "Use equal spacing for equal ratios";
        btn.onclick = () => {
          scalePref = logScale ? "linear" : "log";
          param("scale", scalePref);
          draw();
          one(".unit-toggle", root).focus({ preventScroll: true });
        };
      }
      const floor =
        interval && min > 0 && min / max > 0.65
          ? min - (max - min) * 0.25
          : Math.min(min, 0);
      function bound(num, dir) {
        const step =
          10 ** Math.floor(Math.log10(Math.max(0.0000001, max - floor))) / 2;
        return dir(num / step) * step;
      }
      const low = logScale
        ? Math.floor(Math.log10(min))
        : bound(floor, Math.floor);
      const high = logScale
        ? Math.ceil(Math.log10(max))
        : bound(max, Math.ceil) || 1;
      const x = (n) =>
        Math.max(
          0,
          Math.min(
            100,
            (((logScale ? Math.log10(n) : n) - low) * 100) / (high - low),
          ),
        );
      const tickCount = logScale ? high - low : 4;
      if (v.kind === "line") {
        const box = add(body, "div", "", "line-box");
        const render = () => {
          if (!box.isConnected || !box.clientWidth) return;
          box.replaceChildren();
          const w = box.clientWidth,
            ht = 215,
            n = v.rows.length;
          const root = svg(box, "svg", {
            width: w,
            height: ht,
            viewBox: "0 0 " + w + " " + ht,
            "aria-hidden": "true",
          });
          const xx = (i) => 24 + (i * (w - 48)) / (n - 1),
            yy = (value) => ht - 25 - (x(value) * (ht - 55)) / 100;
          for (let j = 0; j <= tickCount; j++)
            svg(root, "line", {
              x1: 24,
              x2: w - 24,
              y1: yy((high * j) / 4),
              y2: yy((high * j) / 4),
              stroke: "#dbe4e9",
              "stroke-dasharray": "4 4",
            });
          const coords = v.rows.map((r, i) => xx(i) + "," + yy(r.value));
          svg(root, "polygon", {
            points:
              "24," +
              yy(0) +
              " " +
              coords.join(" ") +
              " " +
              (w - 24) +
              "," +
              yy(0),
            fill: "#e0f6ee",
          });
          svg(root, "polyline", {
            points: coords.join(" "),
            stroke: "#098573",
            "stroke-width": 3,
            fill: "none",
            "stroke-linejoin": "round",
          });
          v.rows.forEach((r, i) => {
            const cx = xx(i),
              cy = yy(r.value);
            const g = svg(root, "g", {});
            svg(g, "circle", {
              cx,
              cy,
              r: 5,
              fill: "#078575",
              stroke: "#fff",
              "stroke-width": 1.5,
            });
            svg(
              g,
              "text",
              { x: cx, y: cy - 12, "text-anchor": "middle" },
              num(r.value),
            );
            svg(
              g,
              "text",
              { x: cx, y: ht - 3, "text-anchor": "middle" },
              r.label,
            );
          });
        };
        const controls = add(box, "div", "", "line-zones");
        // Real buttons remain available to keyboard and touch users.
        const saveRender = () => {
          render();
          box.append(controls);
        };
        v.rows.forEach((r, i) => {
          const b = add(controls, "button", "");
          b.type = "button";
          b.setAttribute("aria-label", r.label + " " + num(r.value));
          buttons.push(b);
        });
        saveRender();
        const resize = new ResizeObserver(() => {
          if (!box.isConnected) resize.disconnect();
          else saveRender();
        });
        resize.observe(box);
      } else {
        const rows = add(
          body,
          "div",
          "",
          "plot-rows" + (interval ? " forest" : "") + (paired ? " paired" : ""),
        );
        const scale = add(rows, "div", "", "scale");
        add(scale, "span", "");
        const ticks = add(
          scale,
          "div",
          "",
          "ticks" + (logScale ? " logarithmic" : ""),
        );
        for (let i = 0; i <= tickCount; i++) {
          const coord = low + ((high - low) * i) / tickCount;
          const label = logScale ? 10 ** coord : coord;
          const tick = add(
            ticks,
            "span",
            label.toLocaleString("en-US", { maximumFractionDigits: 6 }),
          );
          if (i === tickCount) tick.classList.add("last-tick");
        }
        add(scale, "span", interval ? "Estimate" : paired ? "Values" : "Value");
        v.rows.forEach((r, i) => {
          const b = add(rows, "button", "", "plot-row");
          b.type = "button";
          buttons.push(b);
          add(b, "span", r.label, "row-name");
          const plot = add(b, "span", "", "barbox");
          const g = svg(plot, "svg", {
            viewBox: "0 0 100 32",
            preserveAspectRatio: "none",
            "aria-hidden": "true",
          });
          for (let j = 0; j <= tickCount; j++)
            svg(g, "path", {
              d: "M" + (100 * j) / tickCount + " 0v32",
              stroke: "#dfe8eb",
              "vector-effect": "non-scaling-stroke",
            });
          const value = add(b, "span", "", "row-value");
          if (interval) {
            if (Number.isFinite(v.reference))
              svg(g, "path", {
                d: "M" + x(v.reference) + " 0v32",
                stroke: "#76888b",
                "stroke-dasharray": "4 3",
                "stroke-width": 1.4,
                "vector-effect": "non-scaling-stroke",
              });
            svg(g, "line", {
              x1: x(r.lo),
              y1: 16,
              x2: x(r.hi),
              y2: 16,
              stroke: "currentColor",
              "stroke-width": 3.4,
              "stroke-linecap": "round",
              "vector-effect": "non-scaling-stroke",
            });
            for (const n of [r.lo, r.hi])
              svg(g, "path", {
                d: "M" + x(n) + " 11v10",
                stroke: "currentColor",
                "stroke-width": 1.6,
                "vector-effect": "non-scaling-stroke",
              });
            svg(g, "line", {
              x1: x(r.value),
              x2: x(r.value),
              y1: 15.98,
              y2: 16.02,
              stroke: "currentColor",
              "stroke-width": 10,
              "stroke-linecap": "round",
              "vector-effect": "non-scaling-stroke",
            });
            add(value, "b", num(r.value));
            add(value, "small", num(r.lo) + " – " + num(r.hi));
          } else {
            for (const [j, key] of (paired
              ? ["value", "secondary"]
              : ["value"]
            ).entries()) {
              svg(g, "rect", {
                x: 0,
                width: x(r[key]),
                y: paired ? 3 + j * 15 : 7,
                height: paired ? 11 : 18,
                rx: 0.92,
                ry: 3,
                class: "bar" + j,
              });
              add(value, "b", num(r[key]), "v" + j);
            }
          }
          b.setAttribute(
            "aria-label",
            r.label +
              ", " +
              (paired
                ? v.legend
                    .map((l, j) => l + " " + num(j ? r.secondary : r.value))
                    .join(", ")
                : num(r.value)) +
              " " +
              v.unit +
              (interval
                ? ", 95% interval " + num(r.lo) + " to " + num(r.hi)
                : ""),
          );
        });
      }
      buttons.forEach((b, i) => {
        b.onpointerenter = b.onclick = b.onfocus = () => select(i);
        b.onkeydown = (e) => {
          if (
            !["ArrowUp", "ArrowLeft", "ArrowRight", "ArrowDown"].includes(e.key)
          )
            return;
          e.preventDefault();
          buttons[
            (i +
              buttons.length +
              (["ArrowUp", "ArrowLeft"].includes(e.key) ? -1 : 1)) %
              buttons.length
          ].focus();
        };
      });
      select(0);
    }
    all("[data-view]", root).forEach(
      (b) =>
        (b.onclick = () => {
          idx = +b.dataset.view;
          param("view", idx ? idx + 1 : "");
          draw();
        }),
    );
    all("[data-display]", root).forEach(
      (b) =>
        (b.onclick = () => {
          display = b.dataset.display;
          param("display", display === "plot" ? "" : display);
          draw();
        }),
    );
    one(".csv", root).onclick = save;
    draw();
  }
  if (el("jump"))
    el("jump").onchange = (e) =>
      location.assign(base + "reports/" + e.target.value + "/");
  const back = one(".return");
  if (back && query.has("return")) {
    const url = new URL(back.href);
    url.search = new URLSearchParams(query.get("return"));
    back.href = url;
  }
  function activeTab() {
    if (location.pathname !== base) return;
    const reports = el("reports");
    const show = reports && reports.getBoundingClientRect().top <= 112;
    all("header nav a").forEach((a) => {
      if (show ? a.hash === "#reports" : a.href === location.origin + base)
        a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
  }
  window.addEventListener("scroll", activeTab, { passive: true });
  activeTab();
  search();
  reportSources();
  lists();
  donuts();
  revision();
  all(".chart-panel").forEach(chart);
})();
