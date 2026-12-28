// Inspect only the necessary OOXML parts in memory. Never unpack files onto
// disk, fetch relationship URLs, evaluate cells or expose workbook contents.
import type { inspectData } from "./data-analysis";

type Report = ReturnType<typeof inspectData>;
type Evidence = Report["findings"][number]["evidence"][number];
type Budget = { bytes: number; tags: number; work: number; links: number };
type Part = { offset: number; packed: number; size: number; method: number; crc: number };
type Cell = {
  ref: string;
  row: number;
  col: number;
  sheet: number;
  formula: string;
  dependents: Cell[];
  previous?: Cell;
  reached?: boolean;
};
const MB = 1024 * 1024;
const decoder = new TextDecoder("utf-8", { fatal: true });
const crcTable = Uint32Array.from({ length: 256 }, (_, value) => {
  for (let i = 0; i < 8; i++) value = value & 1 ? (value >>> 1) ^ 0xedb88320 : value >>> 1;
  return value;
});
class WorkbookError extends Error {}
function check(ok: unknown, reason = "Invalid or unsupported XLSX archive."): asserts ok {
  if (!ok) throw new WorkbookError(reason);
}

async function archive(file: File, budget: Budget) {
  const buffer = await file.arrayBuffer();
  const view = new DataView(buffer);
  const u16 = (i: number) => view.getUint16(i, true);
  const u32 = (i: number) => view.getUint32(i, true);
  const nameAt = (i: number, n: number) => decoder.decode(new Uint8Array(buffer, i, n));
  // Single-disk ZIP, no encryption or ZIP64. Locate the central directory
  // without trusting filenames or following any on-disk links.
  let end = buffer.byteLength - 22;
  const min = Math.max(0, end - 65535);
  while (end >= min && (u32(end) !== 0x06054b50 || end + 22 + u16(end + 20) !== buffer.byteLength))
    end--;
  check(end >= min && !u16(end + 4) && !u16(end + 6));
  const count = u16(end + 10);
  let p = u32(end + 16);
  check(count <= 1024 && count === u16(end + 8) && p + u32(end + 12) === end);
  const central = p;
  const parts = new Map<string, Part>();
  for (let i = 0; i < count; i++) {
    check(u32(p) === 0x02014b50 && !(u16(p + 8) & 1) && !u16(p + 34));
    const length = u16(p + 28);
    check(length > 0 && length <= 512);
    const name = nameAt(p + 46, length);
    check(!parts.has(name) && !/(?:^\/|[\\:\0]|(?:^|\/)\.\.?(?:\/|$))/.test(name));
    check(
      !/(?:vbaProject|macrosheets|externalLinks)/i.test(name),
      "Use a macro-free XLSX export without external workbook links.",
    );
    const offset = u32(p + 42),
      method = u16(p + 10),
      packed = u32(p + 20),
      size = u32(p + 24),
      crc = u32(p + 16);
    check(offset < central && (method === 0 || method === 8));
    parts.set(name, { offset, method, packed, size, crc });
    p += 46 + length + u16(p + 30) + u16(p + 32);
    check(p <= end);
  }
  check(p === end);
  return async (name: string, root: string) => {
    const part = parts.get(name);
    check(part, "A required XLSX component is missing.");
    const { offset, packed, size, method, crc } = part;
    check(u32(offset) === 0x04034b50 && u16(offset + 8) === method && !(u16(offset + 6) & 1));
    const length = u16(offset + 26);
    const start = offset + 30 + length + u16(offset + 28);
    check(start + packed <= central && nameAt(offset + 30, length) === name);
    check(
      size <= 16 * MB && (budget.bytes += size) <= 32 * MB,
      "Reduce the workbook size. Each XML part may occupy up to 16 MiB and all inspected parts up to 32 MiB.",
    );
    let data: Uint8Array;
    if (method === 0) {
      check(packed === size);
      data = new Uint8Array(buffer, start, size);
    } else {
      const stream = new Blob([buffer.slice(start, start + packed)])
        .stream()
        .pipeThrough(new DecompressionStream("deflate-raw"))
        .getReader();
      data = new Uint8Array(size);
      let used = 0;
      try {
        while (true) {
          const { value, done } = await stream.read();
          if (done) break;
          check(used + value.byteLength <= size);
          data.set(value, used);
          used += value.byteLength;
        }
      } finally {
        await stream.cancel().catch(() => {});
      }
      check(used === size);
    }
    let sum = 0xffffffff;
    for (const byte of data) sum = (sum >>> 8) ^ crcTable[(sum ^ byte) & 255];
    check(~sum >>> 0 === crc, "Workbook ZIP checksum failed.");
    const xml = decoder.decode(data);
    check(!/<!\s*(?:DOCTYPE|ENTITY)|<\?xml-stylesheet/i.test(xml), "Unsupported XML declarations.");
    // A very small XML tag still costs a full DOM node or attribute.
    for (let i = xml.indexOf("<"); i >= 0; i = xml.indexOf("<", i + 1))
      check(++budget.tags <= 1500000, "The selected XML contains too many tags.");
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    check(
      doc.documentElement.localName === root && !doc.getElementsByTagNameNS("*", "parsererror").length,
      "A workbook XML component is malformed.",
    );
    return doc;
  };
}

