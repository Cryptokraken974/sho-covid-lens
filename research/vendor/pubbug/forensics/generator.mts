export type PrngHit = {
  sheet: string;
  column: string;
  family: "numpy_rand" | "numpy_randn" | "python_random" | "r_runif" | "r_rnorm";
  familyLabel: string;
  seed: number;
  offset: number;
  count: number;
  r: number;
  slope: number;
  intercept: number;
  maxResidual: number;
  exactDirect: boolean;
  reproCommand: string;
  sampleGenerated: number[];
  sampleObserved: number[];
};
const COMMON_SEEDS = [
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
  9999,
  12345,
  54321,
  123456,
  123456789,
];

function invNormCdf(p: number): number {
  const x = Math.min(1 - 1e-15, Math.max(1e-15, p));
  const q = x - 0.5;
  if (Math.abs(q) <= 0.425) {
    const r = 0.180625 - q * q;
    return (
      (q *
        (((((((2509.0809287301227 * r + 33430.57558358813) * r +
          67265.7709270087) *
          r +
          45921.95393154987) *
          r +
          13731.69376550946) *
          r +
          1971.5909503065513) *
          r +
          133.14166789178438) *
          r +
          3.3871328727963665)) /
      (((((((5226.495278852854 * r + 28729.085735721943) * r +
        39307.89580009271) *
        r +
        21213.794301586597) *
        r +
        5394.196021424751) *
        r +
        687.1870074920579) *
        r +
        42.31333070160091) *
        r +
        1.0)
    );
  }
  const rRaw = q < 0 ? x : 1 - x;
  const r = Math.sqrt(-Math.log(rRaw));
  let val: number;
  if (r <= 5.0) {
    const s = r - 1.6;
    val =
      (((((((0.0007745450142783414 * s + 0.022723844989269184) * s +
        0.2417807251774506) *
        s +
        1.2704582524523684) *
        s +
        3.6478483247632045) *
        s +
        5.769497221460691) *
        s +
        4.630337846156546) *
        s +
        1.4234371107496835) /
      (((((((1.0507500716444169e-9 * s + 0.0005475938084995345) * s +
        0.015198666563616457) *
        s +
        0.14810397642748008) *
        s +
        0.6897673349851) *
        s +
        1.6763848301838038) *
        s +
        2.053191626637759) *
        s +
        1.0);
  } else {
    const s = r - 5.0;
    val =
      (((((((2.010334399292288e-7 * s + 0.000027115555687434876) * s +
        0.0012426609473880784) *
        s +
        0.026532189526576124) *
        s +
        0.2965605718285049) *
        s +
        1.7848265399172913) *
        s +
        5.463784911164114) *
        s +
        6.657904643501104) /
      (((((((2.0442631033899397e-15 * s + 1.421511758316446e-7) * s +
        0.000018463183175100548) *
        s +
        0.0007868691311456133) *
        s +
        0.014875361290850615) *
        s +
        0.1369298809227358) *
        s +
        0.599832206555888) *
        s +
        1.0);
  }
  return q < 0 ? -val : val;
}

class MT19937 {
  private mt = new Uint32Array(624);
  private index = 624;
  private hasGauss = false;
  private gauss = 0;

