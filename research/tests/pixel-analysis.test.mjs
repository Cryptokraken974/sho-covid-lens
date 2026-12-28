import test from "node:test";
import assert from "node:assert/strict";
import { inspectPixels } from "../app/pixel-analysis.ts";

function image(width, height, seed = 1, intensity = (x, y, n) => n) {
  const name = "Synthetic " + seed;
  const rgba = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      seed = (Math.imul(seed, 1664525) + 1013904223) | 0;
      const value = intensity(x, y, seed >>> 24);
      rgba.set([value, value, value, 255], 4 * (y * width + x));
    }
  return { name, width, height, rgba };
}

function at(source, x, y) {
  return source.rgba[4 * (y * source.width + x)];
}
function paste(source, output, sx, sy, tx, ty, side, flip = false) {
  for (let y = 0; y < side; y++)
    for (let x = 0; x < side; x++) {
      const original = at(source, sx + x, sy + y);
      const value = flip ? Math.round(0.76 * original) + 12 : original;
      const targetX = tx + (flip ? side - 1 - x : x);
      output.rgba.set([value, value, value, 255], 4 * ((ty + y) * output.width + targetX));
    }
}

test("all orientations use full rectangular pixel buffers and retain source coordinates", () => {
  const w = 127,
    h = 85,
    a = image(w, h);
  const variants = [
    ["same orientation", (x, y) => [x, y]],
    ["horizontal reflection", (x, y) => [w - 1 - x, y]],
    ["vertical reflection", (x, y) => [x, h - 1 - y]],
    ["180° rotation", (x, y) => [w - 1 - x, h - 1 - y]],
    ["90° clockwise", (x, y) => [y, h - 1 - x]],
    ["90° counterclockwise", (x, y) => [w - 1 - y, x]],
    ["diagonal reflection", (x, y) => [y, x]],
    ["opposite diagonal", (x, y) => [w - 1 - y, h - 1 - x]],
  ];
  for (const [k, [orientation, pixel]] of variants.entries()) {
    const b = image(k < 4 ? w : h, k < 4 ? h : w, 8, (x, y) => at(a, ...pixel(x, y)));
    const result = inspectPixels([a, b]);
    assert.equal(result.checked, 3);
    assert.equal(result.limited, false);
    assert.equal(result.findings.length, 1);
    const [match] = result.findings;
    assert.equal(match.rule, "panel-identical");
    assert.equal(match.state, k === 0 ? "context" : "review");
    assert.ok(match.summary.includes(orientation), match.summary);
    assert.deepEqual(
      match.evidence.map((p) => [p.index, p.x, p.y, p.width, p.height]),
      [
        [0, 0, 0, w, h],
        [1, 0, 0, b.width, b.height],
      ],
    );
  }
});

test("minor intensity noise and changed contrast yield similarity, never an exact match", () => {
  const a = image(104, 131);
  const b = image(131, 104, 9, (x, y, n) => at(a, y, 130 - x) * 0.62 + 40 + (n - 128) / 25);
  const {
    findings: [match],
  } = inspectPixels([a, b]);
  assert.equal(match.rule, "panel-similar");
  assert.match(match.summary, /clockwise/);
  assert.match(match.summary, /correlation/);
  const copy = { ...a, rgba: Buffer.from(a.rgba) };
  copy.rgba[5]++;
  assert.equal(inspectPixels([a, copy]).findings[0].rule, "panel-similar");
});

test("resized panels use the thumbnail path even when dimensions are not multiples of 64", () => {
  const a = image(129, 97);
  const b = image(258, 194, 71, (x, y) => at(a, x >> 1, y >> 1));
  const {
    findings: [match],
  } = inspectPixels([a, b]);
  assert.equal(match.rule, "panel-similar");
  assert.match(match.detail, /64 × 64/);
  assert.equal(match.evidence[1].height, 194);
});

test("a translated region in one figure returns two distinct boxes over matching pixels", () => {
  const a = image(220, 205);
  const dx = 91,
    dy = 107;
  paste(a, a, 19, 17, 19 + dx, 17 + dy, 64);
  const { checked, findings } = inspectPixels([a]);
  assert.equal(checked, 1);
  assert.equal(findings.length, 1);
  assert.equal(findings[0].rule, "region-match");
  const [first, second] = findings[0].evidence;
  assert.equal(first.index, 0);
  assert.equal(second.index, 0);
  assert.equal(second.x - first.x, dx);
  assert.equal(second.y - first.y, dy);
  assert.ok(first.width >= 23 && first.width <= 64);
  for (let y = 0; y < first.height; y++)
    for (let x = 0; x < first.width; x++) {
      assert.equal(at(a, first.x + x, first.y + y), at(a, second.x + x, second.y + y));
    }
});

test("a reflected patch with changed contrast across figures keeps the original input indices", () => {
  const a = image(178, 181),
    b = image(193, 162, 94);
  paste(a, b, 13, 39, 106, 65, 56, true);
  const { findings, limited } = inspectPixels([a, image(58, 93, 0, () => 255), b]);
  assert.equal(limited, true);
  assert.equal(findings.length, 1);
  assert.equal(findings[0].rule, "region-match");
  assert.match(findings[0].summary, /horizontal reflection/);
  const [first, second] = findings[0].evidence;
  assert.deepEqual([first.index, second.index], [0, 2]);
  assert.equal(first.x + second.x + first.width, 13 + 106 + 56);
  assert.equal(second.y - first.y, 65 - 39);
});

test("independent content, common grid lines, transparent and low-information inputs are suppressed", () => {
  const distinct = [image(170, 170, 7), image(170, 170, 8), image(170, 170, 9)];
  assert.deepEqual(inspectPixels(distinct), { checked: 6, limited: false, findings: [] });
  const hidden = image(150, 150);
  for (let i = 3; i < hidden.rgba.length; i += 4) hidden.rgba[i] = 0;
  for (const candidate of [
    hidden,
    image(127, 75, 7, () => 255),
    image(127, 75, 1, (x) => x),
    image(104, 78, 3, (x, y) => (x === 20 || y === 15 ? 0 : 255)),
  ]) {
    assert.deepEqual(inspectPixels([candidate, candidate]), { checked: 0, limited: true, findings: [] });
  }
  const axes = (x, y, n) => (x % 21 && y % 37 ? n : 35);
  assert.deepEqual(inspectPixels([image(277, 162, 29, axes), image(277, 162, 88, axes)]).findings, []);
});

test("bounds are explicit and truncation is visible", () => {
  assert.deepEqual(inspectPixels([]), { checked: 0, limited: false, findings: [] });
  assert.throws(() => inspectPixels([image(641, 30)]), /640/);
  assert.throws(() => inspectPixels([{ ...image(16, 16), width: 15 }]), /RGBA/);
  const many = Array.from({ length: 13 }, (_, i) => image(65, 65, i));
  const { checked, limited, findings } = inspectPixels(many);
  assert.equal(checked, 78);
  assert.equal(limited, true);
  assert.deepEqual(findings, []);
});
