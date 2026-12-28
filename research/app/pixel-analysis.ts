/** Local image screening. Coordinates refer to the submitted RGBA rasters.
 * A match describes pixels, never the cause, intention or validity of their use.
 * No external libraries, services, metadata, source paths or DOM are needed.
 */
export type PixelImage = {
  name: string;
  width: number;
  height: number;
  rgba: Uint8ClampedArray | Uint8Array;
};
type Box = { index: number; x: number; y: number; width: number; height: number; text: string };
type Finding = {
  rule: string;
  state: "review" | "context";
  title: string;
  summary: string;
  detail: string;
  evidence: Box[];
};
type Raster = PixelImage & { index: number; gray: Uint8Array; thumb: Uint8Array };
type Anchor = { image: Raster; x: number; y: number; offset: number };
type Transform = { name: string; dx: number; dy: number; origin: number; swap: boolean };

const MAX_IMAGES = 12;
const THUMB = 64;
const REGION_RADII = [11, 15, 23, 31, 47, 63, 95, 127];
const MAX_ANCHORS = 12000;
const MAX_CANDIDATES = 512;
const MAX_BUCKET = 8;

// Source horizontal and vertical increments in a target's coordinate system.
const transforms: [string, number, number, number, number][] = [
  ["same orientation", 1, 0, 0, 1],
  ["horizontal reflection", -1, 0, 0, 1],
  ["vertical reflection", 1, 0, 0, -1],
  ["180° rotation", -1, 0, 0, -1],
  ["90° clockwise rotation", 0, 1, -1, 0],
  ["90° counterclockwise rotation", 0, -1, 1, 0],
  ["diagonal reflection", 0, 1, 1, 0],
  ["opposite diagonal reflection", 0, -1, -1, 0],
];
function orientations(width: number, height: number): Transform[] {
  return transforms.map(([name, xx, xy, yx, yy]) => ({
    name,
    dx: xx + xy * width,
    dy: yx + yy * width,
    swap: !xx,
    origin: (xx + yx < 0 ? width - 1 : 0) + (xy + yy < 0 ? (height - 1) * width : 0),
  }));
}
function prepare(input: PixelImage, index: number): Raster {
  const { width: w, height: h, rgba } = input;
  if (
    !Number.isInteger(w) ||
    !Number.isInteger(h) ||
    Math.min(w, h) < 1 ||
    Math.max(w, h) > 640 ||
    rgba.length !== 4 * w * h
  )
    throw new Error("Provide RGBA pixels up to 640 × 640 per image.");
  const gray = new Uint8Array(w * h);
  // Composite transparency over white before comparing visible intensity.
  for (let i = 0, p = 0; i < gray.length; i++, p += 4) {
    const y = (54 * rgba[p] + 183 * rgba[p + 1] + 19 * rgba[p + 2]) / 256;
    gray[i] = Math.round(255 + ((y - 255) * rgba[p + 3]) / 255);
  }
  // Area-weighted averages preserve the same scale on fractional pixel boundaries.
  // Compute overlap in integer units of 1/THUMB source pixel.
  const thumb = new Uint8Array(THUMB * THUMB);
  for (let y = 0; y < THUMB; y++) {
    const top = y * h,
      bottom = top + h;
    for (let x = 0; x < THUMB; x++) {
      const left = x * w,
        right = left + w;
      let sum = 0;
      for (let j = Math.floor(top / THUMB); j * THUMB < bottom; j++) {
        const dy = Math.min(bottom, (j + 1) * THUMB) - Math.max(top, j * THUMB);
        for (let i = Math.floor(left / THUMB); i * THUMB < right; i++) {
          const dx = Math.min(right, (i + 1) * THUMB) - Math.max(left, i * THUMB);
          sum += gray[j * w + i] * dx * dy;
        }
      }
      thumb[y * THUMB + x] = Math.round(sum / (w * h));
    }
  }
  return { ...input, index, gray, thumb };
}

// Pearson correlation is invariant to positive linear intensity adjustments.
// Only nominated windows reach the full pixel pass. Negative or flat matches
// are rejected. A high correlation does not imply a probability of misconduct.
function score(
  a: Uint8Array,
  offsetA: number,
  stride: number,
  b: Uint8Array,
  offsetB: number,
  t: Transform,
  w: number,
  h: number,
  minSd: number,
) {
  let aa = 0,
    bb = 0,
    ab = 0,
    sa = 0,
    sb = 0;
  for (let y = 0; y < h; y++) {
    let i = offsetA + y * stride,
      j = offsetB + y * t.dy;
    for (let x = 0; x < w; x++, i++, j += t.dx) {
      const u = a[i],
        v = b[j];
      sa += u;
      sb += v;
      aa += u * u;
      bb += v * v;
      ab += u * v;
    }
  }
  const n = w * h;
  const va = aa - (sa * sa) / n,
    vb = bb - (sb * sb) / n;
  if (Math.min(va, vb) < minSd * minSd * n) return 0;
  return Math.min(1, (ab - (sa * sb) / n) / Math.sqrt(va * vb));
}

