"use client";

import "./forest.css";

const measures = {
  rr: "Risk ratio",
  rd: "Risk difference per 1,000",
  hazard_ratio: "Hazard ratio",
  rate_ratio: "Rate ratio",
  odds_ratio: "Odds ratio",
  risk_ratio: "Risk ratio",
  risk_difference: "Risk difference in percentage points",
};

type Estimate = { estimate: number; low: number; high: number };
type Study = Estimate & { id: string; name: string; label: string; weight: number | null };
type ForestProps = {
  metric: keyof typeof measures;
  rows: Study[];
  pooled: Estimate | null;
  selected: string;
  onSelect: (id: string) => void;
  interval: "confidence" | "credible";
  model: "common" | "random";
  direction: "lower" | "higher" | "neutral";
};

// Anchor the null in the middle. Ratios use reciprocal limits on a log scale.
function scale(rows: Estimate[], ratio: boolean) {
  const project = ratio ? Math.log : (value: number) => value;
  const span = rows.reduce(
    (s, r) => Math.max(s, Math.abs(project(r.low)), Math.abs(project(r.high))),
    0,
  );
  let ticks: number[];
  if (ratio) {
    const limit = [1.1, 1.25, 1.5, 2, 2.5, 4, 5, 10].find((v) => Math.log(v) >= span);
    const outer = limit ?? Math.exp(span);
    const inner = Math.sqrt(outer);
    ticks = [1 / outer, 1 / inner, 1, inner, outer].map((v) =>
      Number(v.toPrecision(v < 1 || v >= 2 ? 2 : 3)),
    );
  } else {
    const base = 10 ** Math.floor(Math.log10(span || 1));
    const step = ([1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((v) => v * base >= span) ?? 10) * base;
    ticks = [-step, -step / 2, 0, step / 2, step].map((v) => Number(v.toPrecision(3)));
  }
  const extent = Math.max(span, ...ticks.map((v) => Math.abs(project(v))));
  return { ticks, x: (value: number) => 50 + (50 * project(value)) / extent };
}

export function valueLabel(value: number, ratio: boolean, digits = ratio ? 2 : 1) {
  const rounded = Number(value.toFixed(digits));
  // Do not display a small nonzero effect as exactly zero or one.
  if (rounded !== value && (rounded === 0 || (ratio && rounded === 1))) {
    const places = Math.ceil(-Math.log10(Math.abs(value - rounded))) + 1;
    return value.toFixed(Math.min(places, 16)).replace("-", "−");
  }
  return value.toFixed(digits).replace("-", "−");
}

function weightLabel(value: number) {
  if (value > 0 && value < 0.1) return "<0.1%";
  if (value < 100 && value > 99.9) return ">99.9%";
  return value.toFixed(1) + "%";
}

export function Forest({
  metric,
  rows,
  pooled,
  selected,
  onSelect,
  interval,
  model,
  direction,
}: ForestProps) {
  if (!rows.length) return null;
  const ratio = metric !== "rd" && metric !== "risk_difference";
  const { ticks, x } = scale(pooled ? [...rows, pooled] : rows, ratio);
  const weighted = rows.some((r) => r.weight !== null);
  const measure = measures[metric];
  const sides = {
    lower: ["Favors treatment", "Favors control"],
    higher: ["Favors control", "Favors treatment"],
    neutral: ["Lower", "Higher"],
  }[direction];

  function describe(row: Study) {
    const weight = row.weight === null ? "" : ` Weight ${weightLabel(row.weight)}.`;
    const [point, low, high] = [row.estimate, row.low, row.high].map((n) => valueLabel(n, ratio));
    return `${row.name}, ${row.label}. ${measure} ${point}. 95% ${interval} interval ${low} to ${high}.${weight}`;
  }

  function cells(result: Estimate, name: string, label: string, weight: number | null, summary = false) {
    const { estimate, low, high } = result;
    const left = x(low),
      right = x(high),
      center = x(estimate);
    const side = weight === null ? 12 : 20 * Math.sqrt(weight / 100);
    return (
      <>
        <span className="fp-name">{name}</span>
        <span className="fp-detail">{label}</span>
        <span className="fp-track" aria-hidden="true">
          {ticks.map((v, i) => (
            <span key={v} className={i === 2 ? "fp-null" : "fp-guide"} style={{ left: x(v) + "%" }} />
          ))}
          <svg width="100%" height="24">
            {summary ? (
              <svg viewBox="0 0 100 24" preserveAspectRatio="none">
                <polygon points={`${left},12 ${center},2 ${right},12 ${center},22`} />
              </svg>
            ) : (
              <>
                <line x1={left + "%"} x2={right + "%"} y1="12" y2="12" />
                {[left, right].map((p, i) => (
                  <line key={i} x1={p + "%"} x2={p + "%"} y1="8" y2="16" />
                ))}
                <rect
                  x={center + "%"}
                  y={12 - side / 2}
                  width={side}
                  height={side}
                  transform={`translate(${-side / 2},0)`}
                />
              </>
            )}
          </svg>
        </span>
        <span className="fp-numbers">
          <strong>{valueLabel(estimate, ratio)}</strong>{" "}
          <span>
            [{valueLabel(low, ratio)}, {valueLabel(high, ratio)}]
          </span>
        </span>
        {weighted && (
          <span className="fp-weight">
            {weight !== null && (
              <>
                <span>Weight </span>
                {summary ? "100%" : weightLabel(weight)}
              </>
            )}
          </span>
        )}
      </>
    );
  }

  return (
    <div
      className="forest"
      role="group"
      data-weighted={weighted}
      aria-label={`Forest plot, ${measure}, 95% ${interval} intervals. No effect at ${ratio ? 1 : 0}.`}
    >
      <div className="fp-row fp-head">
        <span className="fp-name">Study</span>
        <span className="fp-title">
          {measure}
          {ratio && " · log scale"}
        </span>
        <span className="fp-numbers">
          <span>Estimate · </span>95% {interval === "confidence" ? "CI" : "CrI"}
        </span>
        {weighted && <span className="fp-weight">Weight</span>}
      </div>
      {rows.map((row) => (
        <button
          key={row.id}
          type="button"
          className="fp-row fp-study"
          aria-label={describe(row)}
          aria-pressed={selected === row.id}
          onClick={() => onSelect(row.id)}
        >
          {cells(row, row.name, row.label, row.weight)}
        </button>
      ))}
      {pooled && (
        <div className="fp-row fp-total">
          {cells(pooled, "Pooled", model === "common" ? "Common effect" : "Random effects", 100, true)}
        </div>
      )}
      <div className="fp-row fp-axis">
        <div className="fp-ruler" aria-hidden="true">
          {ticks.map((v) => (
            <span key={v} style={{ left: x(v) + "%" }}>
              {String(v).replace("-", "−")}
            </span>
          ))}
        </div>
        <div className="fp-sides">
          <span>← {sides[0]}</span>
          <span>{sides[1]} →</span>
        </div>
      </div>
    </div>
  );
}
