import test from "node:test";
import assert from "node:assert/strict";
import { inspectData } from "../app/data-analysis.ts";

const inspect = (...texts) =>
  inspectData(texts.map((text) => ({ name: "PRIVATE-identifier.csv", text })));
const find = (result, rule) => result.findings.find((x) => x.rule === rule);
const trial =
  "subject_id,age,bp,weight\n101,27,120,56.8\n102,50,128,60.1\n103,42,110,66.4\n104,39,136,83.5\n";
const values = [88, 28, 44, 33, 83, 60, 74, 45, 91, 29, 77];
function pair(other, source = values) {
  return ["a,b", ...source.map((v, i) => [v, other(v, i)].join(","))].join("\n");
}

test("matches blocks despite changed identifiers and benign CSV number formatting", () => {
  const text = trial + "201,27,120,56.80\n202,5e1,128,60.1\n203,42,110,66.4\n";
  const result = inspect(text);
  assert.equal(result.checked, 7);
  assert.equal(result.limited, false);
  const f = find(result, "duplicate-block");
  assert.equal(f.state, "review");
  assert.deepEqual(
    f.evidence.map((e) => e.locator),
    ["Rows 2–4 · Columns 2, 3, 4", "Rows 6–8 · Columns 2, 3, 4"],
  );
  assert.deepEqual(
    f.evidence.map((e) => e.index),
    [0, 0],
  );
  assert.match(f.detail, /shared controls/);
});

test("compares CSV and TSV across studies by named columns and handles quoted logical rows", () => {
  const other =
    '\uFEFFWeight\tAge\tpatientID\tbp\tnote\r\n56.8\t27\t1\t120\t"a,\r\nb"\r\n60.1\t50\t2\t128\t"a\t""b"""\r\n66.4\t42\t3\t110\tc\r\n83.5\t39\t4\t136\t';
  const result = inspect(trial, other);
  assert.equal(result.checked, 8);
  const f = find(result, "duplicate-block");
  assert.deepEqual(
    f.evidence.map((e) => e.index),
    [0, 1],
  );
  assert.equal(f.evidence[1].locator, "Rows 2–5 · Columns 2, 4, 1");
});

test("shuffled shared profiles use paired positions, without implying contiguous copies", () => {
  const rows = trial.trim().split("\n");
  const shuffled = [rows[0], rows[2], rows[4], rows[3], rows[1]].join("\n");
  const f = find(inspect(trial, shuffled), "duplicate-records");
  assert.match(f.evidence[0].locator, /3, 5, 4, 2/);
  assert.match(f.evidence[1].locator, /2, 3, 4, 5/);
  assert.equal(f.state, "review");
});

test("a single common four-field profile is context only", () => {
  const text = "a,b,c,d\n1,11,101,44\n2,22,202,45\n3,33,303,46\n2,22,202,45\n";
  const f = find(inspect(text), "duplicate-records");
  assert.equal(f.state, "context");
  assert.match(f.evidence[0].locator, /Row 3 /);
  assert.match(f.evidence[1].locator, /Row 5 /);
});

test("repeated categories, identifiers, incomplete profiles and missing rows do not establish reuse", () => {
  const base = "patient_id,arm,dose,event,patient_no,visit\n";
  const mostlyIds =
    base +
    Array.from({ length: 24 }, (_, i) => [i + 1, (i % 3) + 1, i % 2, i % 2, i * 10, i].join(",")).join(
      "\n",
    );
  assert.deepEqual(inspect(mostlyIds, mostlyIds).findings, []);
  assert.deepEqual(inspect(trial, trial.replace("60.1", "").replace("56.8", "NA")).findings, []);
  assert.deepEqual(inspect(trial, trial.replace("age,bp", "age,age")).findings, []);
  assert.deepEqual(inspect("a,b\n1,1\n2,2\n3,3\n4,4\n5,5\n1,1\n2,2\n3,3\n4,4\n5,5").findings, []);
});

test("detects transformed and identical columns, including negative scales and unrelated headings", () => {
  assert.equal(find(inspect(pair((v) => v)), "duplicate-column").state, "review");
  const result = inspect(pair((v) => 3.75 - 2.125 * v));
  const f = find(result, "affine-column");
  assert.match(f.summary, /11 paired/);
  assert.equal(f.evidence[1].locator, "Rows 2–12 · Column 2");
  assert.match(f.detail, /units/);
  const cross = find(
    inspect("baseline\n" + values.join("\n"), "post\n" + values.map((x) => 2 * x + 1).join("\n")),
    "affine-column",
  );
  assert.deepEqual(
    cross.evidence.map((e) => e.index),
    [0, 1],
  );
});

test("guards against weak affine correlations, mismatched positions, imprecise numbers and tiny samples", () => {
  assert.deepEqual(inspect(pair((v, i) => (i === 4 ? v + 0.001 : v))).findings, []);
  assert.deepEqual(inspect(pair((v, i) => (i === 5 ? "" : v))).findings, []);
  assert.deepEqual(inspect(pair((v) => v, values.slice(0, 7))).findings, []);
  assert.deepEqual(inspect(pair((v) => v + "876543210123456789")).findings, []);
  assert.deepEqual(inspect(pair(() => "-")).findings, []);
  assert.deepEqual(inspect(pair(() => 42)).findings, []);
});

