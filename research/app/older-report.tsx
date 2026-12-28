"use client";
import { useEffect, useState, type ReactNode } from "react";
import { FileText, ArrowDownToLine, Printer, ArrowUpRight } from "lucide-react";
import cz from "../data/older/czech.json";
import ext from "../data/older/external.json";
import literature from "../data/older/literature.json";
import audit from "../data/older/provenance.json";
import OlderPrint from "./older-print";

type Cell = number | string | null;
type Values = Cell[];
type Query = Record<string, string>;
const factors = {
  age: ["77–101", "77–86", "87–101", "77–81", "82–86", "87–91", "92–96", "97–101"],
  product: ["All three", "Pfizer", "Moderna", "AstraZeneca"],
  dose: ["All", "1", "2", "3", "4", "5+"],
  sex: ["Both", "Female", "Male"],
  period: ["All", "2021 H1", "2021 H2", "2022 H1", "2022 H2", "2023 H1", "2023 H2"],
};
type Key = keyof typeof factors;
const name: Record<Key, string> = {
  age: "Age in 2021",
  product: "First vaccine",
  dose: "Current dose",
  sex: "Sex",
  period: "Period",
};
const keys = Object.keys(factors) as Key[];
const viewNames = ["Explore", "Dose timing", "Reliability", "Other countries", "File history"];
const rules = [{ name: "Original", rows: cz.rows }, ...cz.rules];
const official = "https://www.nzip.cz/data/2135-covid-19-prehled-populace";
const daily = "https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data";
const choose = (v: string, options: string[]) => (options.includes(v) ? v : options[0]);
function parameters() {
  return typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
}
function pretty(v: Cell | undefined) {
  return typeof v === "number"
    ? v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : "—";
}
const integer = (v: Cell | undefined) => (typeof v === "number" ? v.toLocaleString("en-US") : "—");
function ci(row?: Values) {
  if (!row || row.at(-2) == null) return "—";
  return pretty(row.at(-2)) + "–" + pretty(row.at(-1));
}
const rr = (row?: Values) => pretty(row?.at(-3));
const rate = (row: Values | undefined, k: number) =>
  row && Number(row[k + 1]) > 0 ? pretty((Number(row[k]) * 52178.5714) / Number(row[k + 1])) : "—";