  constructor(seed: number, mode: "numpy" | "python" | "r" = "numpy") {
    if (mode === "python") this.seedPython(seed);
    else if (mode === "r") this.seedR(seed);
    else this.seedInt(seed);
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

  private seedR(seed: number) {
    let s = seed >>> 0;
    for (let i = 0; i < 51; i++) {
      s = (Math.imul(69069, s) + 1) >>> 0;
    }
    for (let i = 0; i < 624; i++) {
      s = (Math.imul(69069, s) + 1) >>> 0;
      this.mt[i] = s;
    }
    this.index = 624;
  }

  private seedPython(s: number) {
    const key = [s >>> 0];
    this.seedInt(19650218);
    let i = 1;
    let j = 0;
    let k = 624 > key.length ? 624 : key.length;
    for (; k > 0; k--) {
      const prevVal = this.at(i - 1);
      const prev = prevVal ^ (prevVal >>> 30);
      this.mt[i] =
        ((this.at(i) ^ Math.imul(prev, 1664525)) + (key[j] ?? 0) + j) >>> 0;
      i++;
      j++;
      if (i >= 624) {
        this.mt[0] = this.at(623);
        i = 1;
      }
      if (j >= key.length) j = 0;
    }
    for (k = 623; k > 0; k--) {
      const prevVal = this.at(i - 1);
      const prev = prevVal ^ (prevVal >>> 30);
      this.mt[i] = ((this.at(i) ^ Math.imul(prev, 1566083941)) - i) >>> 0;
      i++;
      if (i >= 624) {
        this.mt[0] = this.at(623);
        i = 1;
      }
    }
    this.mt[0] = 0x80000000;
    this.index = 624;
  }

  private twist() {
    for (let i = 0; i < 624; i++) {
      const y = (this.at(i) & 0x80000000) + (this.at((i + 1) % 624) & 0x7fffffff);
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

  nextDoubleR(): number {
    const scale = 2.3283064365386963e-10;
    const u = this.nextUint32() * scale;
    if (u === 0) return 0.5 * scale;
    if (u === 1) return 1 - 0.5 * scale;
    return u;
  }

  nextNormR(): number {
    const u1 = this.nextDoubleR();
    const u2 = this.nextDoubleR();
    const big = 134217728.0;
    const p = (Math.floor(big * u1) + u2) / big;
    return invNormCdf(p);
  }

  nextGaussNumpy(): number {
    if (this.hasGauss) {
      this.hasGauss = false;
      return this.gauss;
    }
    let x1 = 0;
    let x2 = 0;
    let r2 = 0;
    do {
      x1 = 2.0 * this.nextDouble() - 1.0;
      x2 = 2.0 * this.nextDouble() - 1.0;
      r2 = x1 * x1 + x2 * x2;
    } while (r2 >= 1.0 || r2 === 0.0);
    const f = Math.sqrt((-2.0 * Math.log(r2)) / r2);
    this.gauss = f * x1;
    this.hasGauss = true;
    return f * x2;
  }
}

const PRNG_CACHE_MAX = 512;
const prngPrefixCache = new Map<string, Float64Array>();

function getPrngSequence(
  family: PrngHit["family"],
  seed: number,
  length: number,
): Float64Array {
  const key = `${family}:${seed}`;
  const cached = prngPrefixCache.get(key);
  if (cached && cached.length >= length) {
    prngPrefixCache.delete(key);
    prngPrefixCache.set(key, cached);
    return cached;
  }
  const targetLen = cached ? Math.max(length, cached.length * 2) : length;
  const mode: "numpy" | "python" | "r" =
    family === "python_random"
      ? "python"
      : family === "r_runif" || family === "r_rnorm"
        ? "r"
        : "numpy";
  const mt = new MT19937(seed, mode);
  const out = new Float64Array(targetLen);
  if (family === "numpy_randn") {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextGaussNumpy();
  } else if (family === "r_runif") {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextDoubleR();
  } else if (family === "r_rnorm") {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextNormR();
  } else {
    for (let i = 0; i < targetLen; i++) out[i] = mt.nextDouble();
  }
  if (cached) {
    prngPrefixCache.delete(key);
  } else if (prngPrefixCache.size >= PRNG_CACHE_MAX) {
    const oldest = prngPrefixCache.keys().next().value;
    if (oldest !== undefined) prngPrefixCache.delete(oldest);
  }
  prngPrefixCache.set(key, out);
  return out;
}

export function generatePrngSequence(
  family: PrngHit["family"],
  seed: number,
  length: number,
): number[] {
  return Array.from(getPrngSequence(family, seed, length).subarray(0, length));
}
export { COMMON_SEEDS };
