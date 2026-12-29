export type MatlabPrngFamily = "matlab_randn" | "matlab_rand";
export const MATLAB_COMMON_SEEDS: readonly number[] = [
  ...Array.from({ length: 101 }, (_, i) => i),
  123,
  200,
  256,
  314,
  420,
  500,
  777,
  1000,
  1024,
  1234,
  1337,
  2020,
  2021,
  2022,
  2023,
  2024,
  2025,
  2026,
  4242,
  5489,
  9999,
  12345,
  54321,
  123456,
  123456789,
];

const ZIGGURAT_TAIL = 3.654152885361009;
const ZIGGURAT_AREA = 0.004928673233974658;
const TWO_POW_NEG_52 = 2 ** -52;

const ZIGGURAT_WIDTH = new Float64Array(257);
const ZIGGURAT_DENSITY = new Float64Array(257);

(function initZigguratTable() {
  const tailDensity = Math.exp(-0.5 * ZIGGURAT_TAIL * ZIGGURAT_TAIL);
  ZIGGURAT_WIDTH[0] = 0;
  ZIGGURAT_WIDTH[255] = ZIGGURAT_TAIL;
  ZIGGURAT_WIDTH[256] = ZIGGURAT_AREA / tailDensity;
  for (let j = 254; j >= 1; j--) {
    const nextW = ZIGGURAT_WIDTH[j + 1] ?? ZIGGURAT_TAIL;
    ZIGGURAT_WIDTH[j] = Math.sqrt(
      -2 * Math.log(ZIGGURAT_AREA / nextW + Math.exp(-0.5 * nextW * nextW)),
    );
  }
  for (let j = 0; j <= 255; j++) {
    const w = ZIGGURAT_WIDTH[j] ?? 0;
    ZIGGURAT_DENSITY[j] = Math.exp(-0.5 * w * w);
  }
  ZIGGURAT_DENSITY[256] = 0;
})();

export class MatlabMT19937 {
  private mt = new Uint32Array(624);
  private index = 624;

  constructor(seed: number) {
    this.seedInt(seed);
  }

  private at(idx: number): number {
    return this.mt[idx] ?? 0;
  }

  private seedInt(s: number) {
    this.mt[0] = s >>> 0;
    for (let i = 1; i < 624; i++) {
      const prevVal = this.at(i - 1);
      const prev = prevVal ^ (prevVal >>> 30);
      this.mt[i] = (Math.imul(1812433253, prev) + i) >>> 0;
    }
    this.index = 624;
  }

  private twist() {
    for (let i = 0; i < 624; i++) {
      const y =
        (this.at(i) & 0x80000000) + (this.at((i + 1) % 624) & 0x7fffffff);
      let next = this.at((i + 397) % 624) ^ (y >>> 1);
      if (y & 1) next ^= 0x9908b0df;
      this.mt[i] = next >>> 0;
    }
    this.index = 0;
  }

  nextUint32(): number {
    if (this.index >= 624) this.twist();
    let y = this.at(this.index++);
    y ^= y >>> 11;
    y ^= (y << 7) & 0x9d2c5680;
    y ^= (y << 15) & 0xefc60000;
    y ^= y >>> 18;
    return y >>> 0;
  }

  nextDouble(): number {
    const a = this.nextUint32() >>> 5;
    const b = this.nextUint32() >>> 6;
    return (a * 67108864.0 + b) / 9007199254740992.0;
  }

  nextZigguratNormal(): number {
    while (true) {
      const a = this.nextUint32();
      const b = this.nextUint32();
      const layer = (b >>> 24) + 1;
      const wLayer = ZIGGURAT_WIDTH[layer] ?? ZIGGURAT_TAIL;
      const wPrev = ZIGGURAT_WIDTH[layer - 1] ?? 0;
      const signedU =
        ((a >>> 3) * 16777216 + (b & 0x00ffffff)) * TWO_POW_NEG_52 - 1.0;
      const z = signedU * wLayer;
      if (Math.abs(z) < wPrev) {
        return z;
      }
      if (layer === 256) {
        while (true) {
          const u1 = Math.max(1e-300, this.nextDouble());
          const u2 = Math.max(1e-300, this.nextDouble());
          const x = -Math.log(u1) / ZIGGURAT_TAIL;
          const y = -Math.log(u2);
          if (2.0 * y >= x * x) {
            return z < 0 ? -(ZIGGURAT_TAIL + x) : ZIGGURAT_TAIL + x;
          }
        }
      }
      const fLayer = ZIGGURAT_DENSITY[layer] ?? 0;
      const fPrev = ZIGGURAT_DENSITY[layer - 1] ?? 1;
      const v = this.nextDouble();
      if (fLayer + v * (fPrev - fLayer) < Math.exp(-0.5 * z * z)) {
        return z;
      }
    }
  }
}

const PRNG_CACHE_MAX = 512;
const prngCache = new Map<string, Float64Array>();

function getMatlabSequence(
  family: MatlabPrngFamily,
  seed: number,
  length: number,
): Float64Array {
  const key = `${family}:${seed}`;
  const cached = prngCache.get(key);
  if (cached && cached.length >= length) {
    prngCache.delete(key);
    prngCache.set(key, cached);
    return cached;
  }
  const targetLen = cached ? Math.max(length, cached.length * 2) : length;
  const mt = new MatlabMT19937(seed);
  const out = new Float64Array(targetLen);
  if (family === "matlab_randn") {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextZigguratNormal();
  } else {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextDouble();
  }
  if (cached) {
    prngCache.delete(key);
  } else if (prngCache.size >= PRNG_CACHE_MAX) {
    const oldest = prngCache.keys().next().value;
    if (oldest !== undefined) prngCache.delete(oldest);
  }
  prngCache.set(key, out);
  return out;
}

export function generateMatlabRandnSequence(
  seed: number,
  length: number,
): number[] {
  return Array.from(
    getMatlabSequence("matlab_randn", seed, length).subarray(0, length),
  );
}

export function generateMatlabRandSequence(
  seed: number,
  length: number,
): number[] {
  return Array.from(
    getMatlabSequence("matlab_rand", seed, length).subarray(0, length),
  );
}