// Require variation in both directions. Small matches need texture across all
// quadrants to suppress isolated marks, axes, blank corners and repeated text.
function textured(img: Raster, left = 0, top = 0, w = img.width, h = img.height, local = false) {
  const q = [0, 0, 0, 0],
    threshold = local ? 6 : 3;
  const bins = new Uint32Array(32);
  let count = 0,
    xEdges = 0,
    yEdges = 0;
  for (let y = 1; y < h; y++) {
    let i = (top + y) * img.width + left + 1;
    for (let x = 1; x < w; x++, i++) {
      const value = img.gray[i];
      bins[value >> 3]++;
      const dx = Math.abs(value - img.gray[i - 1]) >= threshold;
      const dy = Math.abs(value - img.gray[i - img.width]) >= threshold;
      if (dx) xEdges++;
      if (dy) yEdges++;
      if (dx && dy) {
        q[Number(y >= h / 2) * 2 + Number(x >= w / 2)]++;
        count++;
      }
    }
  }
  const n = (w - 1) * (h - 1);
  if (!local)
    return (
      count >= Math.max(14, n * 0.0008) &&
      Math.min(xEdges, yEdges) >= Math.max(20, Math.min(350, n * 0.004))
    );
  return (
    q.every((v) => v >= n * 0.018) &&
    count >= n * 0.16 &&
    bins.filter((v) => v >= n * 0.01).length >= 6 &&
    Math.max(...bins) < n * 0.55
  );
}
function identical(a: Raster, b: Raster, t: Transform) {
  for (let y = 0; y < a.height; y++) {
    let i = 4 * y * a.width,
      j = 4 * (t.origin + y * t.dy);
    for (let x = 0; x < a.width; x++, i += 4, j += 4 * t.dx) {
      for (let c = 0; c < 4; c++) if (a.rgba[i + c] !== b.rgba[j + c]) return false;
    }
  }
  return true;
}
function box(img: Raster, x = 0, y = 0, width = img.width, height = img.height): Box {
  return {
    index: img.index,
    x,
    y,
    width,
    height,
    text: img.name + " · " + width + " × " + height + " px at (" + x + ", " + y + ")",
  };
}
function similarity(value: number, orientation: string) {
  return "Luminance correlation " + value.toFixed(4) + " · " + orientation + ".";
}

const thumbOrientations = orientations(THUMB, THUMB);
function panels(a: Raster, b: Raster, ts: Transform[]): Finding | undefined {
  let best: Finding | undefined,
    bestScore = 0;
  for (const [k, t] of ts.entries()) {
    const w = t.swap ? b.height : b.width,
      h = t.swap ? b.width : b.height;
    if (Math.abs((w * a.height) / (h * a.width) - 1) > 0.02) continue;
    const scaled = a.width !== w || a.height !== h;
    let r: number;
    if (scaled) {
      const s = thumbOrientations[k];
      r = score(a.thumb, 0, THUMB, b.thumb, s.origin, s, THUMB, THUMB, 3);
    } else {
      r = score(a.gray, 0, a.width, b.gray, t.origin, t, a.width, a.height, 5);
    }
    if (r < 0.993 || r < bestScore) continue;
    const exact = !scaled && identical(a, b, t);
    if (!exact && r === bestScore) continue;
    const unaltered = exact && !k;
    best = {
      state: unaltered ? "context" : "review",
      rule: exact ? "panel-identical" : "panel-similar",
      title: unaltered
        ? "Identical rendered images"
        : exact
          ? "Matching pixels after reorientation"
          : "Similar figure content",
      summary: exact ? "All submitted RGBA pixels match · " + t.name + "." : similarity(r, t.name),
      detail:
        (scaled
          ? "Compared 64 × 64 intensity previews. "
          : exact
            ? "Compared the supplied rasters. "
            : "Compared image intensity, which can hide color changes. ") +
        "Check the captions, reused controls, source citations and original files. The same file may have been supplied twice.",
      evidence: [box(a), box(b)],
    };
    bestScore = r;
    if (exact) break;
  }
  return best;
}

// Translation-independent anchors at local maxima of contrast. A single
// peak per neighbourhood avoids a quadratic search over all possible boxes.
function anchors(image: Raster) {
  const { gray, width: w, height: h } = image;
  const result: Anchor[] = [];
  const salience = new Uint16Array(gray.length);
  for (let i = w + 1; i < gray.length - w - 1; i++) {
    salience[i] =
      Math.abs(gray[i - 1] - gray[i + 1]) +
      Math.abs(gray[i - w] - gray[i + w]) +
      Math.abs(gray[i - w - 1] - gray[i + w + 1]) +
      Math.abs(gray[i - w + 1] - gray[i + w - 1]);
  }
  const margin = REGION_RADII[0];
  for (let y = margin; y < h - margin; y++) {
    candidate: for (let x = margin; x < w - margin; x++) {
      const offset = y * w + x,
        value = salience[offset];
      if (value < 48) continue;
      for (let j = -3; j <= 3; j++)
        for (let i = -3; i <= 3; i++) {
          if ((i || j) && salience[offset + j * w + i] >= value) continue candidate;
        }
      result.push({ image, x, y, offset });
      if (result.length >= MAX_ANCHORS) return result;
    }
  }
  return result;
}

