// Browser-only screening. File contents, headings, identifiers and fitted
// coefficients must never enter a finding, an error message or a log.
type Evidence = { index: number; locator: string; text: string };
type Finding = {
  state: "review" | "context";
  rule: string;
  title: string;
  summary: string;
  detail: string;
  evidence: Evidence[];
};
type Report = { checked: number; limited: boolean; findings: Finding[] };
type Column = {
  number: number;
  key: string;
  values: number[];
  observed: number;
  distinct: number;
  precision: number;
  digits: number[];
};
type Table = { index: number; rows: number[]; columns: Column[] };
type Add = (finding: Finding) => void;

function invalid(index: number, row: number, reason: string): never {
  throw new Error("File " + (index + 1) + ", row " + row + ". " + reason);
}

// Each logical CSV record counts once even if a quoted field contains newlines.
// Empty lines count for addressing but do not contribute to checked records.
function records(
  source: string,
  index: number,
  budget: { fields: number; rows: number },
  visit: (fields: string[], row: number) => void,
) {
  if (/[\0\uFFFD]/.test(source)) invalid(index, 1, "Use UTF-8 CSV or TSV text.");
  const text = source.replace(/^\uFEFF/, "");
  let delimiter = "";
  let row = 1;
  let fields: string[] = [];
  let field = "";
  let quoted = false;
  let closed = false;
  for (let i = 0; i <= text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === undefined) invalid(index, row, "Unclosed quoted field.");
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          quoted = false;
          closed = true;
        }
      } else field += ch;
    } else if (ch === '"') {
      if (field || closed) invalid(index, row, "Unexpected quote.");
      quoted = true;
    } else if (
      ch === "\n" ||
      ch === "\r" ||
      ch === undefined ||
      ch === delimiter ||
      (!delimiter && (ch === "," || ch === "\t"))
    ) {
      if (ch === undefined && !field && !fields.length && !closed) break;
      if (++budget.fields > 500000)
        invalid(index, row, "Select at most 500,000 fields across all files.");
      if (fields.length === 128) invalid(index, row, "Select at most 128 columns per file.");
      fields.push(field.trim());
      field = "";
      closed = false;
      if (ch === "," || ch === "\t") delimiter = ch;
      else {
        if (ch === "\r" && text[i + 1] === "\n") i++;
        if (fields.length > 1 || fields[0]) {
          visit(fields, row);
          // A single-column header has no delimiter.
          if (!delimiter) delimiter = ",";
        }
        row++;
        fields = [];
      }
    } else if (closed) {
      if (ch !== " ") invalid(index, row, "Unexpected text after a closing quote.");
    } else field += ch;
    if (field.length > 16384) invalid(index, row, "A field exceeds 16,384 characters.");
  }
}

function keyOf(header: string) {
  const key = header
    .slice(0, 256)
    .normalize("NFKC")
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .toLowerCase()
    .replace(/[^\p{L}\d]+/gu, " ")
    .trim();
  if (
    !key ||
    /(?:^| )(?:id|ids|pid|uid|uuid|mrn|initials?|ssn|email|address|phone|zip|postcode|name|code|identifier|index|serial|arm|site|center|centre|group|visit|date|time|timestamp|day|order)(?: |$)/.test(
      key,
    ) ||
    /^(?:(?:patient|participant|subject|record|sample|case|row|person|study|trial|subj|pt|usubj)(?: ?(?:id|no|number|num|key|nr|code))?|no|unnamed \d+)$/.test(
      key,
    )
  )
    return "";
  return key;
}

function numeric(text: string) {
  // Avoid matching values after truncating an identifier or losing significant digits.
  if (text.length > 40 || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)) return NaN;
  const significant = text.split(/[eE]/)[0].replace(/[+.-]/g, "").replace(/^0+/, "");
  if (significant.length > 15) return NaN;
  const n = Number(text);
  return !significant || (Math.abs(n) >= 1e-12 && Math.abs(n) <= 1e12) ? n : NaN;
}