function elements(doc: Document, tag: string) {
  return Array.from(doc.getElementsByTagNameNS("*", tag));
}
function position(s: string) {
  const m = /^\$?([A-Z]{1,3})\$?([1-9]\d{0,6})$/i.exec(s);
  if (!m) return;
  let col = 0;
  for (const c of m[1].toUpperCase()) col = col * 26 + c.charCodeAt(0) - 64;
  const row = Number(m[2]);
  if (col <= 16384 && row <= 1048576) return { row, col };
}
function address(sheet: number, row: number, col: number) {
  return (sheet * 1048576 + row - 1) * 16384 + col - 1;
}

// Parse ordinary A1 references and rectangular ranges. The graph describes
// possible dependencies. Branches, spilled arrays and named or dynamic
// references cannot be resolved by evaluating formulas here.
function trace(
  cells: Map<number, Cell>,
  sheets: Map<string, number>,
  index: number,
  budget: Budget,
  report: Report,
) {
  const queue: Cell[] = [];
  for (const c of cells.values()) {
    const literalFree = c.formula.replace(/"(?:[^"]|"")*"/g, "");
    if (
      /\b(?:RAND|RANDBETWEEN|RANDARRAY)\s*\(/i.test(literalFree.replace(/'(?:[^']|''){1,64}'!/g, ""))
    ) {
      c.reached = true;
      queue.push(c);
    }
    c.formula = literalFree;
  }
  const sources = queue.length;
  if (!sources) return;
  const refs =
    /(?<![\p{L}\d_.!$:#\]])(?:(?:'((?:[^']|''){1,64})'|([\p{L}\d_.]+))!)?(\$?[A-Z]{1,3}\$?[1-9]\d{0,6})(?:\s*:\s*(\$?[A-Z]{1,3}\$?[1-9]\d{0,6}))?(?![\p{L}\d_.!$:#]|\s*\()/giu;
  outer: for (const c of cells.values()) {
    if (c.reached) continue;
    if (/\[|\]|#|\b(?:INDIRECT|OFFSET)\s*\(/i.test(c.formula)) {
      report.limited = true;
      continue;
    }
    let ranges = 0;
    for (const m of c.formula.matchAll(refs)) {
      const name = m[1]?.replace(/''/g, "'") ?? m[2];
      const sheet = name ? sheets.get(name.toUpperCase()) : c.sheet;
      const a = position(m[3]),
        b = m[4] ? position(m[4]) : a;
      if (sheet === undefined || !a || !b) {
        report.limited = true;
        continue;
      }
      if (m[4]) ranges++;
      const area = (Math.abs(b.col - a.col) + 1) * (Math.abs(b.row - a.row) + 1);
      if (area > 250000) {
        report.limited = true;
        continue;
      }
      if ((budget.work += area) > 2000000) {
        report.limited = true;
        break outer;
      }
      for (let row = Math.min(a.row, b.row); row <= Math.max(a.row, b.row); row++)
        for (let col = Math.min(a.col, b.col); col <= Math.max(a.col, b.col); col++) {
          const parent = cells.get(address(sheet, row, col));
          if (!parent || parent === c) continue;
          if (++budget.links > 200000) {
            report.limited = true;
            break outer;
          }
          parent.dependents.push(c);
        }
    }
    if (ranges !== c.formula.split(":").length - 1) report.limited = true;
  }
  for (let i = 0; i < queue.length; i++) {
    for (const d of queue[i].dependents)
      if (!d.reached) {
        d.reached = true;
        d.previous = queue[i];
        queue.push(d);
      }
  }
  const downstream = queue.length - sources;
  const path: Cell[] = [];
  if (downstream) {
    for (let c: Cell | undefined = queue.at(-1); c; c = c.previous) path.push(c);
    path.reverse();
  } else path.push(...queue.slice(0, 8));
  const evidence: Evidence[] = [];
  for (const [i, c] of path.entries()) {
    if (i >= 11 && i < path.length - 1) continue;
    evidence.push({
      index,
      locator: "Sheet " + (c.sheet + 1) + " · " + c.ref,
      text: !c.previous
        ? "Random function in a formula."
        : i > 11
          ? "Later dependent formula. Intermediate steps omitted."
          : "Formula references the preceding cell directly or through a range.",
    });
  }
  report.findings.push({
    state: "review",
    rule: downstream ? "random-dependency" : "random-formula",
    title: downstream ? "Formulas reference random inputs" : "Random functions in a workbook",
    summary:
      sources +
      " " +
      (sources === 1 ? "formula contains" : "formulas contain") +
      " a random function. " +
      (downstream
        ? downstream +
          " downstream formula " +
          (downstream === 1 ? "cell was" : "cells were") +
          " linked. One example path is shown."
        : "No downstream references were resolved. Up to eight sources are shown."),
    detail:
      "Check planned randomization, imputation and simulation against the original analysis. References show possible dependencies. They cannot establish which branches ran or whether values reached the published results.",
    evidence,
  });
}

async function inspect(file: File, index: number, budget: Budget, report: Report) {
  const read = await archive(file, budget);
  const types = elements(await read("[Content_Types].xml", "Types"), "Override");
  check(
    types.some(
      (t) =>
        t.getAttribute("PartName") === "/xl/workbook.xml" &&
        t.getAttribute("ContentType") ===
          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ) && !types.some((t) => /macro|vbaProject/i.test(t.getAttribute("ContentType") || "")),
    "Select a macro-free XLSX workbook.",
  );
  const workbook = await read("xl/workbook.xml", "workbook");
  const rels = await read("xl/_rels/workbook.xml.rels", "Relationships");
  const targets = new Map<string, string>();
  for (const link of elements(rels, "Relationship")) {
    if (!link.getAttribute("Type")?.endsWith("/worksheet")) continue;
    const target = link.getAttribute("Target") || "";
    const id = link.getAttribute("Id");
    check(
      id &&
        !targets.has(id) &&
        (link.getAttribute("TargetMode") || "Internal") === "Internal" &&
        /^(?:\/xl\/)?worksheets\/[a-zA-Z0-9._-]+\.xml$/.test(target),
      "Unsupported worksheet relationship.",
    );
    targets.set(id, target.startsWith("/") ? target.slice(1) : "xl/" + target);
  }
  const names = new Map<string, number>();
  const cells = new Map<number, Cell>();
  const sheets = elements(workbook, "sheet");
  check(sheets.length > 0 && sheets.length <= 128, "Use a workbook with 1–128 sheets.");
  if (elements(workbook, "definedName").length) report.limited = true;
  for (const [sheet, s] of sheets.entries()) {
    const id = Array.from(s.attributes).find((a) => a.localName === "id")?.value;
    const target = id && targets.get(id);
    const name = s.getAttribute("name")?.toUpperCase();
    check(name && !names.has(name));
    names.set(name, sheet);
    if (!target) {
      report.limited = true;
      continue;
    }
    const doc = await read(target, "worksheet");
    for (const f of elements(doc, "f")) {
      const cell = f.parentElement;
      if (cell?.localName !== "c") continue;
      check(++report.checked <= 50000, "Select up to 50,000 formula cells in total.");
      const ref = cell.getAttribute("r") || "";
      const pos = position(ref);
      const formula = f.textContent || "";
      if ((f.getAttribute("t") || "normal") !== "normal") report.limited = true;
      if (!pos || !formula || formula.length > 8192) {
        report.limited = true;
        continue;
      }
      const key = address(sheet, pos.row, pos.col);
      check(!cells.has(key), "Duplicate worksheet cell address.");
      cells.set(key, { ...pos, ref, formula, sheet, dependents: [] });
    }
  }
  trace(cells, names, index, budget, report);
}

export async function inspectWorkbooks(files: File[]): Promise<Report> {
  if (!files.length || files.length > 8) throw new Error("Select between one and eight XLSX files.");
  if (files.reduce((n, f) => n + f.size, 0) > 16 * MB)
    throw new Error("Select up to 16 MiB of XLSX files in total.");
  const report: Report = { checked: 0, limited: false, findings: [] };
  const budget = { bytes: 0, tags: 0, work: 0, links: 0 };
  for (const [i, file] of files.entries()) {
    try {
      await inspect(file, i, budget, report);
    } catch (e) {
      throw new Error(
        "Workbook " +
          (i + 1) +
          ". " +
          (e instanceof WorkbookError
            ? e.message
            : "Could not read the file. Use a valid UTF-8 XLSX export and a browser with raw Deflate support."),
      );
    }
  }
  return report;
}