function download() {
  const data = {
    title: "All-cause mortality · ages 77–101 in 2021",
    edition: "2026-12-28",
    methods:
      "First product across later doses. Current dose time ends before the next dose week. Weekly Czech person-weeks (broader uses person-days), English person-years. MH = R / S, log variance = varianceTerm / (R × S). Shared strata only. Missing intervals indicate limited information. Never add controls across groups. All findings exploratory. Both checks excludes pre-entry death conflicts and requires known test type.",
    weekly: official,
    daily,
    metrics: cz.columns.slice(5),
    sinceKeys: ["dose", "week"],
    currentKeys: ["currentBrand", "dose", "recipients", "changedFromFirst"],
    broaderKeys: ["ageRule", "age", "period"],
    czech: cz,
    external: ext,
    literature,
    provenance: audit,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
  a.download = "Mortality-77-101.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function Select({
  label,
  options,
  value,
  on,
}: {
  label: string;
  options: string[];
  value: string;
  on: (v: string) => void;
}) {
  return (
    <label className="rw-field">
      {label}
      <select aria-label={label} value={value} onChange={(e) => on(e.target.value)}>
        {options.map((x) => (
          <option key={x} value={x}>
            {x}
          </option>
        ))}
      </select>
    </label>
  );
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
function Link({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a target="_blank" rel="noreferrer" href={href}>
      {children} <ArrowUpRight size={14} />
    </a>
  );
}
function Card({ title, children, label }: { title: string; children: ReactNode; label?: string }) {
  return (
    <section className="rw-card">
      {label && <div className="vx-kicker">{label}</div>}
      <h3>{title}</h3>
      {children}
    </section>
  );
}
type Props = { q: Query; set: (p: Query) => void };
function Plot({
  points,
  on,
  selected,
}: {
  points: [string, Values | undefined][];
  on: (x: string) => void;
  selected: string;
}) {
  const pos = (n: Cell) => Math.min(100, Math.max(0, 50 + (Math.log2(Number(n)) * 100) / 6));
  return (
    <div className="oa-plot">
      <div className="oa-ruler">
        <span>Group</span>
        <span>
          <b>⅛</b>
          <b>1</b>
          <b>8</b>
        </span>
        <span>Ratio</span>
      </div>
      {points.map(([label, r]) => {
        const val = r?.at(-3),
          l = r?.at(-2),
          h = r?.at(-1);
        return (
          <button
            key={label}
            onClick={() => on(label)}
            aria-pressed={selected === label}
            title={label + " · " + rr(r) + " (" + ci(r) + ")"}
          >
            <span>{label}</span>
            <span className="oa-track">
              {l != null && h != null && (
                <i style={{ left: pos(l) + "%", width: pos(h) - pos(l) + "%" }} />
              )}
              {val != null && (
                <b className={Number(val) > 1 ? "above" : ""} style={{ left: pos(val) + "%" }} />
              )}
            </span>
            <strong>{rr(r)}</strong>
          </button>
        );
      })}
      <small>
        Rate ratio with 95% interval · log scale, clipped at edges. Select a row to inspect it.
      </small>
    </div>
  );
}
function Explore({ q, set }: Props) {
  const dim = keys.find((k) => k === q.by) ?? "age";
  const rule = rules.find((c) => c.name === q.rule) ?? rules[0];
  const picks = Object.fromEntries(keys.map((k) => [k, choose(q[k], factors[k])])) as Record<
    Key,
    string
  >;
  const map = new Map(rule.rows.map((r) => [r.slice(0, 5).join("|"), r.slice(5)]));
  function get(v: Partial<Record<Key, string>> = {}) {
    const x = { ...picks, ...v };
    return map.get([x.product, x.dose, x.age, x.sex, x.period].join("|"));
  }
  const selected = get();
  const group = dim === "age" ? factors.age.slice(3) : factors[dim].slice(1);
  const points = group.map((x) => [x, get({ [dim]: x })] as [string, Values | undefined]);
  const value = selected?.at(-3);
  const reset = () => set({ rule: "", age: "", dose: "", sex: "", period: "", by: "", product: "" });
  const split = (k: Key) => set({ by: k, [k]: factors[k][0] });
  return (
    <>
      <div className="oa-bar">
        <div className="oa-actions" aria-label="Compare groups">
          {keys.map((k) => (
            <button key={k} aria-pressed={k === dim} onClick={() => split(k)}>
              {name[k]}
            </button>
          ))}
        </div>
        <button className="oa-reset" onClick={reset}>
          Reset filters
        </button>
      </div>
      <div className="cp-controls">
        <Select
          label="Record checks"
          options={rules.map((r) => r.name)}
          value={rule.name}
          on={(rule) => set({ rule })}
        />
        {keys.map((k) => (
          <Select
            key={k}
            label={name[k]}
            options={factors[k]}
            value={picks[k]}
            on={(x) => set({ [k]: x })}
          />
        ))}
      </div>
      <section className="ft-hero dz-hero">
        <div className="dz-large">
          <div className="vx-kicker">Vaccinated vs still unvaccinated</div>
          <strong>{pretty(value)}</strong>
          <span>
            {ci(selected) !== "—"
              ? "95% CI " + ci(selected)
              : value == null
                ? "No supported estimate"
                : "Too few deaths for an interval"}
          </span>
          <p>
            {picks.age} years · {picks.sex === "Both" ? "Both sexes" : picks.sex} ·{" "}
            {picks.product === "All three" ? "All three vaccines" : picks.product} ·{" "}
            {picks.dose === "All" ? "All doses" : "Dose " + picks.dose} ·{" "}
            {picks.period === "All" ? "2021–23" : picks.period}
          </p>
          <small>
            {selected
              ? integer(selected[0]) +
                " vs " +
                integer(selected[2]) +
                " deaths in shared strata. Crude ratio " +
                pretty(selected[9]) +
                "."
              : "Fewer than 100 exposed person-weeks or no eligible observations."}
          </small>
        </div>
        <Plot points={points} selected={picks[dim]} on={(v) => set({ [dim]: v })} />
      </section>
      <div className="oa-callout">
        <b>Why the original 1.53 needs a second look</b>
        <p>
          Removing 206 records with a death reported before entry gives 1.38. Also requiring a recorded
          test type gives 1.16 (0.95–1.42). The latter estimate is 0.77 at ages 77–86 and 1.93 at 87–101.
          These checks change who is compared.
        </p>
        <button
          onClick={() =>
            set({
              rule: "Both checks",
              age: "87–101",
              by: "product",
              product: "",
              sex: "",
              period: "",
              dose: "",
            })
          }
        >
          Inspect ages 87–101 after both checks →
        </button>
        <button onClick={() => set({ panel: "Reliability" })}>Inspect the conflicting dates →</button>
      </div>
      <Card
        title={"Compare by " + name[dim].toLowerCase()}
        label="Deaths and person-weeks · V vaccinated / U unvaccinated"
      >
        <p>
          The first row follows every filter. Other rows vary {name[dim].toLowerCase()} only. A person
          can contribute unvaccinated time before their first dose. No waiting period applies.
        </p>
        <Table
          columns={[
            name[dim],
            "V deaths",
            "V weeks",
            "U deaths",
            "U weeks",
            "V rate",
            "U rate",
            "Crude",
            "Stratified",
            "95% CI",
          ]}
          rows={([["Selection", selected], ...points] as [string, Values | undefined][]).map(
            ([label, r]) => [
              label,
              ...[0, 1, 2, 3].map((k) => integer(r?.[k])),
              rate(r, 0),
              rate(r, 2),
              pretty(r?.[9]),
              <b key="ratio">{rr(r)}</b>,
              ci(r),
            ],
          )}
        />
        <p>
          Rates per 1,000 person-years use 365.25 days per year. Controls vary by row. Ratios compare
          people in the same week, sex, five-year birth group and 13-week first-positive block. Ages
          refer to the year 2021.
        </p>
        {selected && (
          <p className="rw-note">
            The selected comparison omits {integer(selected[7])} exposed weeks and {integer(selected[8])}{" "}
            exposed deaths without controls. A dash means unavailable. Intervals require at least ten
            deaths per group.
          </p>
        )}
      </Card>
      <Card
        title="The oldest participants after both checks"
        label="Ages 87–101 in 2021 · full follow-up"
      >
        <p>
          These fixed comparisons start with 152 deaths in 64,189 vaccinated person-weeks and 99 in
          59,159 unvaccinated person-weeks. The crude ratio is 1.42 and the stratified ratio is 1.93
          (1.39–2.67). The size of the difference depends on how the records are grouped.
        </p>
        <Table
          columns={["Group", "V deaths", "V weeks", "U deaths", "U weeks", "Ratio", "95% CI"]}
          rows={keys
            .filter((k) => k !== "age")
            .flatMap((k) =>
              factors[k].slice(1).map((label) => {
                const x = { product: "All three", dose: "All", sex: "Both", period: "All", [k]: label };
                const r = rules[2].rows
                  .find(
                    (r) =>
                      r[0] === x.product &&
                      r[1] === x.dose &&
                      r[2] === "87–101" &&
                      r[3] === x.sex &&
                      r[4] === x.period,
                  )
                  ?.slice(5);
                return [
                  k === "dose" ? "Dose " + label : label,
                  ...[0, 1, 2, 3].map((i) => integer(r?.[i])),
                  rr(r),
                  ci(r),
                ];
              }),
            )}
        />
        <p>
          Each set of rows describes overlapping records. Doses 2–4 have similar ratios. These data
          cannot isolate a cumulative dose effect. This age range was chosen after reviewing the data and
          the intervals do not account for that choice.
        </p>
      </Card>
      <Card title="When did rates diverge?" label={"All five birth bands · " + rule.name}>
        <p>
          This matrix keeps the selected vaccine, dose, record checks and sex. Select a cell to inspect
          the death counts above. A dot marks fewer than ten deaths in one or both groups.
        </p>
        <Table
          columns={["Age", ...factors.period.slice(1)]}
          rows={factors.age.slice(3).map((age) => [
            age,
            ...factors.period.slice(1).map((period) => {
              const r = get({ age, period }),
                n = r?.at(-3);
              return n == null ? (
                "—"
              ) : (
                <button
                  key={period}
                  className={
                    "oa-cell " + (r?.at(-2) == null ? "weak" : Number(n) > 1 ? "higher" : "lower")
                  }
                  aria-label={age + " " + period + " RR " + rr(r)}
                  onClick={() => {
                    set({ age, period, by: "period" });
                    document.querySelector(".oa-bar")?.scrollIntoView({ block: "start" });
                  }}
                >
                  {rr(r)}
                  {r?.at(-2) == null ? " ·" : ""}
                </button>
              );
            }),
          ])}
        />
      </Card>
      <Card title="What this cohort represents">
        <p>
          The original 8,562 first-infection records had a zero Deyo–Charlson comorbidity index (DCCI) at
          first positivity. A score of zero can miss illness or incomplete claims. The primary analysis
          follows each first vaccine through subsequent products. Dose-specific time ends at the next
          injection week. <Link href={official}>Czech Ministry of Health</Link>
        </p>
        <p>
          These are exploratory associations. Selection for vaccination, declining health, incomplete
          death linkage and chance findings across many comparisons can move the ratios. They cannot
          establish that vaccination caused or prevented a death.
        </p>
      </Card>
    </>
  );
}
function Timing({ q, set }: Props) {
  const dose = choose(q.number, ["1", "2", "3", "4", "5"]);
  return (
    <>
      <Card
        label="Original cohort · all ages 77–101 · both sexes"
        title="Which product was actually given?"
      >
        <p>
          These rows follow the manufacturer at the current injection. “Switched” counts people whose
          current product differs from their first brand. A third Pfizer dose after two AstraZeneca doses
          appears under Pfizer here and under AstraZeneca in Explore.
        </p>
        <Table
          columns={[
            "Product",
            "Dose",
            "Recipients",
            "Switched",
            "V deaths",
            "V weeks",
            "U deaths",
            "U weeks",
            "Ratio",
            "95% CI",
          ]}
          rows={cz.current.map((r) => [r[0], r[1], ...r.slice(2, 8).map(integer), rr(r), ci(r)])}
        />
        <p>
          One Janssen third dose is outside these three manufacturers. Updated formulations are grouped
          by manufacturer. The one sixth injection continued the fifth product. Each dose is compared
          with contemporaneous unvaccinated time. The recipients who lived to receive later doses are a
          selected group.
        </p>
      </Card>
      <Card
        label="Time since injection · all three first brands"
        title="The injection week stays in the count"
      >
        <div className="oa-actions">
          {["1", "2", "3", "4", "5"].map((x) => (
            <button key={x} aria-pressed={dose === x} onClick={() => set({ number: x })}>
              Dose {x}
            </button>
          ))}
        </div>
        <Table
          columns={["Weeks", "V deaths", "V weeks", "U deaths", "U weeks", "Ratio", "95% CI"]}
          rows={cz.since
            .filter((r) => r[0] === dose)
            .map((r) => [r[1], ...r.slice(2, 6).map(integer), rr(r), ci(r)])}
        />
        <p>
          Week zero is the entire ISO week containing the dose. It can include pre-injection days. Weeks
          0–2 overlap the first two rows and do not resolve exact days 0–20. Each window ends before the
          next dose. Later rows select people who have yet to receive another dose. Windows below 100
          exposed weeks are omitted.
        </p>
        <p className="rw-note">
          Few deaths occurred in the first three calendar weeks after each dose. Illness can delay a
          dose. Low early rates and high later rates can both reflect who proceeds to another dose.
        </p>
      </Card>
    </>
  );
}
function Reliability() {
  const m = cz.review;
  return (
    <>
      <Card
        title="Two fields disagree about survival to entry"
        label="Independent SQL check · 377 vs 256 deaths reproduced"
      >
        <p>
          In {m.conflicts} of 8,562 records, <code>Umrti</code> falls before entry. Of these,{" "}
          {m.missingLPZ} lack a matching death by the end of 2023 in the registry field{" "}
          <code>DatumUmrtiLPZ</code>. One has a later registry date. The original calculation relied on
          that registry field alone.
        </p>
        <p>
          Of the {m.conflicts}, {m.noDose} had no first dose during follow-up. Together the conflicting
          records contributed {integer(m.uTime)} unvaccinated and {integer(m.vTime)} vaccinated
          person-weeks before matching. The alternative calculation removes them from both groups without
          substituting a cause of death.
        </p>
        <p>
          In addition, {m.allMissingTest} positives lacked a test type, including {m.noTest} conflicts.
          “Both checks” excludes the conflicts and requires PCR or antigen documentation. This can change
          the study population in either direction. A missing test type does not establish a false
          positive.
        </p>
        <Table
          columns={["First positive", "Eligible", "Received one of three", "Death before entry"]}
          rows={m.index.map((r) => [r[0], ...r.slice(1).map(integer)])}
        />
        <p>
          These are ISO years. Only 63 of the 2,258 records first positive in 2021 received a study
          vaccine after entry. The 2022 group contributes no matched vaccinated time. Calendar years of
          follow-up differ from years of first infection.
        </p>
      </Card>
      <Card
        title="How much does the estimate move?"
        label="Sensitivity analysis · all three first brands"
      >
        <Table
          columns={["Change", "Eligible", "V deaths", "U deaths", "Ratio", "95% CI", "77–86", "87–101"]}
          rows={cz.checks.map((c) => [
            c.name,
            integer(c.profile.n),
            integer(c.values[0]),
            integer(c.values[2]),
            <b key="ratio">{rr(c.values)}</b>,
            ci(c.values),
            rr(c.split?.[0].values),
            rr(c.split?.[1].values),
          ])}
        />
        <p>
          The first row includes all five-year bands together. The final two columns show separate fits
          within each wider age range where available. Rows are alternative, overlapping analyses. The
          DCCI comparisons change the health criterion. The estimates for all scores and for DCCI 2+ also
          match on score. The hospital flag describes the first recorded infection. The ID cutoff tests
          truncation by row number. Using the earlier death date from either field to determine
          eligibility and follow-up yields 1.38 (1.13–1.68).
        </p>
        <p>
          The original model matches calendar week, sex, birth band and first-positive block. The
          calendar-only comparison uses the week alone. Adding age and sex changes the ratio again.
          Restricting to shared strata removes 83 of 339 control deaths in the original comparison. This
          can change the crude and stratified ratios substantially.
        </p>
      </Card>
      <Card title="What if we freeze exposure every six months?">
        <Table
          columns={[
            "Start",
            "Eligible",
            "Vaccinated",
            "Later start",
            "V deaths",
            "U deaths",
            "Ratio",
            "95% CI",
          ]}
          rows={cz.landmarks.map((k) => [
            k.week,
            integer(k.n),
            integer(k.v),
            integer(k.later),
            integer(k.values[0]),
            integer(k.values[2]),
            rr(k.values),
            ci(k.values),
          ])}
        />
        <p>
          Each analysis classifies original-cohort survivors at the indicated Monday, counting the whole
          injection week. It holds that assignment fixed for up to 26 weeks, even for later starters. The
          increase persists in 2022 and early 2023. This tests shifting group membership. It cannot
          remove differences in frailty at the starting date.
        </p>
      </Card>
      <Card title="How to reproduce the comparison">
        <p>
          Start at the later of four week numbers after the first positive and the first Monday of the
          next calendar year after its ISO year. This accounts for a comorbidity score that can include
          the index year. Require survival and no earlier dose. Earlier entry drops the calendar-year
          rule. Follow to death or 31 December 2023 inclusive. “Before rollout” ends before the week of
          21 December 2020.
        </p>
        <p>
          For each common stratum, V and U denote exposed and unvaccinated person-weeks, A and B their
          respective deaths. The Mantel–Haenszel rate ratio is R / S, with R = Σ AU/(V+U) and S = Σ
          BV/(V+U). Approximate log variance is Σ (A+B) VU/(V+U)² divided by RS. Intervals are nominal.
          The age split was explored after examining the data.
        </p>
        <p>
          The underlying records represent infection episodes. They lack a shared person key across
          repeat infections. Neither residence nor full medical and death-record linkage can be verified
          here. <Link href={official}>Source definitions</Link>
        </p>
      </Card>
    </>
  );
}
function Abroad({ q, set }: Props) {
  const fields = { age: "Age", sex: "Sex", period: "Period", dose: "Dose", window: "Days since dose" };
  const dims = Object.keys(fields) as (keyof typeof fields)[];
  const options = (k: keyof typeof fields) => [...new Set(ext.rows.map((r) => r[k]))];
  const read = (k: keyof typeof fields) => choose(q["uk" + k], options(k));
  const row = ext.rows.find((r) => dims.every((k) => read(k) === r[k]));
  const overlap = "Apr 2021 – Dec 2022";
  return (
    <>
      <Card
        title="The same dates in England and Czechia"
        label="Recalculated · April 2021 through December 2022"
      >
        <p>
          Both comparisons include any product from the first vaccination day. They match month, sex and
          age band. Neither source supports restriction to previous infection and zero recorded risk in
          this comparison.
        </p>
        <Table
          columns={["Age", "Czech ratio", "95% CI", "England ratio", "95% CI"]}
          rows={["80+", "80–89", "90+"].map((age) => {
            const c = cz.broader.find(
              (r) => r[0] === "Year reached" && r[1] === age && r[2] === overlap,
            );
            const e = ext.rows.find(
              (r) =>
                r.period === overlap &&
                r.age === age &&
                r.sex === "Both" &&
                r.dose === "Any" &&
                r.window === "0+",
            )!;
            return [age, rr(c), ci(c), pretty(e.ratio), pretty(e.low) + "–" + pretty(e.high)];
          })}
        />
        <p>
          England measures age at month start. The Czech <Link href={daily}>daily file</Link> provides
          birth year only. Assigning a July birthday instead of the age reached that year changes the
          Czech 80+ estimate to 0.58. These broader comparisons do not resolve the older Czech subgroup.
        </p>
      </Card>
      <Card title="Inspect England’s monthly mortality tables" label="ONS · April 2021 through May 2023">
        <div className="cp-controls">
          {dims.map((k) => (
            <Select
              key={k}
              label={fields[k]}
              value={read(k)}
              options={options(k)}
              on={(v) => set({ ["uk" + k]: v })}
            />
          ))}
        </div>
        {row ? (
          <>
            <Table
              columns={["Vaccination", "Deaths", "Person-years", "Deaths / 1,000 PY"]}
              rows={[
                ["Vaccinated", integer(row.vDeaths), integer(row.vTime), pretty(row.vRate)],
                ["Unvaccinated", integer(row.cDeaths), integer(row.cTime), pretty(row.cRate)],
              ]}
            />
            <p>
              <b>
                Rate ratio {pretty(row.ratio)} · 95% CI {pretty(row.low)}–{pretty(row.high)}
              </b>{" "}
              across {row.strata} shared strata. {row.suppressedCells} suppressed cells and{" "}
              {integer(row.omittedYears)} person-years omitted. Including published time and assigning
              zero or two deaths per suppressed cell gives {pretty(row.sensitivityZero)} and{" "}
              {pretty(row.sensitivityTwo)}.
            </p>
          </>
        ) : (
          <p className="rw-note">
            No comparable published time for this combination. Try combining periods or doses.
          </p>
        )}
        <p>
          Days refer to the current dose. H1 2021 starts in April, H1 2023 ends in May. Deaths below
          three may be withheld, which can disproportionately affect early estimates.
        </p>
        <p>
          <Link href={ext.sources[0].url}>ONS Table 4</Link> ·{" "}
          <Link href={ext.sources[1].url}>Definitions and corrections</Link>
        </p>
        {ext.findings
          .filter((x) => !x.title.includes("Dutch"))
          .map((x) => (
            <details className="cp-check" key={x.title}>
              <summary>{x.title}</summary>
              <p>{x.detail}</p>
            </details>
          ))}
      </Card>
      {literature.map((s) => (
        <Card key={s.country} title={s.country} label={"Published · " + s.measure}>
          <p>{s.finding}</p>
          <Table columns={s.columns} rows={s.rows} />
          <p>{s.note}</p>
          <Link href={s.url}>
            {s.title} · {s.location}
          </Link>
        </Card>
      ))}
      <Card title="Netherlands" label="Crude rate calculation and published models">
        {ext.findings
          .filter((x) => x.title.includes("Dutch"))
          .map((x) => (
            <p key={x.title}>{x.detail}</p>
          ))}
        <Link href={ext.sources[2].url}>CBS and RIVM · Appendix 4</Link>
      </Card>
    </>
  );
}
function History() {
  return (
    <>
      <Card
        title="16,726 more rows than the methods document"
        label="Czech population file · provenance"
      >
        <p>
          We counted 12,597,668 data rows. The methodology lists 12,580,942. A row is an infection
          episode or a placeholder. This difference cannot be read as a count of people or deaths.
        </p>
        <p>
          Repeat infections added in late 2024 cannot directly enter this analysis, which requires a
          first infection and stops follow-up in 2023. Historical changes to individual records would
          require the original dated file for a complete check.
        </p>
        <p className="rw-note">
          As a stress test we removed all IDs above 12,580,942. This drops 45 eligible records and
          changes the original ratio from 1.535 to 1.541. IDs do not identify amendments. We cannot
          assume that this subset reconstructs the earlier release.
        </p>
        <p>
          The verified byte ranges cluster in the first 40% of the file. The result is a partial
          verification of the mirror.
        </p>
      </Card>
      {audit.sections.map((s) => (
        <Card key={s.id} title={s.title} label={s.period}>
          <p>{s.summary}</p>
          <Table
            columns={s.columns}
            rows={s.rows.map((r) =>
              r.map((x) => (typeof x === "number" ? x.toLocaleString("en-US") : x)),
            )}
          />
          <p>{s.method}</p>
          <p className="rw-note">{s.limitations}</p>
          <div className="rw-refs">
            {s.refs.map((ref, i) => {
              const a = audit.sources.find((a) => a.id === ref.id);
              return a ? (
                <Link key={i} href={a.url}>
                  {a.issuer} · {ref.at}
                </Link>
              ) : null;
            })}
          </div>
        </Card>
      ))}
    </>
  );
}
export default function Older({ portable = false, tabs }: { portable?: boolean; tabs?: ReactNode }) {
  const [q, setQ] = useState<Query>(parameters);
  useEffect(() => {
    const read = () => setQ(parameters());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function set(p: Query) {
    const next = { ...q, ...p };
    const url = "?" + new URLSearchParams(next);
    try {
      history.replaceState(null, "", url);
    } catch {
      /* Some offline viewers restrict file URLs. */
    }
    setQ(next);
    if (p.panel) window.scrollTo(0, 0);
  }
  const panel = choose(q.panel, viewNames);
  return (
    <article className="vx rw ft cp dz oa">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality audit <span /> Czechia · 2021–23
            </div>
            <h1>All-cause mortality at ages 77–101</h1>
            <small>Prior infection · Zero recorded comorbidity score · 28 Dec 2026</small>
          </div>
          <div className="vx-actions">
            <button onClick={download}>
              <ArrowDownToLine size={16} />
              Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print report
              </button>
            ) : (
              <a className="vx-pdf" href="/static/mortality-77-101.pdf" download="Mortality-77-101.pdf">
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabs}
        <div className="oa-nav" role="group" aria-label="Older cohort analysis">
          {viewNames.map((n) => (
            <button key={n} aria-pressed={n === panel} onClick={() => set({ panel: n })}>
              {n}
            </button>
          ))}
        </div>
        {panel === "Explore" ? (
          <Explore q={q} set={set} />
        ) : panel === "Dose timing" ? (
          <Timing q={q} set={set} />
        ) : panel === "Reliability" ? (
          <Reliability />
        ) : panel === "Other countries" ? (
          <Abroad q={q} set={set} />
        ) : (
          <History />
        )}
      </div>
      <OlderPrint />
    </article>
  );
}
