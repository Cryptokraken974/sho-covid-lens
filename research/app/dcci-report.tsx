"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, FileText, Printer, ArrowUpRight } from "lucide-react";
import diagnoses from "../data/dcci/diagnoses.json";
import insured from "../data/dcci/insured.json";
import audit from "../data/dcci/analysis.json";
import definition from "../data/dcci/definition.json";
import national from "../data/dcci/reference.json";
import zero from "../data/dcci/score0.json";
import one from "../data/dcci/score1.json";
import two from "../data/dcci/score2.json";
import three from "../data/dcci/score3.json";
import four from "../data/dcci/score4.json";
import five from "../data/dcci/score5.json";
import followup from "../data/dcci/followup.json";
import DcciPrint, { FollowUpPrint } from "./dcci-print";
const Print = memo(DcciPrint);
type Q = Record<string, string>;
type Props = { q: Q; set: (patch: Q) => void };
type Row = (number | null)[];
const all = [zero, one, two, three, four, five].flatMap((file) => file.rows);
const index = new Map(all.map((r) => [r.slice(0, 7).join("/"), r.slice(7)]));
const [scores, ages, sexes, periods, modes, brands, doses] = audit.labels;
const screens = [
  "Compare scores",
  "Record quality",
  "Bias calculator",
  "National rates",
  "Methods",
  "Follow-up",
];
const getQuery = () =>
  typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
