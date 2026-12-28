"use client";
import aggregates from "../data/dossiers/aggregates.json";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ArrowDownToLine,
  ChevronRight,
  ChevronLeft,
  Search,
  FileText,
  BookOpen,
  Calculator,
  ScanLine,
  Layers,
  Users,
  ScrollText,
  Printer,
  FolderLock,
  ArrowRight,
  Scale,
  ChevronDown,
  ExternalLink,
} from "lucide-react";
import {
  sponsors,
  states,
  findings,
  sources,
  lookup,
  company,
  fmt,
  scans,
  rasters,
  replay,
  reportJSON,
  pages,
  snapshot,
  docCount,
  sensitive,
  byFile,
  type RecordFile,
  type Finding,
  type Company,
  type Result,
} from "./vaccines";

const keys = Object.keys(sponsors) as Company[];
const types = Object.keys(states) as Result[];
const areas = Array.from(new Set(findings.map((f) => f.area))).sort();
const tabs = {
  evidence: "Findings",
  participants: "Participant flow",
  math: "Calculations",
  images: "Image review",
  sources: "Source files",
  methods: "Scope & limits",
};
type Tab = keyof typeof tabs;
const companies: Record<Company, [string, string, string, string]> = {
  pfizer: [
    "Comirnaty",
    "pfizer-eu-deaths",
    "Death fields changed between EU versions",
    "pfizer-primary",
  ],
  moderna: [
    "Spikevax",
    "moderna-teen",
    "Adolescent case counts conflict in one briefing",
    "moderna-primary",
  ],
  az: [
    "Vaxzevria",
    "az-interim",
    "The monitoring board challenged the interim release",
    "az-oxford-interim",
  ],
};
const stats = Object.values(scans);
const fractions = stats.reduce((t, s) => t + (s.fractions?.total ?? 0), 0);
const flags = stats.flatMap((s) => s.fractions?.flags ?? []);
const participantRows = stats.reduce((t, s) => t + (s.registry?.stats.rows ?? 0), 0);
const numberOfImages = stats.reduce((t, s) => t + (s.screened ?? 0), 0);
const readFile = (s: RecordFile, page?: number) =>
  s.url.split("#")[0] +
  (page && s.file.endsWith(".pdf") && !s.url.endsWith(".zip") ? "#page=" + page : "");