test("flags only literal formula calls and never emits values, headers, file names or formulas", () => {
  const secret = "PRIVATE-identifier";
  const result = inspect(
    'patient,PRIVATE-identifier\r\n1,"=NORM.INV(RAND(),76812,547)"\r\n2,"=_xlfn.RANDARRAY(4,4)"\r\n3,"=randbetween(67,89)"\r\n4,"=""RAND()"""\r\n5,BRAND()\r\n6,=BRAND()\r\n7,\'=RAND()\r\n8,=2+2\r\n',
  );
  const f = find(result, "random-formula");
  assert.equal(f.evidence.length, 3);
  assert.equal(f.evidence[0].locator, "Row 2 · Column 2");
  assert(!JSON.stringify(result).includes(secret));
  assert.doesNotMatch(JSON.stringify(result), /NORM|\.csv|76812|RANDARRAY|547|xlfn/);
  const sensitive = inspect(
    pair((v) => v + 715928),
    pair((v) => v + 715928),
  );
  assert(sensitive.findings.length);
  assert.doesNotMatch(JSON.stringify(sensitive), /7159|PRIVATE/);
});

test("counts all random function cells while sampling locations", () => {
  const f = find(inspect("a\n" + "=RAND()\n".repeat(12)), "random-formula");
  assert.equal(f.evidence.length, 5);
  assert.match(f.summary, /12 formula/);
});

test("detects repeating cycles with offset and ignores missing or low-diversity sequences", () => {
  const sequence = "7\n2\n6\n4\n5\n";
  const f = find(inspect("a\n11\n" + sequence.repeat(3)), "measurement-cycle");
  assert.equal(f.evidence[0].locator, "Rows 3–7 · Column 1");
  assert.equal(f.evidence[2].locator, "Rows 13–17 · Column 1");
  assert.deepEqual(inspect("a\n" + (sequence + "\n").repeat(3)).findings, []);
  assert.deepEqual(inspect("a\n" + (sequence + "NA\n").repeat(3)).findings, []);
  assert.deepEqual(inspect("a\n" + "1\n2\n3\n".repeat(12)).findings, []);
});

test("restricts digit screening to sufficiently varied uniform precision and reports context", () => {
  const file = (char, count = 120) =>
    "measurement\n" + Array.from({ length: count }, (_, i) => i + ".1" + char).join("\n");
  const r = inspect(file("7"));
  assert.equal(find(r, "terminal-digit").state, "context");
  assert.deepEqual(inspect(file("0")).findings, []);
  assert.deepEqual(inspect(file("7", 99)).findings, []);
  assert.deepEqual(inspect(file("7") + "\n120.5").findings, []);
  assert.deepEqual(inspect(file("")).findings, []);
});

test("rejects malformed, binary or empty files with safe position-only errors", () => {
  for (const text of [
    "",
    "header",
    "a,b\n2",
    "1,2\n3,4",
    'a\n"\0',
    'a\n"PRIVATE',
    'a\np"PRIVATE',
    'a\n"p"PRIVATE',
  ]) {
    assert.throws(
      () => inspect(trial, text),
      (e) => e.message.startsWith("File 2, row") && !e.message.includes("PRIVATE"),
    );
  }
});

test("enforces input, work and finding limits", () => {
  assert.throws(() => inspect(), /eight/);
  assert.throws(() => inspect(...Array(9).fill(trial)), /eight/);
  assert.throws(() => inspect("x".repeat(8000001)), /8,000,000/);
  assert.throws(() => inspect("x\n" + "a".repeat(16385)), /16,384/);
  assert.throws(() => inspect("x\n" + "1\n".repeat(50001)), /50,000/);
  assert.throws(() => inspect("x,".repeat(128) + "x\n"), /128/);
  const line = Array(128).fill("a").join(",");
  assert.throws(() => inspect((line + "\n").repeat(4000)), /500,000/);
  const data = Array.from({ length: 9 }, (_, i) =>
    Array(128)
      .fill(i ? i : "a")
      .join(","),
  ).join("\n");
  const many = inspect(data, data);
  assert.equal(many.findings.length, 80);
  assert.equal(many.limited, true);
});

test("sparse unordered overlap stays in context and repeated low-cardinality scores are suppressed", () => {
  const header = "age,weight,bp\n";
  const cohort = (offset) => {
    const rows = Array.from({ length: 64 }, (_, i) => [
      offset + i,
      offset + 31 + i * i,
      offset + 17 + (i % 8),
    ]);
    return [rows[1], rows[3], rows[2], ...rows.slice(4)];
  };
  const x = cohort(0),
    y = cohort(2000);
  [y[10], y[21], y[43]] = [x[1], x[4], x[2]];
  const sparse = inspect(header + x.join("\n"), header + y.join("\n"));
  assert.equal(find(sparse, "duplicate-records").state, "context");
  const scores = Array.from({ length: 45 }, (_, i) => [
    i % 3,
    Math.floor(i / 3) % 3,
    Math.floor(i / 9) % 3,
  ]);
  const sparseScores = inspect(header + scores.join("\n"), header + scores.reverse().join("\n"));
  assert.equal(find(sparseScores, "duplicate-records"), undefined);
});