function valid(v: string, o: string[]) {
  return o.includes(v) ? v : o[0];
}
function f(n: number | null | undefined, places = 2) {
  return n == null
    ? "—"
    : n.toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places });
}
const num = (n: number | null | undefined) => f(n, 0);
const ci = (r?: Row) => (r?.[11] == null ? "—" : f(r[11]) + "–" + f(r[12]));
function save(followOnly: boolean) {
  const payload = {
    title: "DCCI and all-cause mortality · ages 87–101 in 2021",
    edition: "2026-12-28",
    notes:
      "First seven columns of the grid index the corresponding labels arrays. Time is person-weeks. The metrics in values start at vDeaths. Weighted rates per 1,000 person-years share the same stratum weights. First vaccine follows switches. Current vaccine follows each dose. All three always uses first mode even if a later product changes. Grid omits less than 100 exposed weeks before matching. Controls overlap. Ratios are observational.",
    ...audit,
    rows: all,
    definition,
    national,
    insured,
    diagnoses,
    followup,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(followOnly ? followup : payload)], { type: "application/json" }),
  );
  a.download = followOnly ? "DCCI-follow-up.json" : "DCCI-mortality.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function Table({ columns, rows }: { columns: string[]; rows: ReactNode[][] }) {
  return (
    <div className="rw-table" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {columns.map((k, i) => (
              <th key={i}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, k) =>
                k ? (
                  <td key={k}>{v ?? "—"}</td>
                ) : (
                  <th key={k} scope="row">
                    {v ?? "—"}
                  </th>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Card({ label, title, children }: { label?: string; title: string; children: ReactNode }) {
  return (
    <section className="rw-card">
      {label && <div className="vx-kicker">{label}</div>}
      <h3>{title}</h3>
      {children}
    </section>
  );
}
function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a target="_blank" rel="noreferrer" href={href}>
      {children} <ArrowUpRight size={14} />
    </a>
  );
}
function Pick({
  name,
  options,
  value,
  change,
}: {
  name: string;
  options: string[];
  value: string;
  change: (v: string) => void;
}) {
  return (
    <label className="rw-field">
      {name}
      <select aria-label={name} value={value} onChange={(e) => change(e.target.value)}>
        {options.map((x) => (
          <option key={x} value={x}>
            {x}
          </option>
        ))}
      </select>
    </label>
  );
}
function Paired({
  rows,
  selected,
  on,
}: {
  rows: (Row | undefined)[];
  selected: number;
  on: (i: number) => void;
}) {
  const max = Math.max(
    100,
    Math.ceil(Math.max(...rows.map((r) => Math.max(r?.[14] ?? 0, r?.[15] ?? 0))) / 100) * 100,
  );
  return (
    <div className="dc-rates">
      <div className="dc-legend">
        <span>Vaccinated</span>
        <span>Unvaccinated</span>
        <span>Rate ratio</span>
      </div>
      {rows.map((r, i) => {
        const v = r?.[14],
          u = r?.[15];
        return (
          <button
            aria-pressed={i === selected}
            key={i}
            onClick={() => on(i)}
            title={
              "DCCI " + scores[i] + " · " + f(v, 1) + " vs " + f(u, 1) + " deaths per 1,000 person-years"
            }
          >
            <span>DCCI {scores[i]}</span>
            <span className="dc-tracks">
              {v != null && u != null && (
                <>
                  <i style={{ width: (100 * v) / max + "%" }} />
                  <i style={{ width: (100 * u) / max + "%" }} />
                </>
              )}
            </span>
            <b>
              {f(r?.[10])}
              {r?.[10] != null && r[11] == null ? " ·" : ""}
            </b>
          </button>
        );
      })}
      <small>
        Matched rates per 1,000 person-years · 0 to {num(max)}. Select a score for its interval. A dot
        marks sparse data.
      </small>
    </div>
  );
}
function Explore({ q, set }: Props) {
  const vars = [
    ["age", "Age in 2021", ages],
    ["sex", "Sex", sexes],
    ["period", "Period", periods],
    ["mode", "Vaccine attribution", modes],
    ["brand", "Vaccine", brands],
    ["dose", "Current dose", doses],
  ] as const;
  const fields = vars.map(([key, , opts]) => opts.indexOf(valid(q[key], opts)));
  const focus = scores.indexOf(valid(q.score, scores));
  function get(i: number, k = -1, j = 0) {
    const a = fields.slice();
    if (k >= 0) a[k] = j;
    if (!a[4]) a[3] = 0;
    return index.get([i, ...a].join("/"));
  }
  const rows = scores.map((_, i) => get(i)),
    r = rows[focus];
  const clear = () =>
    set({ age: "", sex: "", period: "", mode: "", brand: "", dose: "", score: "", axis: "" });
  const axes = [0, 1, 2, 4, 5];
  const names: string[] = axes.map((i) => vars[i][1]);
  const axis = axes[names.indexOf(valid(q.axis, names))];
  return (
    <>
      <div className="oa-bar">
        <div className="vx-kicker">First recorded infection · all causes of death</div>
        <button className="oa-reset" onClick={clear}>
          Reset filters
        </button>
      </div>
      <div className="cp-controls">
        {vars.map(([key, label, options], i) => (
          <Pick
            key={key}
            name={label}
            options={options}
            value={options[fields[i]]}
            change={(x) => set({ [key]: x })}
          />
        ))}
      </div>
      <section className="ft-hero dz-hero">
        <div className="dz-large">
          <div className="vx-kicker">DCCI {scores[focus]} · Vaccinated vs unvaccinated</div>
          <strong>{f(r?.[10])}</strong>
          <span>
            {r?.[10] == null
              ? "No supported ratio"
              : r[11] == null
                ? "Sparse deaths · interval withheld"
                : "95% CI " + ci(r)}
          </span>
          <p>
            {r?.[14] == null
              ? "No comparable time for this selection."
              : f(r[14], 1) + " vs " + f(r[15], 1) + " deaths per 1,000 person-years after weighting."}
          </p>
          <small>
            {r
              ? num(r[0]) + " vs " + num(r[2]) + " deaths in shared strata. Crude ratio " + f(r[9]) + "."
              : "Fewer than 100 vaccinated person-weeks or unavailable combination."}
          </small>
        </div>
        <Paired rows={rows} selected={focus} on={(i) => set({ score: scores[i] })} />
      </section>
      <div className="oa-callout">
        <b>What does a zero mean?</b>
        <p>
          A zero means no points were recorded for the selected conditions. It cannot confirm good health
          or complete claims history. In the full cohort, mortality at zero was lower than the national
          benchmark in both groups. The larger gap was in still-unvaccinated time.
        </p>
        <button onClick={() => set({ panel: "Follow-up" })}>Verify follow-up in 2022–23 →</button>
        <button onClick={() => set({ panel: screens[1] })}>Check for missing records →</button>
        <button onClick={() => set({ panel: screens[2] })}>Test what could explain 1.93 →</button>
      </div>
      <Card
        label="Current filters · V vaccinated / U still unvaccinated"
        title="Deaths, time observed and uncertainty"
      >
        <Table
          columns={[
            "DCCI",
            "V deaths",
            "V weeks",
            "U deaths",
            "U weeks",
            "V rate",
            "U rate",
            "Crude RR",
            "Matched RR",
            "95% CI",
          ]}
          rows={rows.map((x, i) => [
            scores[i],
            ...[0, 1, 2, 3].map((k) => num(x?.[k])),
            f(x?.[14], 1),
            f(x?.[15], 1),
            f(x?.[9]),
            <b key="ratio">{f(x?.[10])}</b>,
            ci(x),
          ])}
        />
        <p>
          Rates use the same mix of calendar weeks, five-year birth bands, sex and first-positive periods
          within each row. Comparisons across scores can cover different weeks. Control counts overlap
          across vaccines and doses.
        </p>
        <p className="rw-note">
          {fields[3] && fields[4]
            ? "Current groups identify the product in use after each injection, including changes in manufacturer."
            : "First groups follow the starting vaccine through later doses. “All three” always follows everyone who started with a study vaccine, including after switches."}{" "}
          The current dose count begins in the injection week. No waiting period applies. Dashes indicate
          unavailable estimates or intervals. Intervals require at least ten deaths per group.
        </p>
      </Card>
      <Card title="How the ratio changes across groups" label="Matched mortality ratios · select a row">
        <div className="oa-actions">
          {names.map((n) => (
            <button key={n} aria-pressed={vars[axis][1] === n} onClick={() => set({ axis: n })}>
              {n}
            </button>
          ))}
        </div>
        <Table
          columns={[vars[axis][1], ...scores.map((s) => "DCCI " + s)]}
          rows={vars[axis][2].slice(1).map((label, j) => [
            <button
              className="dc-jump"
              key={label}
              onClick={() => {
                set({ [vars[axis][0]]: label });
                document.querySelector(".dc .cp-controls")?.scrollIntoView();
              }}
            >
              {label} ↗
            </button>,
            ...scores.map((s, i) => {
              const x = get(i, axis, j + 1);
              return x?.[10] == null ? (
                "—"
              ) : (
                <span
                  key={s}
                  title={ci(x)}
                  className={"oa-cell " + (x[11] == null ? "weak" : x[10] > 1 ? "higher" : "lower")}
                >
                  {f(x[10])}
                  {x[11] == null ? " ·" : ""}
                </span>
              );
            }),
          ])}
        />
        <p>
          Only {vars[axis][1].toLowerCase()} varies across rows. The other filters stay fixed. A dot
          means fewer than ten deaths in at least one group. An observed zero can occur when few people
          contribute time.
        </p>
      </Card>
      <Card
        title="Compare all scores on identical weeks"
        label="Fixed comparison · all ages 87–101 · 2021–23"
      >
        <p>
          We kept the {num(audit.shared)} strata with vaccinated and unvaccinated time at every score,
          retaining {f(100 * audit.coverage, 1)}% of the original score-zero weight. We applied the same
          score-zero weights to all groups.
        </p>
        <Table
          columns={["DCCI", "V deaths", "U deaths", "V rate", "U rate", "Ratio"]}
          rows={audit.comparison.map((c) => [
            c.score,
            num(c.vDeaths),
            num(c.uDeaths),
            f(c.vRate, 1),
            f(c.uRate, 1),
            f(c.ratio),
          ])}
        />
        <p>
          Restricting support reduces the zero-score ratio to 1.85. Positive scores remain below one.
          This comparison still cannot account for frailty, care settings, emigration or completeness of
          registration.
        </p>
      </Card>
    </>
  );
}
function Quality({ q, set }: Props) {
  const period = valid(q.deathPeriod, ["2020–23", "2021–23"]);
  const rows = audit.capture.filter((c) => c.period === period && ["0", "1+"].includes(c.score));
  return (
    <>
      <Card label="Claims and infection fields" title="Does a zero rule out medical history?">
        <p>
          Among 1,387 eligible records scoring zero, all have a result week, a symptom indicator and a
          recovery week. 387 show a hospital admission before entry. The Long COVID field, derived from
          reimbursed care, appears before entry for 17. This provides evidence of some claims activity.
          The file cannot show how many people had continuous insurance, a complete match or zero health
          care encounters.
        </p>
        {definition.findings.map((item) => (
          <details key={item.title} className="cp-check">
            <summary>{item.title}</summary>
            <p>{item.detail}</p>
            <div className="rw-refs">
              {item.sourceIds.map((id) => {
                const s = definition.sources.find((x) => x.id === id)!;
                return (
                  <Link key={id} href={s.url}>
                    {s.title}
                  </Link>
                );
              })}
            </div>
          </details>
        ))}
        <Table
          columns={[
            "Score",
            "Eligible",
            "Result before entry",
            "Recovery week",
            "Symptoms present",
            "Admission before entry",
            "Long COVID before entry",
          ]}
          rows={audit.signals.map((c) => [
            c.score,
            ...[c.n, c.resultBefore, c.recovery, c.symptomatic, c.admittedBefore, c.longBefore].map(num),
          ])}
        />
        <p>
          Hospitalization and recovery are infection records. They cannot verify five years of claims.
          Long COVID can be present without any condition that scores points.
        </p>
      </Card>
      <Card
        title="How often did the original records conflict?"
        label="Before the two additional checks"
      >
        <Table
          columns={[
            "Score",
            "Initial",
            "Death before entry",
            "Test type missing",
            "Both issues",
            "Retained",
          ]}
          rows={audit.signals.map((c) => [
            c.score,
            num(c.initial),
            num(c.conflict) + " (" + f((c.conflict / c.initial) * 100, 1) + "%)",
            num(c.unknown) + " (" + f((c.unknown / c.initial) * 100, 1) + "%)",
            num(c.both),
            num(c.n),
          ])}
        />
        <p>
          The original analysis used the LPZ registry death date. We excluded any record with an earlier
          death in the separate Umrti field before entry. We also required a documented test type. Those
          two exclusions overlap. Their frequency is highest at score zero.
        </p>
      </Card>
      <Card
        title="Check one death field against the other"
        label="Separate validation sample · before survivor selection"
      >
        <div className="oa-actions">
          {["2020–23", "2021–23"].map((x) => (
            <button key={x} aria-pressed={period === x} onClick={() => set({ deathPeriod: x })}>
              {x}
            </button>
          ))}
        </div>
        <p>
          Among first infections with a recorded Umrti death week, how often was the LPZ field empty
          anywhere in that record? Vaccination status here refers to the reported death week. This sample
          includes people who died before entry.
        </p>
        <Table
          columns={[
            "DCCI",
            "Test type",
            "By death week",
            "Reported",
            "Missing LPZ",
            "Missing %",
            "Missing and excluded before entry",
            "Same week",
          ]}
          rows={rows.map((c) => [
            c.score,
            c.known ? "Known" : "Missing",
            c.dosed ? "Dosed" : "No dose",
            num(c.n),
            num(c.missing),
            f((100 * c.missing) / c.n, 1) + "%",
            num(c.excludedBeforeEntry),
            num(c.same),
          ])}
        />
        <p className="rw-note">
          All 19 score-zero deaths with known test type and missing LPZ in 2020–23 were reported before
          entry and already excluded. No surveillance death was recorded for any of the 1,387 eligible
          score-zero records. The missing fraction among these reported deaths cannot measure missing
          all-cause deaths among eligible survivors. It is also blind to people missing from both
          systems.
        </p>
        <button className="dc-jump" onClick={() => set({ panel: screens[2] })}>
          Test missing death scenarios →
        </button>
      </Card>
      <Card
        title="Do the results persist with more recorded care?"
        label="Rate ratios · all observation periods"
      >
        <Table
          columns={[
            "Rule",
            "N at zero",
            "DCCI 0",
            "95% CI",
            "DCCI 1",
            "DCCI 2",
            "DCCI 3+",
            "All scores",
          ]}
          rows={audit.checks
            .filter((c) => c.score === "0")
            .map((c) => [
              c.name,
              num(c.n),
              f(c.values[10]),
              ci(c.values),
              ...["1", "2", "3+", "All"].map((s) =>
                f(audit.checks.find((d) => d.name === c.name && d.score === s)?.values[10]),
              ),
            ])}
        />
        <p>
          The admission and symptom rows describe the first infection. Their intervals overlap. Symptoms
          and hospital admission can reflect severity as well as documentation. The 3+ and all-score
          columns also match on exact recorded score.
        </p>
        <Table
          columns={[
            "Minimum per group per week",
            "Shared strata",
            "V deaths",
            "U deaths",
            "DCCI 0 ratio",
            "95% CI",
          ]}
          rows={audit.support[0].map((t) => [
            num(t.min),
            num(t.strata),
            num(t.values[0]),
            num(t.values[2]),
            f(t.values[10]),
            ci(t.values),
          ])}
        />
        <p>
          Requiring more people per matched group changes the population. At 30 per side only{" "}
          {audit.support[0][4].strata} strata remain.
        </p>
      </Card>
    </>
  );
}
function Slider({
  name,
  value,
  on,
  min = 0,
  max = 70,
  step = 1,
  units = "%",
}: {
  name: string;
  value: number;
  on: (n: number) => void;
  min?: number;
  max?: number;
  step?: number;
  units?: string;
}) {
  return (
    <label className="dc-slider">
      <span>
        {name}
        <strong>
          {value}
          {units}
        </strong>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-label={name}
        onChange={(e) => on(e.target.valueAsNumber)}
      />
    </label>
  );
}
function Calculator() {
  const [uv, setU] = useState(0),
    [vv, setV] = useState(0),
    [k, setK] = useState(3),
    [pu, setPU] = useState(10),
    [pv, setPV] = useState(10);
  const base = audit.signals[0].values[10]!;
  const deaths = (base * (100 - uv)) / (100 - vv);
  const mix = (100 + pv * (k - 1)) / (100 + pu * (k - 1));
  const corrected = deaths / mix;
  const need = (100 * (deaths * (1 + (pu / 100) * (k - 1)) - 1)) / (k - 1);
  return (
    <>
      <div className="dc-calc">
        <Card
          title="How much bias would explain the gap?"
          label="Illustrative model · DCCI 0 · ages 87–101"
        >
          <p>
            Move the sliders to test assumptions. None of these percentages is a measured error rate.
          </p>
          <Slider name="Missed deaths · unvaccinated" value={uv} on={setU} />
          <Slider name="Missed deaths · vaccinated" value={vv} on={setV} />
          <Slider
            name="Mortality multiplier for hidden illness"
            value={k}
            min={1.5}
            max={8}
            step={0.5}
            units="×"
            on={setK}
          />
          <Slider name="Hidden illness · unvaccinated" value={pu} max={100} on={setPU} />
          <Slider name="Hidden illness · vaccinated" value={pv} max={100} on={setPV} />
          <div className="oa-actions">
            <button
              onClick={() => {
                setU(0);
                setV(0);
                setPU(10);
                setPV(10);
                setK(3);
              }}
            >
              Reset
            </button>
            <button
              onClick={() => {
                setU(48);
                setV(0);
                setPV(10);
                setPU(10);
                setK(3);
              }}
            >
              48% missed
            </button>
            <button
              onClick={() => {
                setU(0);
                setV(0);
                setPV(66);
                setPU(10);
                setK(3);
              }}
            >
              66% vs 10% illness
            </button>
          </div>
        </Card>
        <section className="dz-panel dc-answer" aria-live="polite">
          <div className="dz-large">
            <div className="vx-kicker">Remaining rate ratio</div>
            <strong>{f(corrected)}</strong>
            <p>
              Observed {f(base)} → after death correction {f(deaths)} → after both assumptions{" "}
              {f(corrected)}.
            </p>
            <p>
              {need > 100
                ? "Even 100% hidden illness in vaccinated time would leave the ratio above one under these assumptions."
                : need < 0
                  ? "The mortality correction alone places the ratio below one even with no hidden illness during vaccinated time."
                  : "Parity would require hidden illness during " +
                    f(need, 1) +
                    "% of vaccinated time at the chosen unvaccinated prevalence and mortality multiplier."}
            </p>
            <small>
              Equal missingness and identical health profiles cancel in this model. Estimates are
              scenarios, without sampling intervals.
            </small>
          </div>
        </section>
      </div>
      <Card title="Three ways missing information could matter">
        <p>
          <b>Missing death registrations.</b> At fixed person-time and weights, if all vaccinated deaths
          were captured, about {f(audit.bias.missingThreshold * 100, 1)}% of true weighted deaths during
          unvaccinated time would need to be missed to get a ratio of one. Assuming the 19/324 versus
          0/71 discrepancies from the separate death-field check applied here would give{" "}
          {f(audit.bias.transported)}. The two samples have different eligibility and outcomes.
        </p>
        <Table
          columns={["Unvaccinated deaths missed", "Ratio under assumption"]}
          rows={audit.bias.missing.map((c) => [num(100 * c.uMissing) + "%", f(c.rr)])}
        />
        <p>
          <b>Unobserved follow-up.</b> Removing {num(audit.bias.timeRemoved)} unvaccinated person-weeks
          from matched strata brings the ratio to one in a separate calculation. That means around{" "}
          {f(audit.bias.timeThreshold * 100, 1)}% removed proportionally, retaining all deaths and at
          least one week per death. We cannot tell which weeks, if any, were outside registry coverage.
        </p>
        <p>
          <b>Missing diagnoses.</b> Hidden illness raises mortality in the group that has more of it.
          With a threefold risk multiplier and a 10% hidden illness share during unvaccinated time, the
          corresponding vaccinated share would need to be about 66%. More hidden illness in the
          unvaccinated group alone pushes the observed ratio downward.
        </p>
        <p className="rw-note">
          The calculator assumes the same recording fractions, illness multiplier and illness shares in
          every stratum. It fixes observed time. The follow-up example is separate and recomputes
          weights. The formula is observed RR × unvaccinated capture / vaccinated capture × unvaccinated
          illness multiplier / vaccinated illness multiplier. Each group multiplier is 1 + prevalence ×
          (risk multiplier − 1).
        </p>
      </Card>
    </>
  );
}
function National() {
  return (
    <>
      <Card label="Czech Statistical Office · 2021–23" title="Which rate stands out?">
        <p>
          For score zero, the weighted mortality rates were 135.8 vaccinated and 70.3 unvaccinated per
          1,000 person-years. The national rate for the same mix of age, sex and calendar year was 222.4.
          The greater shortfall occurs during unvaccinated time. The national population includes people
          with a wide range of health conditions.
        </p>
        <Table
          columns={[
            "DCCI",
            "V rate",
            "U rate",
            "National rate",
            "V / national",
            "U / national",
            "V / U",
          ]}
          rows={scores.map((s) => {
            const t = national.scoreRows.find((r) => r.score === s)!;
            return [
              s,
              f(t.weightedVRate, 1),
              f(t.weightedURate, 1),
              f(t.weightedReferenceRate, 1),
              f(t.weightedVSMR),
              f(t.weightedUSMR),
              f(t.ratio),
            ];
          })}
        />
        <p>
          These rates use common weights within each score, so dividing the two national comparisons
          reproduces the matched ratio.
        </p>
        <Table
          columns={[
            "DCCI 0",
            "Year",
            "V deaths",
            "V expected",
            "U deaths",
            "U expected",
            "V / national",
            "U / national",
          ]}
          rows={national.rows
            .filter(
              (r) =>
                r.sex === "Both" && (r.age === "87–101" || (ages.includes(r.age) && r.period === "All")),
            )
            .map((t) => [
              t.age,
              t.period,
              num(t.vDeaths),
              f(t.vExpected, 1),
              num(t.uDeaths),
              f(t.uExpected, 1),
              f(t.vSMR),
              f(t.uSMR),
            ])}
        />
        <p>
          Here each arm uses its own age, sex and year mix for expected deaths. Groups with few recorded
          conditions may be healthier than the national population. A shortfall against this benchmark
          cannot count missing deaths.
        </p>
        <details className="cp-check">
          <summary>National rate calculations and age assumptions</summary>
          {national.methods.map((t) => (
            <p key={t}>{t}</p>
          ))}
        </details>
        <div className="rw-refs">
          {national.sources.map((s) => (
            <Link key={s.id} href={s.url}>
              {s.title}
            </Link>
          ))}
        </div>
      </Card>
      <Insured />
    </>
  );
}
function Methods() {
  return (
    <>
      <Card
        title="Who is in this comparison?"
        label="Czechia · first recorded infection · ages reached in 2021"
      >
        <p>
          We used the same two checks as the 1.93 calculation for all six Deyo–Charlson comorbidity index
          (DCCI) levels. Of 16,561 otherwise eligible records, 15,497 remained after excluding death
          conflicts and requiring a documented test type. A zero is the lowest score. The top category
          combines all scores of five or higher.
        </p>
        <p>
          Keep births from 1920 through 1934 with known sex and first-positive week. Enter alive, without
          an earlier dose, at the later of four week numbers after the first positive and the first
          Monday of the next calendar year after the test ISO year. This waits for the potential
          diagnosis year to close. Follow through death week or the end of 2023.
        </p>
        <p>
          Unvaccinated time stops before the first dose week. That entire week is exposed, including days
          that may precede the injection. Week numbers cannot establish the exact order of a death and
          injection in one week. Time after a different first product never contributes to the
          unvaccinated comparator.
        </p>
        <p>
          First vaccine follows the first brand across changes. Current vaccine counts time on the latest
          product in the same three starting cohorts. Two fourth and fifth doses fall in the same week,
          so dose five takes precedence. Later doses require survival and continuing eligibility. Dose
          groups cannot establish the effect of taking one additional dose.
        </p>
      </Card>
      <Card title="What the numbers mean">
        <p>
          Within each score we match on calendar week, sex, five-year birth band and a 13-week block of
          first-positive dates. Only strata with both types of time contribute. This can change the set
          of controls across products and doses. A person can contribute to both groups at different
          times.
        </p>
        <p>
          For V and U person-weeks and A and B deaths, combine rates using weights VU/(V+U). Multiply by
          365.25 / 7 × 1,000 for annual rates. The Mantel–Haenszel ratio is R / S, where R = Σ AU/(V+U)
          and S = Σ BV/(V+U). Log variance is approximately Σ (A+B) VU/(V+U)² divided by RS.
        </p>
        <p>
          We withhold cells with fewer than 100 exposed person-weeks before matching and intervals with
          fewer than ten deaths in either arm. No ratio is reported when the unvaccinated event component
          is zero. These are exploratory comparisons. Confidence intervals do not account for subgroup
          selection, multiple comparisons or incomplete information.
        </p>
        <p className="rw-note">
          A definitive check requires insurance enrolment dates, linkage success indicators, the number
          of observable years and claims, residence history, exact birth and injection dates and
          independent death ascertainment. No individual can be traced reliably across infection episodes
          in the public file.
        </p>
      </Card>
      <Card title="Source verification">
        <p>
          The weekly mirror has 16,726 more rows than the count in the methods document. Size, schema and
          the sampled 35.7% of official bytes matched. The remaining bytes have not been independently
          verified. Additional late repeat infections cannot directly enter this first-infection
          analysis. Versions could differ in earlier records.
        </p>
        <p>
          <Link href={audit.source.url}>Weekly release</Link> ·{" "}
          <Link href={audit.source.download}>Working copy</Link>
        </p>
        {definition.sources.map((s) => (
          <p key={s.id}>
            <Link href={s.url}>{s.title}</Link> · {s.location}
          </p>
        ))}
        <p>SHA-256 of the compressed input · {audit.source.sha256}</p>
      </Card>
    </>
  );
}
export default function Dcci({
  portable = false,
  tabs,
  openFollowUp = false,
}: {
  portable?: boolean;
  tabs?: ReactNode;
  openFollowUp?: boolean;
}) {
  const [q, setQ] = useState<Q>(getQuery);
  useEffect(() => {
    const read = () => setQ(getQuery());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function set(p: Q) {
    const next = { ...q, ...p };
    try {
      history.replaceState(null, "", "?" + new URLSearchParams(next));
    } catch {
      /* File viewer may block query changes. */
    }
    setQ(next);
    if (p.panel) window.scrollTo(0, 0);
  }
  const panel = valid(q.panel ?? (openFollowUp ? "Follow-up" : ""), screens);
  const followOnly = panel === "Follow-up";
  return (
    <article className="vx rw ft cp dz oa dc">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality audit <span /> Czechia · {followOnly ? "2022–23" : "2021–23"}
            </div>
            <h1>
              {followOnly ? "Who could we follow through 2023?" : "Mortality by comorbidity score"}
            </h1>
            <small>
              Ages 87–101 · {followOnly ? "DCCI 0 · 1,387 records" : "15,497 eligible records"} ·
              Previous infection · 28 Dec 2026
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={() => save(followOnly)}>
              <ArrowDownToLine size={16} />
              Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print report
              </button>
            ) : (
              <a
                className="vx-pdf"
                href={followOnly ? "/static/dcci-follow-up.pdf" : "/static/dcci-mortality.pdf"}
                download={followOnly ? "DCCI-follow-up.pdf" : "DCCI-mortality.pdf"}
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabs}
        <div className="oa-nav" role="group" aria-label="Comorbidity analysis">
          {[screens[0], screens[5], ...screens.slice(1, 5)].map((n) => (
            <button key={n} aria-pressed={n === panel} onClick={() => set({ panel: n })}>
              {n}
            </button>
          ))}
        </div>
        {followOnly ? (
          <FollowUp q={q} set={set} />
        ) : panel === screens[0] ? (
          <Explore q={q} set={set} />
        ) : panel === screens[1] ? (
          <Quality q={q} set={set} />
        ) : panel === screens[2] ? (
          <Calculator />
        ) : panel === screens[3] ? (
          <National />
        ) : (
          <Methods />
        )}
      </div>
      {followOnly ? <FollowUpPrint /> : <Print />}
    </article>
  );
}
function Insured() {
  const [age, setAge] = useState("90+"),
    [sex, setSex] = useState("Both");
  return (
    <Card
      label="Independent annual summary · 105,902,321 person-year records"
      title="Can insured people have a score of zero?"
    >
      <p>
        Yes. The separate insured register covers people matched to basic registers. At age 90+ in 2023,
        12,658 of 86,324 scored zero. This confirms that a zero can occur for someone with a valid
        insurance match. It cannot establish complete claims history for the individuals in the COVID
        file.
      </p>
      <div className="cp-controls">
        <Pick name="Insured age band" options={["70–79", "80–89", "90+"]} value={age} change={setAge} />
        <Pick name="Insured sex" options={sexes} value={sex} change={setSex} />
      </div>
      <Table
        columns={["Year", "Insured", "Score 0", "Share at 0", "Deaths at 0", "Died at 0", "Died at 1+"]}
        rows={insured.rows
          .filter((r) => r[1] === age && r[2] === sex)
          .map((r) => [
            r[0],
            num(+r[3]),
            num(+r[5]),
            f(+r[7]) + "%",
            num(+r[6]),
            f(+r[8]) + "%",
            f(+r[9]) + "%",
          ])}
      />
      <p className="rw-note">{insured.limitations}</p>
      <h3>What was recorded at death? · Ages 90+, both sexes</h3>
      <p>
        Across 2020–23, all 49,056 annual records at score zero had blank entries in all 16 condition
        fields. All 294,433 records at positive scores had at least one positive entry. This pattern
        shows how the file stores a zero score. A blank alone cannot identify a missing medical history.
      </p>
      <Table
        columns={[
          "Year",
          "Deaths at 0",
          "Dementia¹",
          "Diabetes",
          "Chronic kidney disease",
          "Heart failure",
          "Cancer",
        ]}
        rows={diagnoses.rows.map(([y, , , d, , ...causes]) => [y, num(d), ...causes.map((v) => num(v))])}
      />
      <p>
        Of 2,821 deaths at score zero, 323 (11.4%) had a recorded cause in the five selected groups. A
        condition recorded at death may have developed recently or been diagnosed only at death. These
        counts cannot measure how many earlier diagnoses were missed.
      </p>
      <p className="rw-note">
        ¹ Selected dementia and Alzheimer’s codes. The groups use the cause of death (DGP), in column
        order {diagnoses.codes.join(", ")}. This separate annual analysis always uses ages 90+ and both
        sexes.
      </p>
      <h3>How the cohorts differ at age 90 and above</h3>
      <Table
        columns={[
          "First positive year",
          "Eligible COVID records",
          "Score 0",
          "Zero share",
          "Insured zero share",
        ]}
        rows={insured.comparison.map(([year, n, z]) => [
          year,
          num(n),
          num(z),
          f((z * 100) / n, 1) + "%",
          f(
            Number(insured.rows.find((r) => r[0] === year && r[1] === "90+" && r[2] === "Both")![7]),
            1,
          ) + "%",
        ])}
      />
      <p>
        This fixed comparison uses both sexes and 1920–29 births in the infection cohort, compared with
        ages 90+ in the same year in the insured data. A person had to survive until entry and have no
        earlier dose. Later first infections therefore select different people as vaccine uptake changes.
        Annual death percentages and post-entry mortality rates are different measures.
      </p>
      <div className="rw-refs">
        <Link href={definition.sources[4].url}>NZIP · insured population</Link>
        <Link href={insured.sources[3].url}>Annual methods</Link>
        <Link href={insured.sources[1].url}>Data dictionary</Link>
      </div>
    </Card>
  );
}

function FollowUp({ q, set }: Props) {
  const { opening: o, confirmed, closing, weeks, links, allU, allV } = followup;
  const { stayedU: undosed } = o;
  const matched = q.followScope === "matched";
  const year = q.followYear === "2022" ? 2022 : 2023;
  const rows = closing.filter((c) => c.matched === matched && c.year === year);
  const paths = [
    ["Remained unvaccinated", undosed],
    ["Started a vaccine", o.switch],
    ["Vaccinated at opening", o.vaccinated],
  ] as const;
  const partition = [
    ["Died while unvaccinated", undosed.deaths],
    ["Started vaccination", o.switch.records],
    ["Later death record in 2024", undosed.laterDeath],
    ["No later event found", undosed.noLaterDeathOrDose],
  ] as const;
  return (
    <>
      <section className="dz-panel fu-hero">
        <div className="dz-large">
          <div className="vx-kicker">DCCI 0 · Unvaccinated at the start of 2022</div>
          <strong>{o.startU} records</strong>
          <p>
            Of {o.fixedBothYears} with no dose or death recorded through 2023, {undosed.laterDeath} have
            a death recorded in 2024. The other {undosed.noLaterDeathOrDose} have no later event in the
            file.
          </p>
        </div>
        <div>
          <div className="fu-band" aria-hidden="true">
            {partition.map(([name, total]) => (
              <i key={name} style={{ flex: total }} />
            ))}
          </div>
          <div className="fu-key">
            {partition.map(([name, total]) => (
              <div key={name}>
                <i />
                <span>{name}</span>
                <b>{total}</b>
              </div>
            ))}
          </div>
        </div>
      </section>
      <div className="oa-callout">
        <b>Mortality with confirmed follow-up · {confirmed.status}</b>
        <p>
          Neither group has linked residence, insurance and medical observation histories. A later death
          supports survival past 2023. It cannot verify where the person lived or whether their medical
          care and deaths were continuously observable. Silence in this file leaves that question open.
        </p>
      </div>
      <Card
        title="Who stayed in the original comparison?"
        label="Opening week of 3 January 2022 · before matching"
      >
        <Table
          columns={[
            "Group",
            "Records",
            "Deaths through 2023",
            "Later death",
            "Later dose only",
            "No later event",
          ]}
          rows={paths.map(([name, a]) => [
            name,
            a.records,
            a.deaths,
            a.laterDeath,
            a.laterDoseOnly,
            a.noLaterDeathOrDose,
          ])}
        />
        <p>
          The first two rows account for all {o.startU} initially unvaccinated records. The{" "}
          {o.switch.deaths} deaths after switching include the injection week if applicable. These groups
          describe recorded paths. People had to survive to receive a later dose.
        </p>
        <p>
          Of the {o.fixedBothYears} apparent unvaccinated survivors, {o.fixedAnyMatched} had a vaccinated
          comparison in at least one week. Only {o.fixedAllMatched} had one in all 104 weeks. A
          statistical match cannot establish follow-up.
        </p>
        <p className="rw-note">
          One of the {undosed.laterDeath} later death dates falls after the catalogue’s August 2024
          cutoff. Restricting the check to complete weeks through 25 August leaves{" "}
          {undosed.dateLimitedDeath}. No later dose, hospital field or Long COVID claim appears for any
          of the {o.fixedBothYears}.
        </p>
      </Card>
      <Card
        title="Which records have a later event?"
        label="Including later entrants · same first-infection record only"
      >
        <div className="oa-bar">
          <div className="oa-actions">
            {[2022, 2023].map((y) => (
              <button key={y} aria-pressed={year === y} onClick={() => set({ followYear: String(y) })}>
                End of {y}
              </button>
            ))}
          </div>
          <div className="oa-actions">
            {["All records", "Matched only"].map((s, i) => (
              <button
                key={s}
                aria-pressed={matched === !!i}
                onClick={() => set({ followScope: i ? "matched" : "all" })}
              >
                {s}
              </button>
            ))}
          </div>
        </div>
        <Table
          columns={[
            "Status",
            "Apparent survivors",
            "Later death",
            "Later dose only",
            "Clinical field only",
            "No later event",
          ]}
          rows={rows.map((c) => [
            c.arm,
            c.atYearEnd,
            c.laterDeath,
            c.laterDoseOnly,
            c.onlyClinicalField,
            c.noLaterEvent,
          ])}
        />
        <p>
          The table starts with records still in the analysis after the final week of {year}.{" "}
          {matched
            ? "Matched only requires a comparison in that final week."
            : "All records includes eligible people who entered later than January 2022."}{" "}
          The first available category from the left takes priority. A clinical field is a hospital date
          or a reported Long COVID claim. It is never used to certify follow-up.
        </p>
        <p className="rw-note">
          There is more time to observe later events after 2022 than after 2023. The vaccinated group can
          also have more opportunities to record another dose. The final column cannot measure the number
          of people who died or left the country.
        </p>
      </Card>
      <Card
        title="Where did the original person-time come from?"
        label="2022–23 · counts under the original assumptions"
      >
        <Table
          columns={[
            "Period",
            "Group",
            "Person-weeks",
            "Death that week",
            "Later death",
            "Later dose only",
            "Neither later event",
          ]}
          rows={weeks
            .filter((w) => w.matched === matched)
            .map((w) => [
              w.period,
              w.arm,
              num(w.weeks),
              num(w.deathWeek),
              num(w.laterLPZ),
              num(w.laterDoseOnly),
              num(w.noLaterDeathOrDose),
            ])}
        />
        <p>
          Each row divides the {matched ? "matched" : "full"} time in the prior analysis into four
          categories. A person can contribute many weeks. Only a strictly later death or vaccination
          counts in the two later-event columns. No future event qualifies a week for a mortality
          calculation.
        </p>
        <p>
          Across both years {allU.contributed} records contributed unvaccinated time and{" "}
          {allV.contributed} vaccinated time before matching. Of {allU.entryAfterStart} later entrants to
          unvaccinated time, some first qualified in 2023. {followup.participantsBoth} records
          contributed to both groups at different times. Two others left at the first dose of a different
          product.
        </p>
      </Card>
      <Card title="What can the registers establish?" label="Source check · 53 fields">
        <p>
          The weekly file uses a random identifier for each infection record. Later infection rows and
          the separate insured population release cannot be linked reliably. Among{" "}
          {num(followup.chronology.eligible)} eligible records, one recovery week occurs after the death
          week. We excluded administrative recovery and test-result dates as evidence of survival.
        </p>
        <p>
          To estimate mortality, the registry would need to verify residence, continuous insurance,
          linkage to medical care and death ascertainment through each week, including migration and
          deaths abroad. Count deaths while observable and stop at the first loss of coverage. Selecting
          only people with a later death or dose would select on the outcome or survival.
        </p>
        <p>
          For the original cohort, age is the age reached in 2021. Vaccinated weeks begin with the first
          Pfizer, Moderna or AstraZeneca injection week. The mortality comparison matched on week, sex,
          birth band and first-positive block. The working copy has 16,726 more rows than documented. We
          verified 35.7% of the official CSV bytes.
        </p>
        <p>
          <Link href={links.source}>Weekly data</Link> ·{" "}
          <Link href={links.methods}>Field definitions</Link> ·{" "}
          <Link href={links.insurance}>Insurance register</Link> ·{" "}
          <Link href={links.request}>Request an aggregate result</Link>
        </p>
      </Card>
    </>
  );
}