function table(
  source: string,
  index: number,
  budget: { fields: number; rows: number },
  add: Add,
): Table {
  const rows: number[] = [];
  let columns: Column[] = [];
  let formulas = 0;
  const sample: Evidence[] = [];
  let width = 0;
  records(source, index, budget, (fields, row) => {
    if (width && fields.length !== width)
      invalid(index, row, "The field count differs from the header.");
    for (const [j, field] of fields.entries()) {
      // Quoted string constants in a formula are data. Never evaluate spreadsheet expressions.
      if (
        field.startsWith("=") &&
        /\b(?:RAND|RANDBETWEEN|RANDARRAY)\s*\(/i.test(field.replace(/"[^"]*"/g, ""))
      ) {
        formulas++;
        if (sample.length < 5)
          sample.push({
            index,
            locator: "Row " + row + " · Column " + (j + 1),
            text: "Random function in formula text.",
          });
      }
    }
    if (!width) {
      if (!fields.some((x) => x && !Number.isFinite(numeric(x)) && !x.startsWith("="))) {
        invalid(index, row, "Provide a header row with measurement labels.");
      }
      width = fields.length;
      columns = fields
        .map((name, j) => ({
          number: j + 1,
          key: keyOf(name),
          values: [] as number[],
          observed: 0,
          distinct: 0,
          precision: -1,
          digits: Array(10).fill(0),
        }))
        .filter((c) => c.key);
      return;
    }
    if (++budget.rows > 100000 || rows.length === 50000)
      invalid(index, row, "Select up to 50,000 rows per file and 100,000 rows in total.");
    rows.push(row);
    for (const c of columns) {
      const field = fields[c.number - 1];
      const n = numeric(field);
      c.values.push(n);
      if (!Number.isFinite(n)) continue;
      c.observed++;
      const precision = /^[+-]?\d*\.\d+$/.test(field) ? field.length - 1 - field.indexOf(".") : 0;
      if (c.precision === -1) c.precision = precision;
      if (c.precision !== precision) c.precision = 0;
      if (c.precision > 0) c.digits[Number(field.at(-1))]++;
    }
  });
  if (!rows.length) invalid(index, 1, "Provide a header and at least one data row.");
  if (formulas)
    add({
      state: "review",
      rule: "random-formula",
      title: "Random function in spreadsheet text",
      summary:
        formulas +
        " formula " +
        (formulas === 1 ? "cell contains" : "cells contain") +
        " a random function. Up to five locations are shown.",
      detail:
        "Check the original workbook for dependencies, simulation, imputation or random assignment. Text in an export cannot show whether a formula ran or fed a published result.",
      evidence: sample,
    });
  for (const c of columns) c.distinct = new Set(c.values.filter(Number.isFinite)).size;
  return {
    index,
    rows,
    columns: columns.filter((c) => c.distinct >= 3 && c.observed >= rows.length * 0.6),
  };
}

function span(t: Table, c: Column, start = 0, end = t.rows.length - 1) {
  return "Rows " + t.rows[start] + "–" + t.rows[end] + " · Column " + c.number;
}

function patterns(t: Table, c: Column, add: Add) {
  const dominant = Math.max(...c.digits);
  // Descriptive screen only. Avoid treating padding with zeros, small samples,
  // categorical scores or a mixture of decimal precisions as suspicious.
  if (
    c.observed >= 100 &&
    c.distinct >= 40 &&
    c.precision >= 2 &&
    dominant >= 0.9 * c.observed &&
    c.digits[0] !== dominant
  ) {
    add({
      state: "context",
      rule: "terminal-digit",
      title: "Concentrated final digits",
      summary:
        "At least 90% of these measurements share a nonzero final digit at the same decimal precision.",
      detail:
        "Check device resolution, rounding, export formatting and any scale conversions. This is a descriptive pattern. There is no assumption of uniform digits.",
      evidence: [
        {
          index: t.index,
          locator: span(t, c),
          text: c.observed + " numeric entries, with at least 40 distinct measurements.",
        },
      ],
    });
  }
  // Three adjacent copies of one varied sequence. Missing values and
  // skipped records break the comparison. Check periods four through 32.
  if (c.distinct < 4) return;
  const a = c.values;
  for (let period = 4; period <= Math.min(32, Math.floor(a.length / 3)); period++) {
    let run = 0;
    for (let i = period; i < a.length; i++) {
      run = a[i] === a[i - period] && t.rows[i] - t.rows[i - period] === period ? run + 1 : 0;
      if (run !== 2 * period) continue;
      const start = i + 1 - 3 * period;
      if (new Set(a.slice(start, start + period)).size < 4) continue;
      add({
        state: "review",
        rule: "measurement-cycle",
        title: "Repeating measurement sequence",
        summary: "The same sequence of " + period + " measurements occurs three times consecutively.",
        detail:
          "Check for a duplicated export, a scheduled sequence, repeated conditions or a template. Compare with the original acquisition records.",
        evidence: [0, 1, 2].map((j) => ({
          index: t.index,
          locator: span(t, c, start + j * period, start + (j + 1) * period - 1),
          text: "Copy " + (j + 1) + " of the first matching sequence.",
        })),
      });
      return;
    }
  }
}

function alignedColumns(t: Table, a: Column, u: Table, b: Column, add: Add) {
  if (a.observed !== b.observed || a.observed < 8 || a.distinct < 6 || b.distinct < 6) return;
  const x = a.values,
    y = b.values;
  let low = -1,
    high = -1,
    identical = true;
  for (let i = 0; i < x.length; i++) {
    if (Number.isFinite(x[i]) !== Number.isFinite(y[i])) return;
    if (!Number.isFinite(x[i])) continue;
    if (low === -1 || x[i] < x[low]) low = i;
    if (high === -1 || x[i] > x[high]) high = i;
    if (x[i] !== y[i]) identical = false;
  }
  if (!identical) {
    const dx = x[high] - x[low],
      dy = y[high] - y[low];
    if (!dy) return;
    for (let i = 0; i < x.length; i++) {
      if (!Number.isFinite(x[i])) continue;
      if (Math.abs((x[i] - x[low]) / dx - (y[i] - y[low]) / dy) > 1e-9) return;
    }
  }
  add({
    state: "review",
    rule: identical ? "duplicate-column" : "affine-column",
    title: identical ? "Identical measurement columns" : "Columns linked by a fixed scale and offset",
    summary:
      "All " +
      a.observed +
      " paired numeric entries " +
      (identical
        ? "match exactly."
        : "follow one linear transformation within a billionth of the observed range."),
    detail:
      "Rows were paired by position. Check units, scoring rules, derived variables and repeated exports before treating these as independent measurements.",
    evidence: (
      [
        [t, a],
        [u, b],
      ] as const
    ).map(([data, column]) => ({
      index: data.index,
      locator: span(data, column),
      text: "At least six distinct numeric values. The same row positions contain numeric measurements.",
    })),
  });
}

// Compare only unambiguous heading matches between files. A separate
// identifier or a change in column order cannot conceal a matching profile.
function uniqueColumns(t: Table) {
  const m = new Map<string, Column | null>();
  for (const c of t.columns) m.set(c.key, m.has(c.key) ? null : c);
  return m;
}

function profiles(t: Table, cols: Column[]) {
  return t.rows.map((_, i) => {
    const values = cols.map((c) => c.values[i]);
    if (!values.every(Number.isFinite) || values.every((v) => v === values[0])) return "";
    return values.join("|");
  });
}

function repeated(t: Table, u: Table, add: Add) {
  let left = t.columns,
    right = u.columns;
  if (t !== u) {
    const a = uniqueColumns(t),
      b = uniqueColumns(u);
    left = t.columns.filter((c) => a.get(c.key) && b.get(c.key));
    right = left.map((c) => b.get(c.key)!);
  }
  const width = left.length;
  if (width < 2) return false;
  const x = profiles(t, left),
    y = t === u ? x : profiles(u, right);
  const first = new Map<string, number>();
  for (let i = 0; i < x.length; i++) if (x[i] && !first.has(x[i])) first.set(x[i], i);
  const pairs: [number, number][] = [];
  for (let j = 0; j < y.length; j++) {
    const i = first.get(y[j]);
    if (i === undefined || (t === u && i === j)) continue;
    pairs.push([i, j]);
    first.delete(y[j]);
  }
  if (!pairs.length) return false;
  let longest = 1,
    start = 0,
    run = 1;
  for (let i = 1; i < pairs.length; i++) {
    const [a, b] = pairs[i - 1],
      [c, d] = pairs[i];
    run = t.rows[c] === t.rows[a] + 1 && u.rows[d] === u.rows[b] + 1 ? run + 1 : 1;
    if (run > longest) {
      longest = run;
      start = i - run + 1;
    }
  }
  const minimum = width >= 3 ? 3 : 5;
  if (pairs.length < minimum && width < 4) return false;
  const block = longest >= minimum;
  // A few order-independent matches can be routine with rounded outcomes,
  // ordinal scores and large cohorts. Keep sparse overlaps in context.
  const dense = pairs.length >= 0.1 * Math.min(x.length, y.length);
  const varied = (columns: Column[], rows: number) =>
    columns.some((c) => c.distinct >= Math.min(20, Math.ceil(rows / 3)));
  if (!block && (!varied(left, x.length) || !varied(right, y.length))) return false;
  const review = block || (dense && pairs.length >= minimum);
  const selected = block ? pairs.slice(start, start + longest) : pairs.slice(0, 6);
  function cite(data: Table, cols: Column[], side: 0 | 1) {
    const addresses = selected.map((p) => data.rows[p[side]]);
    const label = block ? addresses[0] + "–" + addresses.at(-1) : addresses.join(", ");
    return {
      index: data.index,
      locator:
        (selected.length === 1 ? "Row " : "Rows ") +
        label +
        " · Columns " +
        cols.map((c) => c.number).join(", "),
      text: block
        ? "Contiguous matching profiles."
        : "Matching row positions in corresponding order. Up to six pairs are shown.",
    };
  }
  add({
    state: review ? "review" : "context",
    rule: block ? "duplicate-block" : "duplicate-records",
    title: block ? "Repeated block of numeric records" : "Matching numeric records",
    summary:
      pairs.length +
      " distinct matching " +
      (pairs.length === 1 ? "profile" : "profiles") +
      " across " +
      width +
      " numeric columns." +
      (block ? " A consecutive block spans " + longest + " rows." : ""),
    detail:
      "Only complete profiles on the selected varying numeric columns were compared. Check declared cohort reuse, repeated visits, rounding, shared controls and export history. Matching measurements cannot establish patient identity.",
    evidence: [cite(t, left, 0), cite(u, right, 1)],
  });
  return (
    t !== u &&
    block &&
    longest === x.length &&
    longest === y.length &&
    width === t.columns.length &&
    width === u.columns.length
  );
}

export function inspectData(files: { name: string; text: string }[]): Report {
  if (!files.length || files.length > 8) throw new Error("Select between one and eight data files.");
  if (files.reduce((n, f) => n + f.text.length, 0) > 8000000)
    throw new Error("Select at most 8,000,000 characters in total.");
  const report: Report = { checked: 0, limited: false, findings: [] };
  const add: Add = (f) => {
    if (report.findings.length < 80) report.findings.push(f);
    else {
      report.limited = true;
      const i = report.findings.findIndex((item) => item.state === "context");
      if (f.state === "review" && i !== -1) report.findings[i] = f;
    }
  };
  const budget = { fields: 0, rows: 0 };
  const tables = files.map((f, index) => table(f.text, index, budget, add));
  report.checked = budget.rows;
  for (const t of tables) for (const c of t.columns) patterns(t, c, add);
  const comparisons: [Table, Table][] = [];
  for (const [i, t] of tables.entries())
    for (const u of tables.slice(i)) {
      const same = repeated(t, u, add);
      if (!same && t.rows.length === u.rows.length && t.rows.length >= 8) comparisons.push([t, u]);
    }
  let pairs = 0,
    work = 0;
  compare: for (const [t, u] of comparisons) {
    for (const a of t.columns)
      for (const b of u.columns) {
        if (t === u && a.number >= b.number) continue;
        if (++pairs > 25000 || (work += t.rows.length) > 8000000) {
          report.limited = true;
          break compare;
        }
        alignedColumns(t, a, u, b, add);
      }
  }
  report.findings.sort((a, b) => Number(b.state === "review") - Number(a.state === "review"));
  return report;
}