// Deterministic comparisons of nearby tones. Candidate hash collisions alone
// never produce a finding. Recheck the nominated area pixel by pixel.
function offsets(t: Transform) {
  const positions = new Int32Array(48);
  let seed = 7121;
  function next() {
    seed = (Math.imul(seed, 1664525) + 1013904223) | 0;
    return ((seed >>> 8) % 19) - 9;
  }
  for (let k = 0; k < positions.length; k++) positions[k] = next() * t.dx + next() * t.dy;
  return positions;
}
function signature(point: Anchor, offsets: Int32Array) {
  const gray = point.image.gray,
    i = point.offset;
  let key = 0;
  for (let k = 0; k < offsets.length; k += 2)
    key = (key << 1) | Number(gray[i + offsets[k]] > gray[i + offsets[k + 1]]);
  return key;
}
function region(a: Anchor, b: Anchor, t: Transform, previous?: Finding): Finding | undefined {
  const first = a.image,
    second = b.image;
  const distance = first === second ? Math.max(Math.abs(a.x - b.x), Math.abs(a.y - b.y)) : Infinity;
  let match = previous;
  for (const radius of REGION_RADII) {
    const side = radius * 2 + 1;
    if (
      side > distance ||
      a.x < radius ||
      a.y < radius ||
      b.x < radius ||
      b.y < radius ||
      a.x + radius >= first.width ||
      a.y + radius >= first.height ||
      b.x + radius >= second.width ||
      b.y + radius >= second.height
    )
      break;
    if (side <= (previous?.evidence[0].width ?? 0)) continue;
    const r = score(
      first.gray,
      a.offset - radius * (first.width + 1),
      first.width,
      second.gray,
      b.offset - radius * (t.dx + t.dy),
      t,
      side,
      side,
      8,
    );
    if (r < 0.995) break;
    if (
      !textured(first, a.x - radius, a.y - radius, side, side, true) ||
      !textured(second, b.x - radius, b.y - radius, side, side, true)
    )
      break;
    const crop = (point: Anchor) => box(point.image, point.x - radius, point.y - radius, side, side);
    match = {
      state: "review",
      rule: "region-match",
      title: first === second ? "Repeated area in one image" : "Matching areas across images",
      summary: similarity(r, t.name),
      detail:
        "One matching textured sample per pair is shown. Compare the marked locations in the original figures and check for legitimate repeated controls, labels or shared source imagery.",
      evidence: [crop(a), crop(b)],
    };
  }
  return match;
}

/** checked counts searches, once per usable pair and once per raster with
 * local anchors. limited marks skipped inputs, missing anchors or work caps.
 * Return at most one finding per pair, preferring whole-panel correspondence.
 */
export function inspectPixels(images: PixelImage[]): {
  checked: number;
  limited: boolean;
  findings: Finding[];
} {
  const findings: Finding[] = [];
  let checked = 0,
    limited = images.length > MAX_IMAGES;
  const index = new Map<number, Anchor[]>();
  const usable: Raster[] = [];
  for (const [i, input] of images.slice(0, MAX_IMAGES).entries()) {
    const b = prepare(input, i);
    if (Math.min(b.width, b.height) < 16 || !textured(b)) {
      limited = true;
      continue;
    }
    const ts = orientations(b.width, b.height);
    const keys = ts.map(offsets);
    const attempts = new Uint16Array(MAX_IMAGES);
    const results: (Finding | undefined)[] = [];
    for (const a of usable) {
      checked++;
      results[a.index] = panels(a, b, ts);
    }
    usable.push(b);
    const points = anchors(b);
    if (points.length) checked++;
    if (!points.length || points.length === MAX_ANCHORS) limited = true;
    for (const point of points) {
      let identity = 0;
      for (let k = 0; k < keys.length; k++) {
        const key = signature(point, keys[k]);
        if (k === 0) identity = key;
        const earlier = index.get(key);
        if (!earlier) continue;
        for (const candidate of earlier) {
          const j = candidate.image.index;
          if (results[j] && results[j]?.rule !== "region-match") continue;
          if (attempts[j] >= MAX_CANDIDATES) {
            limited = true;
            continue;
          }
          attempts[j]++;
          results[j] = region(candidate, point, ts[k], results[j]);
        }
      }
      const bucket = index.get(identity);
      if (!bucket) index.set(identity, [point]);
      else if (bucket.length < MAX_BUCKET) bucket.push(point);
      else limited = true;
    }
    for (const result of results) if (result) findings.push(result);
  }
  return { checked, limited, findings };
}