const find = (id: string) => findings.find((f) => f.id === id)!;
const questionCount = (type: Result) => findings.filter((f) => f.state === type).length;
const examples = [
  "pfizer-eu-deaths",
  "pfizer-crossover",
  "moderna-teen",
  "moderna-safety-data",
  "az-interim",
  "az-first-dose",
];
function exportData() {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(reportJSON, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "covid-lens-vaccines-2026-12-27.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function Badge({ value }: { value: Result }) {
  return (
    <span className="vx-badge" data-value={value}>
      <i />
      {states[value]}
    </span>
  );
}
function References({ f }: { f: Finding }) {
  return (
    <div className="vx-refs">
      {f.refs.map((r, i) => {
        const s = lookup[r.id];
        return (
          <a key={i} href={readFile(s, r.page)} target="_blank" rel="noreferrer">
            <FileText size={16} />
            <span>
              <b>
                {s.issuer} · {s.date}
              </b>
              <span>
                {s.title} · {r.at}
              </span>
            </span>
            <ArrowUpRight size={16} />
          </a>
        );
      })}
    </div>
  );
}
function Calculation({ f }: { f: Finding }) {
  const c = f.calc!;
  const label =
    c.type === "rate" ? (f.id === "az-oxford-interim" ? "person-days" : "person-years") : "people";
  return (
    <div className="vx-calc">
      <div>
        <b>Reported {c.reported}%</b>
        <b>Recalculated {replay(f).toFixed(2)}%</b>
      </div>
      <code>
        100 × [1 − ({fmt(c.cases[0])} / {fmt(c.base[0])}) ÷ ({fmt(c.cases[1])} / {fmt(c.base[1])})]
      </code>
      <small>
        Vaccine then control · Cases per{" "}
        {label === "people" ? "group of participants" : "exposure in " + label}. Crude {c.type} ratio,
        without model adjustment.
      </small>
    </div>
  );
}
type Matrix = { columns: string[]; rows: string[][]; note: string };
const comparisons: Record<string, Matrix> = {
  "pfizer-eu-deaths": {
    columns: ["EU reporting field", "26 Aug 2023", "28 Sep 2023"],
    rows: [
      ["Death columns above zero", "0 of 28", "6 of 28"],
      ["Age 16+ vaccine column", "0", "60"],
      ["Age 16+ placebo column", "0", "21"],
      ["Window after last dose", "9,999 days", "6 months"],
    ],
    note: "Matched by reporting group name. The groups overlap and follow-up differs. Do not compare these columns as treatment risks.",
  },
  "moderna-teen": {
    columns: ["P203 · ages 12–17", "Table 6", "Table 21"],
    rows: [
      ["Vaccine cases", "2 / 2,139", "1 / 2,139"],
      ["Placebo cases", "7 / 1,045", "7 / 1,042"],
      ["Reported efficacy", "93.3%", "93.3%"],
    ],
    note: "Both rows use the CDC definition. Table 21 provides incidence rates with a dated cutoff.",
  },
  "az-interim": {
    columns: ["US-led trial", "22 Mar 2021", "25 Mar 2021"],
    rows: [
      ["Analysis", "Interim", "Primary"],
      ["Cases", "141", "190"],
      ["Reported efficacy", "79%", "76%"],
    ],
    note: "The monitoring board raised its concern on 23 March. New case accrual can change an estimate.",
  },
  "az-first-dose": {
    columns: ["First-dose cohort", "Vaccine", "Placebo"],
    rows: [
      ["Table S6 denominator", "20,589", "10,300"],
      ["Cases", "287", "303"],
      ["Remainder", "20,302", "9,997"],
      ["Denominator in prose", "20,302", "9,997"],
    ],
    note: "The prose uses the number without a case in each group where the full population would be expected.",
  },
  "pfizer-crossover": {
    columns: ["After crossover", "FDA text", "Recalculated"],
    rows: [
      ["Any adverse event", "2.5%", "25.02%"],
      ["At least one related event", "2.3%", "23.09%"],
      ["Severe event", "0.1%", "0.73%"],
    ],
    note: "The denominator is 19,525 in each row. These groups can overlap.",
  },
  "moderna-attended": {
    columns: ["Medically attended", "FDA text", "Recalculated"],
    rows: [
      ["All · 178 / 14,750", "12.1%", "1.21%"],
      ["Related · 197 / 14,750", "3.1%", "1.34%"],
    ],
    note: "The displayed counts are inconsistent with the subset relationship. Neither recalculation resolves the true rate.",
  },
  "pfizer-imbalance": {
    columns: ["Reason · age 16+", "Vaccine", "Placebo"],
    rows: [
      ["Randomized", ...aggregates.pfizer.age16plus.randomized.map(fmt)],
      ["Outside analysis", ...aggregates.pfizer.age16plus.excluded.map(fmt)],
      ["Other major deviations", ...aggregates.pfizer.age16plus.any_reason.deviations.map(fmt)],
      ["Only that reason", ...aggregates.pfizer.age16plus.sole_reason.deviations.map(fmt)],
      ["Early unblinding", ...aggregates.pfizer.age16plus.any_reason.early_disclosure.map(fmt)],
    ],
    note: "Reconstructed from the FDA release of the Pfizer subject file. Reasons overlap.",
  },
};
function MatrixTable({ data }: { data: Matrix }) {
  return (
    <div className="vx-matrix">
      <table>
        <thead>
          <tr>
            {data.columns.map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map(([heading, a, b]) => (
            <tr key={heading}>
              <th scope="row">{heading}</th>
              <td>{a}</td>
              <td>{b}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <small>{data.note}</small>
    </div>
  );
}
function OverviewChecks() {
  const totals = stats.map((s) => s.registry);
  return (
    <section className="vx-chapter vx-quant">
      <h2>Quantitative checks</h2>
      <h3>Early symptomatic COVID-19 estimates</h3>
      <MatrixTable
        data={{
          columns: ["Analysis", "Reported", "Case rate replay"],
          rows: keys.map((k) => {
            const f = find(companies[k][3]);
            return [sponsors[k], f.calc!.reported + "%", replay(f).toFixed(2) + "%"];
          }),
          note: "Each trial has its own population, case definition and time window. AstraZeneca refers to the Oxford pooled interim result. This comparison checks arithmetic only.",
        }}
      />
      <h3>Participants excluded from the Pfizer efficacy analysis</h3>
      <MatrixTable data={comparisons["pfizer-imbalance"]} />
      <p>
        Product administration errors explain much of the difference in major deviations. When the FDA
        restored the 43 participants excluded over investigator oversight, the rounded first-dose
        estimate stayed at 87.6%.
      </p>
      <h3>Archive coverage</h3>
      <p>
        {fmt(fractions)} fractions were screened, including{" "}
        {fmt(stats.reduce((t, s) => t + (s.fractions?.positive ?? 0), 0))} with positive numerators. The
        screen flagged {flags.length} occurrences. They include repeated rows across versions and six
        cells explained by a unit correction.
      </p>
      <p>
        {fmt(participantRows)} adverse-event rows and{" "}
        {fmt(totals.reduce((t, s) => t + (s?.intervals ?? 0), 0))} numeric interval entries passed simple
        bounds checks in seven posted results records. Two event rows lacked complete counts. The{" "}
        {totals.reduce((t, s) => t + (s?.flow.length ?? 0), 0)} populated group-period balances
        reconciled arithmetically.
      </p>
      <p>
        {numberOfImages} embedded image occurrences were screened. The {rasters.exact.length} repeated
        groups and {rasters.near.length} additional similar pairs include logos, layout graphics and
        repeated charts. Reviewed examples did not establish manipulation.
      </p>
      <p>
        The participant checks used two Pfizer files with the same{" "}
        {fmt(aggregates.pfizer.unique_records_per_release)} subject keys and two Moderna files. A fifth
        file in JMP format was archived and its digest verified. No individual records are included in
        this report.
      </p>
    </section>
  );
}

function Entry({ f, print = false }: { f: Finding; print?: boolean }) {
  return (
    <article className={"vx-entry" + (print ? " vx-print-entry" : "")}>
      <div className="vx-tags">
        <Badge value={f.state} />
        <span>
          {sponsors[company(f)]} · {f.area}
        </span>
      </div>
      <h2>{f.title}</h2>
      <p className="vx-lede">{f.summary}</p>
      {comparisons[f.id] && <MatrixTable data={comparisons[f.id]} />}
      <h3>What the records show</h3>
      <p>{f.evidence}</p>
      {f.calc && <Calculation f={f} />}
      <h3>What it means</h3>
      <p>{f.interpretation}</p>
      <div className="vx-next">
        <b>Next verification</b> {f.next}
      </div>
      <h3>Evidence · {f.refs.length}</h3>
      <References f={f} />
    </article>
  );
}
function Methods() {
  return (
    <div className="vx-method">
      <h2>Scope and limits</h2>
      <p>
        This review covers selected original vaccine trials, official statements, trial registries,
        regulator reviews, later safety communications and trial publications. It includes several
        pediatric and pregnancy studies. The snapshot date is {snapshot}. A page count measures files
        processed. Only the cited sections and specified checks received detailed review.
      </p>
      <h3>How to read the classifications</h3>
      {types.map((s, i) => (
        <div className="vx-methodrow" key={s}>
          <Badge value={s} />
          <p>
            {
              [
                "A documented discrepancy, procedural failure or formal challenge. Some were subsequently corrected. The writer may be a sponsor, regulator or study author.",
                "A difference or gap that needs more records to resolve. Missing evidence alone cannot establish improper conduct.",
                "A plausible explanation or a documented reconciliation. Read the remaining uncertainty in each entry.",
                "The specified calculation or consistency check held. This does not certify the entire trial.",
              ][i]
            }
          </p>
        </div>
      ))}
      <h3>Design and data integrity</h3>
      <p>
        We compared masking by role, analysis populations, exclusions, enrollment, cutoffs, amendments,
        testing, case adjudication, timing, adverse events and public wording. We distinguish serious
        events from symptom severity, spontaneous reports from verified outcomes, and absolute event
        counts from exposure-adjusted rates. Selection into a subgroup or crossing over can change the
        comparison. A reported error does not establish intent.
      </p>
      <h3>Reproducibility</h3>
      <p>
        The source inventory includes each issuer and SHA-256. Trial extract dates refer to public
        release batches. A digest identifies the copy analyzed. Sources can change. Physical PDF pages
        count cover sheets. Repeated analyses, releases and duplicated figures are linked to a common
        trial. Individual entries may concern the same underlying problem. Counts measure review work and
        must not be used to rank products.
      </p>
      <h3>What the automated checks miss</h3>
      <p>
        PDF inspection uses extracted text and rendered pages. Many tables have complex headings, line
        breaks or rasterized values. Rounding checks address only matched fractions. We test the ordering
        of numeric interval bounds around point estimates, participant balances and basic event-count
        constraints. These checks cannot authenticate observations, source code, photographs or
        laboratory measurements. Full-frame image comparisons cannot exclude local edits or manipulation
        of vector graphics.
      </p>
      <h3>Missing records</h3>
      <p>
        We analyzed four FDA releases covering Pfizer and Moderna. We verified a fifth file in JMP format
        without decoding it. No equivalent AstraZeneca participant file was verified. The registry
        describes a controlled application for access. We lack a complete set of signed consent forms,
        site and pharmacy logs, clinical charts, randomization and masking logs, instrument files, source
        images, internal communications and original program execution histories. No assessment of motive
        is possible from these materials alone.
      </p>
      <p>
        The audit does not cover every submission, amended formulation, age group, lot, manufacturing
        inspection or country. The COV003 Brazil registration was unavailable from ISRCTN during
        collection. Its published pooled program is represented. This is a research audit, without
        independent clinical adjudication.
      </p>
      <h3>Next stage · population outcomes</h3>
      <p>
        Keep trial estimates separate from observational risks. Compare like periods, circulating
        variants, prior infection, age, sex, underlying risk, dose, time since dose and healthcare use.
        Align time zero, outcome definitions, person-time, censoring and testing. Include adverse events,
        disease, hospitalization and all-cause mortality. Estimate absolute risks with uncertainty and
        test missingness, confounding and alternative definitions. No real-world benefit–harm comparison
        is claimed here.
      </p>
    </div>
  );
}
function PrintReport() {
  return (
    <div className="vx-print">
      <section className="vx-front">
        <div className="vx-kicker">COVID Lens / Trial integrity · {snapshot}</div>
        <h1>COVID-19 vaccine audit</h1>
        <p className="vx-lede">Pfizer / BioNTech, Moderna and AstraZeneca</p>
        <h2>Executive summary</h2>
        <p>
          We found documented discrepancies in public statements, trial conduct and regulatory tables.
          The reviewed records do not establish deliberate deception or fabricated patient observations.
          Several early symptomatic disease efficacy estimates can be reproduced closely from published
          case counts and follow-up. Those results do not settle long-term safety, transmission or
          mortality.
        </p>
        <p>
          {docCount} document files · {fmt(pages)} PDF pages · {sensitive} restricted data files ·{" "}
          {findings.length} review entries
        </p>
        {examples.map((id) => (
          <div key={id}>
            <h3>
              {sponsors[company(find(id))]} · {find(id).title}
            </h3>
            <p>{find(id).summary}</p>
          </div>
        ))}
        <p>
          See each entry for its evidence, limitations and source links. Counts include related
          observations and corrections. They are unsuitable for comparing manufacturers.
        </p>
      </section>
      <section className="vx-print-method">
        <Methods />
      </section>
      <OverviewChecks />
      {keys.map((k) => (
        <section key={k} className="vx-chapter">
          <h1>{sponsors[k]}</h1>
          {findings
            .filter((f) => company(f) === k)
            .map((f) => (
              <Entry f={f} key={f.id} print />
            ))}
        </section>
      ))}
      <section className="vx-chapter">
        <h1>Source inventory</h1>
        <p>Click a title for the provider record. The SHA-256 digest identifies the reviewed copy.</p>
        {sources.map((s) => (
          <div className="vx-print-file" key={s.id}>
            <a href={s.url}>{s.title}</a>
            <p>
              {s.issuer} · {s.date} · {s.pages ? s.pages + " pages" : s.file}
            </p>
            <code>{s.sha256}</code>
          </div>
        ))}
      </section>
    </div>
  );
}
function Sources({ list }: { list: RecordFile[] }) {
  return (
    <div className="vx-section">
      <h2>
        Source inventory <small>{list.length} files</small>
      </h2>
      <p>
        Each record links to its provider. Expand a row for the file fingerprint. ClinicalTrials.gov
        dates are the registry update dates. Participant files are excluded from shared downloads.
      </p>
      {list.map((s) => (
        <details className="vx-file" key={s.id}>
          <summary>
            <span>{s.date}</span>
            <div>
              <b>{s.title}</b>
              <small>
                {s.issuer} · {s.pages ? s.pages + " pages" : s.file.split(".").pop()?.toUpperCase()} ·{" "}
                {fmt(Math.round(s.bytes / 1024))} KB
              </small>
            </div>
            <ChevronDown size={16} />
          </summary>
          <div>
            <p>{s.file}</p>
            <code>SHA-256 {s.sha256}</code>
            <a href={s.url} target="_blank" rel="noreferrer">
              Open provider record <ExternalLink size={14} />
            </a>
            {s.member && <p>Release member · {s.member}</p>}
          </div>
        </details>
      ))}
    </div>
  );
}
function Flow({ list }: { list: RecordFile[] }) {
  const docs = list.filter((s) => scans[s.file]?.registry);
  return (
    <div className="vx-section">
      <h2>Participant accounting</h2>
      <p>
        Each line checks one trial group in one period. The bar shows completion within that period. Open
        follow-up and booster groups can include the same people. A switch into the next period can count
        as noncompletion. Expand a group to inspect the reasons.
      </p>
      {docs.map((s) => {
        const r = scans[s.file].registry!;
        return (
          <section className="vx-trial" key={s.id}>
            <h3>
              <a
                href={"https://clinicaltrials.gov/study/" + s.id + "?tab=results"}
                rel="noreferrer"
                target="_blank"
              >
                {s.title.replace(" · Registry and results", "")} <ArrowUpRight size={14} />
              </a>
            </h3>
            <small>
              {fmt(r.stats.rows)} adverse-event rows · {fmt(r.intervals)} numeric intervals ·{" "}
              {r.flags.length} invalid bounds · {r.stats.missing ?? 0} missing event rows skipped
            </small>
            {r.flow.map((x) => (
              <details key={x.group + x.period}>
                <summary>
                  <div>
                    <small>
                      {x.period} · {x.group}
                    </small>
                    <b>{x.label}</b>
                  </div>
                  <div>
                    <span className="vx-meter">
                      <i style={{ width: (100 * x.counts[1]) / x.counts[0] + "%" }} />
                    </span>
                    <small>
                      {fmt(x.counts[1])} / {fmt(x.counts[0])} completed
                    </small>
                  </div>
                  <ChevronDown size={16} />
                </summary>
                <div className="vx-reasons">
                  <b>
                    {fmt(x.counts[2])} did not complete ·{" "}
                    {x.balanced ? "Totals reconcile" : "Check the balance"}
                  </b>
                  {Object.entries(x.reasons).map(([k, n]) => (
                    <div key={k}>
                      <span>{k}</span>
                      <b>{fmt(n ?? 0)}</b>
                    </div>
                  ))}
                </div>
              </details>
            ))}
          </section>
        );
      })}
    </div>
  );
}
function MathView({ list, open }: { list: Finding[]; open: (id: string) => void }) {
  const all = list.filter((f) => f.calc);
  return (
    <div className="vx-section">
      <h2>Efficacy calculations</h2>
      <p>
        These are crude checks of published risk or rate ratios for each specified analysis. A gap can
        reflect adjustment, rounding or different follow-up. Estimates come from different populations
        and periods. None is a head-to-head comparison.
      </p>
      {all.map((f) => (
        <details className="vx-eq" key={f.id}>
          <summary>
            <div>
              <small>
                {sponsors[company(f)]} · {f.calc!.type === "rate" ? "Person-time" : "Risk"}
              </small>
              <b>{f.title}</b>
            </div>
            <div>
              <small>Reported</small>
              {f.calc!.reported}%
            </div>
            <div>
              <small>Replay</small>
              {replay(f).toFixed(2)}%
            </div>
            <ChevronDown size={16} />
          </summary>
          <Calculation f={f} />
          <button onClick={() => open(f.id)}>
            Read the analysis <ArrowRight size={15} />
          </button>
        </details>
      ))}
      <h2>Printed fractions</h2>
      <p>
        Across the full archive, {fmt(fractions)} fractions matched the extraction rules, including
        repeated versions and zero counts. {flags.length} occurrences fall outside rounding tolerance.
        The six cases on page 28 of the Moderna FDA briefing were later labeled as person-time. Repeat
        appearances are shown together.
      </p>
      {sources
        .filter((s) => scans[s.file]?.fractions?.flags.length)
        .map((s) => (
          <div className="vx-fractions" key={s.id}>
            <h3>
              {s.issuer} · {s.title}
            </h3>
            {scans[s.file].fractions!.flags.map((x, i, a) => {
              const same = a.filter((y) => JSON.stringify(y) === JSON.stringify(x));
              if (same[0] !== x) return null;
              return (
                <a key={i} href={readFile(s, x.page)} target="_blank" rel="noreferrer">
                  <span>
                    p. {x.page}
                    {same.length > 1 ? " ×" + same.length : ""}
                  </span>
                  <span>
                    {fmt(x.n)} / {fmt(x.d)}
                  </span>
                  <span>{x.reported}%</span>
                  <strong>→ {x.computed.toFixed(3)}%</strong>
                </a>
              );
            })}
          </div>
        ))}
      <p>
        Detection requires a visible fraction with an adjacent percentage or a same-line decimal in
        brackets. Bound checks use the printed inequality. Other values receive half a unit of rounding
        tolerance at the displayed precision. Scanned images and complex cells may be missed.
      </p>
    </div>
  );
}
function Images({ open }: { open: (id: string) => void }) {
  return (
    <div className="vx-section">
      <h2>Image reuse</h2>
      <p>
        The scan covered {numberOfImages} embedded image occurrences, including logos and page
        decorations. {rasters.exact.length} groups repeat exactly. {rasters.near.length} additional pairs
        met a strict similarity threshold. The reviewed examples below show reuse of the same analysis or
        PDF layout. We found no verified example of an image presented as an unrelated experiment.
      </p>
      {["az-figures", "pfizer-figures", "moderna-figures"].map((id) => (
        <button className="vx-jump" key={id} onClick={() => open(id)}>
          <ScanLine size={17} />
          <span>{find(id).title}</span>
          <ChevronRight size={16} />
        </button>
      ))}
      <h3>Full comparison log</h3>
      <p>
        Decoded RGB images had sides ≥100 pixels and area between 40,000 and 24 million pixels. Exact
        groups use matching dimensions and pixels. For {rasters.textured} distinct textured images,
        grayscale comparisons used 96 × 96 pixels, eight rotations and reflections, aspect ratios within
        3.5%, mean absolute error ≤3/255 and correlation ≥0.985. Local edits, clipping masks and vector
        drawings require separate inspection.
      </p>
      {[
        ...rasters.exact.map((x) => ({ kind: "Exact · " + x.uses.length + " uses", uses: x.uses })),
        ...rasters.near.map((x) => ({ kind: "Correlation " + x.score.toFixed(4), uses: [x.a, x.b] })),
      ].map(({ kind, uses }, i) => (
        <details className="vx-file" key={i}>
          <summary>
            <span>{kind}</span>
            <b>
              {uses[0][0]} · p. {uses[0][1]} ↔ {uses[1][0]} · p. {uses[1][1]}
            </b>
            <ChevronDown size={16} />
          </summary>
          <div>
            {uses.map(([file, page, n], i) => (
              <a key={i} target="_blank" rel="noreferrer" href={readFile(byFile[file], Number(page))}>
                {file} · p. {page} · image {n} <ArrowUpRight size={14} />
              </a>
            ))}
          </div>
        </details>
      ))}
    </div>
  );
}
export default function VaccineReport({ portable = false }: { portable?: boolean }) {
  const [tab, setTab] = useState<Tab>("evidence"),
    [org, setOrg] = useState<Company | "all">("all"),
    [area, setArea] = useState("all"),
    [state, setState] = useState("all"),
    [q, setQ] = useState(""),
    [id, setId] = useState("pfizer-eu-deaths");
  const focus = useRef<HTMLDivElement>(null),
    detail = useRef<HTMLDivElement>(null),
    deck = useRef<HTMLDivElement>(null);
  const scroll = (el: typeof focus) =>
    requestAnimationFrame(() => el.current?.scrollIntoView({ block: "start" }));
  const show = (val: Tab) => {
    setTab(val);
    setArea("all");
    setState("all");
    setQ("");
    setId("");
    setOrg("all");
    changeAddress("", val);
  };
  function changeAddress(key: string, section: Tab) {
    const u = new URL(location.href);
    u.searchParams.set("view", "vaccines");
    u.searchParams.delete("entry");
    u.searchParams.delete("section");
    if (key) u.searchParams.set("entry", key);
    if (section !== "evidence") u.searchParams.set("section", section);
    if (location.protocol === "file:") {
      u.hash = key || section;
      history.replaceState(null, "", "#" + u.hash.slice(1));
      return;
    }
    history.replaceState(null, "", u.pathname + u.search);
  }
  useEffect(() => {
    const u = new URL(location.href),
      key = u.searchParams.get("entry") || u.hash.slice(1),
      t = u.searchParams.get("section") || u.hash.slice(1);
    if (find(key)) {
      setId(key);
      scroll(detail);
    } else if (Object.hasOwn(tabs, t)) {
      setTab(t as Tab);
      scroll(focus);
    }
  }, []);
  const query = q.trim().toLowerCase();
  const all = findings.filter(
    (f) =>
      (org === "all" || company(f) === org) &&
      (area === "all" || f.area === area) &&
      (!query ||
        [
          f.title,
          f.summary,
          f.evidence,
          f.interpretation,
          f.next,
          sponsors[company(f)],
          f.area,
          ...f.refs.map((r) => r.id + " " + lookup[r.id].title + " " + lookup[r.id].issuer),
        ]
          .join(" ")
          .toLowerCase()
          .includes(query)),
  );
  const list = all.filter((f) => state === "all" || f.state === state);
  const f = list.find((x) => x.id === id) ?? list[0],
    index = list.indexOf(f);
  useEffect(() => {
    const listBox = deck.current;
    const row = listBox?.querySelector<HTMLButtonElement>("[aria-pressed=true]");
    if (!row || !listBox) return;
    const gap = row.getBoundingClientRect().top - listBox.getBoundingClientRect().top;
    if (gap < 0 || gap + row.offsetHeight > listBox.clientHeight) listBox.scrollTop += gap;
  }, [f?.id, tab]);
  function pick(key: string) {
    setId(key);
    changeAddress(key, "evidence");
    if (window.innerWidth <= 820) scroll(detail);
    else if ((focus.current?.getBoundingClientRect().top ?? 0) < -85) scroll(focus);
  }
  function open(key: string) {
    show("evidence");
    setId(key);
    changeAddress(key, "evidence");
    scroll(window.innerWidth <= 820 ? detail : focus);
  }
  function resetKey() {
    setId("");
    changeAddress("", tab);
    deck.current?.scrollTo(0, 0);
  }
  const docs = sources.filter(
    (s) =>
      (org === "all" || s.company === org || s.company === "shared") &&
      (!query ||
        [s.file, s.title, s.issuer, s.date, s.id, s.sha256].join(" ").toLowerCase().includes(query)),
  );
  return (
    <div className="vx">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Trial integrity <span /> Document review · {snapshot}
            </div>
            <h1>COVID-19 vaccine audit</h1>
          </div>
          <div className="vx-actions">
            <button onClick={exportData}>
              <ArrowDownToLine size={16} />
              Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print full report
              </button>
            ) : (
              <a
                className="vx-pdf"
                href="/static/vaccine-audit-2026-12-27.pdf"
                download="Vaccine-audit.pdf"
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        <div className="vx-summary">
          <div>
            <h2>What did the records show?</h2>
            <p>
              We found reporting errors, protocol deviations and claims that went beyond the evidence.
              The records reviewed here do not establish fabrication or deliberate deception. Our
              calculations closely reproduce the three early estimates of efficacy against symptomatic
              COVID-19.
            </p>
            <div className="vx-summary-links">
              <button
                onClick={() => {
                  show("sources");
                  scroll(focus);
                }}
              >
                <BookOpen size={15} />
                {docCount} files · {fmt(pages)} PDF pages
              </button>
              <button
                onClick={() => {
                  show("evidence");
                  setArea("Records");
                  scroll(focus);
                }}
              >
                <FolderLock size={15} />
                Participant data
              </button>
              <button
                onClick={() => {
                  show("methods");
                  scroll(focus);
                }}
              >
                Review limits <ArrowRight size={14} />
              </button>
            </div>
          </div>
          <div className="vx-counts">
            <div>
              <b>{findings.length}</b> review entries
            </div>
            <div className="vx-segments">
              {types.map((s) => (
                <i
                  key={s}
                  data-value={s}
                  style={{ width: (100 * questionCount(s)) / findings.length + "%" }}
                />
              ))}
            </div>
            <div className="vx-countgrid">
              {types.map((s) => (
                <button
                  key={s}
                  onClick={() => {
                    show("evidence");
                    setState(s);
                    scroll(focus);
                  }}
                  data-value={s}
                >
                  <i />
                  {states[s]}
                  <b>{questionCount(s)}</b>
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="vx-stories">
          {keys.map((k) => (
            <button key={k} className="vx-story" onClick={() => open(companies[k][1])}>
              <span>
                {sponsors[k]}
                <small>{companies[k][0]}</small>
              </span>
              <b>
                {companies[k][2]} <ArrowUpRight size={17} />
              </b>
            </button>
          ))}
        </div>
        <div className="vx-focus" ref={focus}>
          <div className="vx-tabs" role="group" aria-label="Report sections">
            {(Object.keys(tabs) as Tab[]).map((t, i) => {
              const Icon = [Layers, Users, Calculator, ScanLine, FileText, Scale][i];
              return (
                <button key={t} aria-pressed={tab === t} onClick={() => show(t)}>
                  <Icon size={16} />
                  {tabs[t]}
                </button>
              );
            })}
          </div>
          {["evidence", "sources", "participants"].includes(tab) && (
            <div className="vx-controls">
              <div className="vx-org">
                {(["all", ...keys] as const).map((s) => (
                  <button
                    key={s}
                    aria-pressed={org === s}
                    onClick={() => {
                      setOrg(s);
                      setArea("all");
                      setState("all");
                      resetKey();
                    }}
                  >
                    {s === "all" ? "All programs" : s === "pfizer" ? "Pfizer" : sponsors[s]}
                  </button>
                ))}
              </div>
              {tab !== "participants" && (
                <label className="vx-search">
                  <Search size={16} />
                  <input
                    aria-label="Search audit"
                    type="search"
                    value={q}
                    placeholder={tab === "sources" ? "File, issuer, trial or hash" : "Search findings…"}
                    onChange={(e) => {
                      setQ(e.target.value);
                      resetKey();
                    }}
                  />
                </label>
              )}
              {tab === "evidence" && (
                <>
                  <select
                    aria-label="Topic"
                    value={area}
                    onChange={(e) => {
                      setArea(e.target.value);
                      setState("all");
                      resetKey();
                    }}
                  >
                    <option value="all">All topics</option>
                    {areas.map((a) => (
                      <option key={a} value={a}>
                        {a === "Records" ? "Participant data" : a}
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Review status"
                    value={state}
                    onChange={(e) => {
                      setState(e.target.value);
                      resetKey();
                    }}
                  >
                    <option value="all">All results</option>
                    {types.map((a) => (
                      <option key={a} value={a}>
                        {states[a]} ({all.filter((f) => f.state === a).length})
                      </option>
                    ))}
                  </select>
                </>
              )}
            </div>
          )}
          {tab === "evidence" ? (
            f ? (
              <div className="vx-board">
                <div className="vx-index">
                  <div className="vx-indexhead">
                    <b>
                      {list.length} {list.length === 1 ? "entry" : "entries"}
                    </b>
                    <button onClick={() => show("evidence")}>Reset filters</button>
                  </div>
                  <div className="vx-scroll" ref={deck}>
                    {list.map((item) => (
                      <button key={item.id} aria-pressed={item === f} onClick={() => pick(item.id)}>
                        <small data-value={item.state}>
                          <i aria-label={states[item.state]} />
                          {sponsors[company(item)]} · {item.area}
                        </small>
                        <b>{item.title}</b>
                        <ChevronRight size={16} />
                      </button>
                    ))}
                  </div>
                </div>
                <div className="vx-detail" ref={detail}>
                  <div className="vx-pager">
                    <button onClick={() => scroll(focus)}>Back to findings</button>
                    <span>
                      {index + 1} / {list.length}
                    </span>
                    <button
                      aria-label="Previous finding"
                      disabled={index === 0}
                      onClick={() => pick(list[index - 1].id)}
                    >
                      <ChevronLeft size={16} />
                    </button>
                    <button
                      aria-label="Next finding"
                      disabled={index === list.length - 1}
                      onClick={() => pick(list[index + 1].id)}
                    >
                      <ChevronRight size={16} />
                    </button>
                  </div>
                  <Entry f={f} />
                </div>
              </div>
            ) : (
              <div className="vx-section">
                <h2>No matching entries</h2>
                <button className="vx-jump" onClick={() => show("evidence")}>
                  Clear all filters <ArrowRight size={16} />
                </button>
              </div>
            )
          ) : tab === "participants" ? (
            <Flow list={docs} />
          ) : tab === "sources" ? (
            <Sources list={docs} />
          ) : tab === "math" ? (
            <MathView list={findings} open={open} />
          ) : tab === "images" ? (
            <Images open={open} />
          ) : (
            <div className="vx-section">
              <Methods />
            </div>
          )}
        </div>
        <div className="vx-bottom">
          <span>
            {fmt(participantRows)} adverse-event rows checked · {fmt(fractions)} fractions screened ·{" "}
            {numberOfImages} image occurrences
          </span>
          <button onClick={() => window.scrollTo(0, 0)}>Back to top ↑</button>
        </div>
      </div>
      <PrintReport />
    </div>
  );
}
