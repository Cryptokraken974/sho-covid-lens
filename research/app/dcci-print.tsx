import followup from "../data/dcci/followup.json";
import type { ReactNode } from "react";
import diagnoses from "../data/dcci/diagnoses.json";
import insured from "../data/dcci/insured.json";
import a from "../data/dcci/analysis.json";
import definition from "../data/dcci/definition.json";
import life from "../data/dcci/reference.json";
import score0 from "../data/dcci/score0.json";
import score1 from "../data/dcci/score1.json";
import score2 from "../data/dcci/score2.json";
import score3 from "../data/dcci/score3.json";
import score4 from "../data/dcci/score4.json";
import score5 from "../data/dcci/score5.json";
type Link = [string, string];
const from = (id: string, label: string): Link => [
  label,
  definition.sources.find((s) => s.id === "def-" + id)!.url,
];
const weekly: Link = ["NZIP · weekly data", a.source.url];
const schema = from("schema", "NZIP · data dictionary");
const method = from("weekly", "ÚZIS · pp. 12–15");
const scores = [score0, score1, score2, score3, score4, score5];
const [scoreNames, ages, sexes, periods, , brands, doses] = a.labels;
const n = (x: number) => x.toLocaleString("en-US");
const f = (x: number | null, digits = 2) => (x == null ? "—" : x.toFixed(digits));
const pct = (x: number) => f(x * 100, 1) + "%";
const pair = (v: number, u: number) => n(v) + " / " + n(u);
type Raw = (number | null)[];
function read(values: Raw) {
  const [v, vTime, u, uTime, R, S, , lost, lostD, crude, ratio, low, high, weight, vRate, uRate] =
    values as number[];
  return {
    v,
    vTime,
    u,
    uTime,
    R,
    S,
    lost,
    lostD,
    crude,
    ratio,
    low,
    high,
    weight,
    vRate,
    uRate,
    deaths: pair(v, u),
    weeks: pair(vTime, uTime),
    interval: f(ratio) + (low == null ? "" : " (" + f(low) + "–" + f(high) + ")"),
  };
}
type Params = {
  age?: number;
  sex?: number;
  period?: number;
  mode?: number;
  brand?: number;
  dose?: number;
};
function row(
  score: number,
  { age = 0, sex = 0, period = 0, mode = 0, brand = 0, dose = 0 }: Params = {},
) {
  const want = [score, age, sex, period, mode, brand, dose];
  const r = scores[score].rows.find((r) => want.every((v, i) => v === r[i]));
  return r ? read(r.slice(7)) : undefined;
}
const estimate = (score: number, params: Params) => f(row(score, params)?.ratio ?? null);
function scenario(name: string, score = "0") {
  const c = a.checks.find((c) => c.name === name && c.score === score)!;
  return { ...read(c.values), n: c.n };
}
const original = a.signals[0];
const primary = read(original.values);
const { bias } = a;

function Table({ heads, rows }: { heads: string[]; rows: ReactNode[][] }) {
  return (
    <table className="fp-table fp-dense">
      <thead>
        <tr>
          {heads.map((h, i) => (
            <th key={i} scope="col">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([head, ...cells], i) => (
          <tr key={i}>
            <th scope="row">{head}</th>
            {cells.map((v, k) => (
              <td key={k}>{v}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
function Page({
  page,
  total = pages,
  section,
  title,
  lead,
  links = [weekly, schema],
  children,
}: {
  page: number;
  total?: number;
  section: string;
  title: string;
  lead: ReactNode;
  links?: Link[];
  children: ReactNode;
}) {
  return (
    <section className="fp-sheet">
      <div className="fp-banner">
        <b>COVID Lens</b>
        <span>DCCI · Ages 87–101</span>
        <strong>{section}</strong>
      </div>
      {page === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{lead}</p>
      {children}
      <div className="fp-foot">
        <div>
          {links.map(([label, url]) => (
            <a key={url} href={url}>
              {label}
            </a>
          ))}
        </div>
        <b>
          {page.toString().padStart(2, "0")} / {total.toString().padStart(2, "0")}
        </b>
      </div>
    </section>
  );
}
function Note({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="fp-note">
      <b>{title}</b>
      <p>{children}</p>
    </div>
  );
}
const pages = 10;
function Forest() {
  const x = (v: number) => 170 + Math.log2(v * 2) * 96;
  return (
    <svg
      viewBox="0 0 664 200"
      className="dc-forest"
      role="img"
      aria-label="All-cause death rate ratios by comorbidity score with 95% confidence intervals"
    >
      <text x="7" y="13" fontWeight="650">
        DCCI
      </text>
      <text x="143" y="13" textAnchor="end" fontWeight="650">
        Records
      </text>
      <text x="657" y="13" textAnchor="end" fontWeight="650">
        Rate ratio (95% CI)
      </text>
      {a.signals.map((q, i) => (
        <rect
          key={i}
          x="0"
          y={22 + i * 29}
          width="664"
          height="28"
          fill={!i ? "#e1f3ef" : i % 2 ? "#f6f9f9" : "#fff"}
        />
      ))}
      {[0.5, 1, 2, 4].map((t) => (
        <g key={t}>
          <line
            x1={x(t)}
            x2={x(t)}
            y1="21"
            y2="196"
            stroke={t === 1 ? "#406963" : "#dce7e4"}
            strokeDasharray={t === 1 ? "4 3" : undefined}
          />
          <text x={x(t)} y="13" textAnchor="middle">
            {t}
          </text>
        </g>
      ))}
      {a.signals.map((q, i) => {
        const r = read(q.values);
        const ink = i === 0 ? "#00695c" : "#47676b";
        return (
          <g key={i} transform={"translate(0 " + (36 + i * 29) + ")"}>
            <text x="7" y="4" fontWeight="650">
              {q.score}
            </text>
            <text x="143" y="4" textAnchor="end">
              {n(q.n)}
            </text>
            <line x1={x(r.low)} x2={x(r.high)} y1="0" y2="0" stroke={ink} strokeWidth="2" />
            <circle cx={x(r.ratio)} cy="0" r="5" fill={ink} stroke="white" />
            <text x="657" y="4" textAnchor="end" fontWeight={i === 0 ? 680 : 490}>
              {r.interval}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
function Summary() {
  return (
    <Page
      page={1}
      section="Czechia · 28 Dec 2026"
      title="What does a zero score mean?"
      lead="The matched death rate was higher during vaccinated weeks at score zero and lower at every positive score. The weekly records cannot tell us how often zero means an incomplete medical history."
    >
      <p>
        We compared all-cause mortality in Czech first-infection records at ages 87–101 in 2021. All
        passed two checks. A test type was recorded and no death field placed death before entry. The
        first Pfizer, Moderna or AstraZeneca injection week starts vaccinated time.
      </p>
      <p>
        The Deyo–Charlson comorbidity index (DCCI) assigns points for selected conditions in public
        insurance claims. A zero can reflect no qualifying diagnosis, limited medical contact or
        incomplete linkage. This extract has no flag that separates those possibilities.
      </p>
      <h3>Vaccinated versus still unvaccinated · 2021–23</h3>
      <Forest />
      <p className="fp-small">
        Dots compare rates within calendar week, sex, five-year birth band and 13-week block of first
        positivity. Lines show approximate 95% confidence intervals. The dashed line marks equal rates on
        a logarithmic scale. A ratio above one means higher observed mortality in vaccinated time.
      </p>
      <Note title="Why the 1.93 estimate deserves scrutiny">
        At score zero, we counted{" "}
        <strong>
          {primary.v} deaths in {n(primary.vTime)} vaccinated weeks
        </strong>{" "}
        and{" "}
        <strong>
          {primary.u} in {n(primary.uTime)} still-unvaccinated weeks
        </strong>{" "}
        with shared follow-up. Both rates fell below national expectations, especially the unvaccinated
        rate. Missing deaths or differences in actual health could distort the comparison.
      </Note>
      <p>
        Zero scores also occur in insured people with confirmed registry linkage. Among publicly insured
        people aged 90+ in 2023, 14.66% scored zero. The weekly COVID file cannot identify which of its
        zero scores have that same backing.
      </p>
      <h3>How large would the distortion have to be?</h3>
      <p>
        If vaccinated deaths were complete and person-time correct, missing {pct(bias.missingThreshold)}{" "}
        of true unvaccinated deaths uniformly across matched groups would bring the ratio to one. The
        available record check finds a smaller gap in a different sample. It cannot measure all missing
        deaths.
      </p>
      <p>
        The subgroup emerged during an exploratory review. These data cannot establish whether
        vaccination caused or prevented deaths. Pages 2–5 examine who was compared. Pages 6–10 test
        possible explanations.
      </p>
    </Page>
  );
}
function Definitions() {
  return (
    <Page
      page={2}
      section="Eligibility"
      title="A claims score has limits"
      lead="The Deyo–Charlson comorbidity index (DCCI) counts points for selected diagnoses in public insurance claims. A computed zero can coexist with serious conditions outside that list."
      links={[
        method,
        schema,
        from("claims", "NRHZS · claims"),
        from("isin", "ISIN · p. 4"),
        from("annual", "NZIP · annual series"),
      ]}
    >
      <h3>What the Czech methods specify</h3>
      <p>
        Field 53 assigns the score at positivity using five years of claims. A prior heart attack
        contributes one point and kidney disease two. The highest published category includes every score
        of five or more. In the 2023 example, diagnoses from 2019 through 2023 can count. The exact
        cutoff within the year is unknown.
      </p>
      <p>
        To reduce the chance of using diagnoses after vaccination, follow-up starts at the later of four
        weeks after first positivity or the first Monday of the calendar year following the test’s ISO
        year. Records must reach entry with no prior dose or earlier all-cause death week.
      </p>
      <p className="fp-small">
        Count each observed week through the all-cause death week or 31 December 2023, whichever comes
        first. Unvaccinated time ends before the first injection week. Known sex and a first positive
        week are required.
      </p>
      <h3>Reconstruct eligibility by score</h3>
      <Table
        heads={["DCCI", "Initial", "Conflict", "No test type", "Both flags", "Eligible", "Vaccinated¹"]}
        rows={a.signals.map((q) => [
          q.score,
          n(q.initial),
          n(q.conflict),
          n(q.unknown),
          n(q.both),
          n(q.n),
          n(q.vaccinated),
        ])}
      />
      <p className="fp-small">
        A conflict means the surveillance death week precedes entry. Subtract both flagged columns and
        add back their intersection. At zero, {n(original.initial)} − {original.conflict} −{" "}
        {original.unknown} + {original.both} = {n(original.n)}. ¹ Recipients of a study product during
        observation. Other people can still contribute unvaccinated time.
      </p>
      <h3>What those checks change at score zero</h3>
      <Table
        heads={["Entry rule", "Records", "Deaths V / U", "Weeks V / U", "RR (95% CI)"]}
        rows={["LPZ alone", "No pre-entry death conflict", "Both checks"].map((id, i) => {
          const q = scenario(id);
          return [
            ["All-cause field only", "Exclude conflicts", "Also require test type"][i],
            n(q.n),
            q.deaths,
            q.weeks,
            q.interval,
          ];
        })}
      />
      <p className="fp-small">
        V = vaccinated. U = still unvaccinated. Weeks are person-weeks with a comparator. Requiring a
        known test type is a sensitivity restriction. Missing type alone does not invalidate a positive
        record.
      </p>
      <Note title="Insurance coverage remains unknown">
        Vaccination records can include self-paying or commercially insured recipients. The weekly file
        lacks residence, insurance continuity and a successful claims match indicator. A separate annual
        NZIP series explicitly checks coverage. We cannot assume the same checks here.
      </Note>
    </Page>
  );
}
type Spec = [string, Params];
function ScoreMatrix({ label, items }: { label: string; items: Spec[] }) {
  return (
    <Table
      heads={[
        label,
        "DCCI 0 · deaths V / U",
        "DCCI 0 · RR (95% CI)",
        ...scoreNames.slice(1).map((s) => "RR · " + s),
      ]}
      rows={items.map(([name, params]) => {
        const r = row(0, params);
        return [
          name,
          r?.deaths ?? "—",
          r?.interval ?? "—",
          ...scoreNames.slice(1).map((_, i) => estimate(i + 1, params)),
        ];
      })}
    />
  );
}
function Groups() {
  return (
    <Page
      page={3}
      section="Age, sex & time"
      title="Where the pattern changes"
      lead="At score zero, the estimated ratio exceeds one in every age band and for both sexes. It varies sharply over calendar time. Few deaths contribute to some of these comparisons."
    >
      <h3>Age reached in 2021 and recorded sex</h3>
      <ScoreMatrix
        label="Group"
        items={[
          ...ages.slice(1).map((label, i): Spec => [label, { age: i + 1 }]),
          ...sexes.slice(1).map((label, i): Spec => [label, { sex: i + 1 }]),
        ]}
      />
      <p className="fp-small">
        The first two numeric columns give score-zero deaths and the rate ratio with a 95% confidence
        interval. The remaining columns give the ratio at each positive DCCI score. Age bands remain
        fixed. The sex rows pool all ages and overlap the age rows.
      </p>
      <h3>Half-year of observation · ages 87–101</h3>
      <ScoreMatrix label="Period" items={periods.slice(1).map((t, i) => [t, { period: i + 1 }])} />
      <p className="fp-small">
        Assign each week by its Monday. The interval is omitted below ten deaths in either arm. A dash
        means no estimate. Groups with fewer than 100 vaccinated person-weeks before matching are omitted
        from the source grid.
      </p>
      <h3>Read the absolute rates beside the ratios</h3>
      <Table
        heads={["DCCI", "V deaths", "V weeks", "U deaths", "U weeks", "V rate", "U rate", "Crude RR"]}
        rows={a.signals.map((q) => {
          const r = read(q.values);
          return [
            q.score,
            n(r.v),
            n(r.vTime),
            n(r.u),
            n(r.uTime),
            f(r.vRate, 1),
            f(r.uRate, 1),
            f(r.crude),
          ];
        })}
      />
      <p className="fp-small">
        Rates are weighted deaths per 1,000 person-years on the same distribution of matched groups
        within each score. Dividing the two rates reproduces the page 1 ratio before rounding. The crude
        ratio pools deaths and weeks directly.
      </p>
      <Note title="Score zero stands out on both sides">
        Weighted mortality rises from {f(primary.vRate, 1)} at zero to{" "}
        {f(read(a.signals[1].values).vRate, 1)} at one among vaccinated weeks, and from{" "}
        {f(primary.uRate, 1)} to {f(read(a.signals[1].values).uRate, 1)} among unvaccinated weeks.
        Different mixtures of patients could contribute to this larger second change.
      </Note>
    </Page>
  );
}
function Exposure() {
  const products = brands.slice(1);
  return (
    <Page
      page={4}
      section="Dose & manufacturer"
      title="From the vaccination week onward"
      lead="We count the whole injection week as exposed. It may include pre-injection days. The file cannot order a dose and death recorded in the same week."
    >
      <h3>First product · keep the initial brand through subsequent doses</h3>
      <ScoreMatrix label="First brand" items={products.map((label, i) => [label, { brand: i + 1 }])} />
      <h3>Current product · change manufacturer when the record changes</h3>
      <ScoreMatrix
        label="Current brand"
        items={products.map((label, i) => [label, { mode: 1, brand: i + 1 }])}
      />
      <p className="fp-small">
        After switching from AstraZeneca to Pfizer, later weeks remain under AstraZeneca in the first
        table and move to Pfizer in the second. The comparisons overlap.
      </p>
      <h3>Current dose number · pool the three initial products</h3>
      <ScoreMatrix label="Dose" items={doses.slice(1).map((label, i) => [label, { dose: i + 1 }])} />
      <p>
        Each dose ends before the next injection week. For doses in the same week, use the higher number.
        Dose five and later are pooled. Few weeks contribute after dose five at score zero.
      </p>
      <h3>How much time contributes at score zero?</h3>
      <Table
        heads={["Dose", "V weeks", "U weeks", "V rate", "U rate", "Crude RR", "Matched RR"]}
        rows={doses.slice(1).map((d, i) => {
          const r = row(0, { dose: i + 1 })!;
          return [d, n(r.vTime), n(r.uTime), f(r.vRate, 1), f(r.uRate, 1), f(r.crude), f(r.ratio)];
        })}
      />
      <p className="fp-small">
        Weighted rates per 1,000 person-years. The same unvaccinated time can recur across rows.
      </p>
      <Note title="Why the rows differ">
        Recipients must survive to later doses. Eligibility and product availability vary. Comparison
        with still-unvaccinated people cannot isolate one more dose or rank manufacturers.
      </Note>
    </Page>
  );
}
function Comparison() {
  return (
    <Page
      page={5}
      section="Common follow-up"
      title="Does the result depend on who overlaps?"
      lead="The original analysis uses different matching groups for each score. Requiring vaccinated and unvaccinated time at every score in the same weeks leaves the score-zero ratio above one."
    >
      <h3>Use the same population weights across all scores</h3>
      <Table
        heads={["DCCI", "Deaths V / U", "V rate", "U rate", "Common RR", "Original RR"]}
        rows={a.comparison.map((q, i) => [
          q.score,
          pair(q.vDeaths, q.uDeaths),
          f(q.vRate, 1),
          f(q.uRate, 1),
          f(q.ratio),
          f(read(a.signals[i].values).ratio),
        ])}
      />
      <p className="fp-small">
        All six scores have both groups in {n(a.shared)} strata, covering {pct(a.coverage)} of the
        original score-zero weight. Apply that score’s weights within these strata to each score. Rates
        are deaths per 1,000 person-years.
      </p>
      <h3>Require a larger group on each side · score zero</h3>
      <Table
        heads={["Minimum per arm", "Strata", "Deaths V / U", "Weeks V / U", "RR (95% CI)"]}
        rows={a.support[0].map((q) => {
          const r = read(q.values);
          return [q.min, n(q.strata), r.deaths, r.weeks, r.interval];
        })}
      />
      <p>
        At the minimum of one, {n(original.unopposedUt)} of {n(original.allUt)} unvaccinated weeks have
        no vaccinated peer, removing {original.unopposedU} of {original.allU} deaths. On the other side{" "}
        {primary.lost} vaccinated weeks and {primary.lostD} deaths lack a peer. A higher minimum changes
        who is compared.
      </p>
      <h3>Change the matching variables · score zero</h3>
      <Table
        heads={["Rule", "Deaths V / U", "Weeks V / U", "RR (95% CI)"]}
        rows={[
          "Calendar week alone",
          "Both checks",
          "Match exact infection week",
          "Match test and hospital flag",
        ].map((id, i) => {
          const r = scenario(id);
          return [i === 1 ? "Main matching rule" : id, r.deaths, r.weeks, r.interval];
        })}
      />
      <Note title="How to reproduce the weighted rates">
        In each matched group let V and U denote exposed and unvaccinated person-weeks. Multiply each
        group’s death rate by V × U / (V + U). Sum separately, divide both sums by total weight, then
        multiply by 365.25 / 7 × 1,000. The ratio of these rates is the Mantel–Haenszel rate ratio.
      </Note>
    </Page>
  );
}
function Capture() {
  const capture = a.capture.filter((c) => c.period === "2020–23" && ["0", "1+"].includes(c.score));
  return (
    <Page
      page={6}
      section="Death records"
      links={[weekly, schema, ["KCOR · compressed copy", a.source.download]]}
      title="How often is the death week missing?"
      lead="Two fields let us check whether a death recorded in surveillance also has a date in the all-cause file. The surveillance field cannot determine the underlying cause of death."
    >
      <h3>Before selecting survivors · surveillance reports through 2023</h3>
      <Table
        heads={["DCCI", "First infections", "Surveillance deaths", "No LPZ week", "Missing share"]}
        rows={a.markers.map(([i, total, missing, reported]) => [
          scoreNames[i],
          n(total),
          n(reported),
          n(missing),
          pct(missing / reported),
        ])}
      />
      <p className="fp-small">
        Among first positives with known sex, compare Umrti (surveillance) to DatumUmrtiLPZ (all-cause).
        Divide missing LPZ counts by surveillance reports.
      </p>
      <h3>Does test documentation change the picture?</h3>
      <Table
        heads={[
          "DCCI",
          "Test type",
          "Dosed¹",
          "Reported",
          "Same week",
          "Within 2 weeks",
          "No LPZ",
          "Missing share",
        ]}
        rows={capture.map((c) => [
          c.score,
          c.known ? "Known" : "Missing",
          c.dosed ? "Yes" : "No",
          n(c.n),
          n(c.same),
          n(c.withinTwo),
          n(c.missing),
          pct(c.missing / c.n),
        ])}
      />
      <p className="fp-small">
        ¹ Any first injection by the surveillance week, including a dose recorded that week. Within two
        weeks includes exact matches. Scores 1+ pool every positive score. The diagnostic sample includes
        deaths before entry, unlike the survival analysis.
      </p>
      <p>
        Among undosed records at score zero, the missing share falls from 77 of 131 with test type absent
        to 19 of 324 with test type recorded. In the latter group, limiting surveillance weeks to 2021–23
        leaves 7 of 232 missing. None of the 71 dosed records with known type lack an LPZ week.
      </p>
      <Note title="Why this cannot correct the mortality estimate">
        All 19 reports predate entry. We already excluded them. None of the 1,387 eligible score-zero
        records have a surveillance death week. Assuming 19/324 of true unvaccinated deaths were missing
        would move 1.93 to {f(bias.transported)}, but we cannot verify that assumption or count deaths
        missing from both systems.
      </Note>
      <p className="fp-small">
        Records without a positive test are excluded throughout. The weekly file has 7,800,263 such rows,
        all with DCCI zero, and provides no scoring date for them. The file also lacks a stable key
        connecting infection episodes. The working copy has 16,726 more rows than documented. We verified
        35.7% of the bytes against the Ministry copy.
      </p>
    </Page>
  );
}
function Bias() {
  return (
    <Page
      page={7}
      section="Sensitivity analysis"
      title="What would bring the ratio to one?"
      lead="These calculations vary one assumption at a time. Each gives the size of a hypothetical distortion that could explain the observed gap. None estimates its actual prevalence."
    >
      <h3>1 · Missing deaths in unvaccinated time</h3>
      <p>
        Assume vaccinated deaths are complete, all follow-up time is correct and a constant fraction of
        true unvaccinated deaths is missing in every stratum. Multiply the observed ratio by one minus
        that fraction.
      </p>
      <Table
        heads={["Missing share", ...bias.missing.map((q) => pct(q.uMissing))]}
        rows={[["Resulting RR", ...bias.missing.map((q) => f(q.rr))]]}
      />
      <p>
        The threshold is {pct(bias.missingThreshold)}. This means almost half of true unvaccinated
        deaths, as distinct from adding that percentage to the observed count. Equal proportional losses
        on both sides cancel in this model.
      </p>
      <h3>2 · Extra time counted as alive</h3>
      <p>
        If a death or departure goes unrecorded, a person may continue to supply follow-up. Reduce U time
        in each shared group by a common percentage while retaining at least one week per recorded death.
        Keep deaths fixed and recompute the weights after each reduction.
      </p>
      <p>
        A reduction of {pct(bias.timeThreshold)} removes about{" "}
        <strong>
          {n(Math.round(bias.timeRemoved))} of {n(primary.uTime)} U weeks
        </strong>{" "}
        and returns a ratio of {f(bias.timeRatio)}. This is a separate calculation. A missing death could
        affect both the event count and subsequent follow-up.
      </p>
      <h3>3 · A high-risk condition hidden within score zero</h3>
      <p>
        Assume no vaccination effect and equal baseline rates apart from one hidden condition. For each
        risk multiplier, the cells give the required prevalence during vaccinated time for different
        assumed prevalences in unvaccinated time.
      </p>
      <Table
        heads={["Risk multiplier", "U prevalence 0%", "U prevalence 10%", "U prevalence 25%"]}
        rows={[1.5, 2, 3, 4, 5, 8].map((k) => [
          k + "×",
          ...bias.hidden.filter((q) => q.risk === k).map((q) => (q.v == null ? "Impossible" : pct(q.v))),
        ])}
      />
      <p className="fp-small">
        With multiplier k and prevalence p, the average rate multiplier is 1 + (k − 1) × p. Divide the
        vaccinated multiplier by the unvaccinated multiplier and solve for 1.93. Impossible means the
        required prevalence exceeds 100%.
      </p>
      <Note title="The direction of missing information matters">
        If the hidden condition triples mortality and affects 10% of unvaccinated time, it would need to
        affect about 66% of vaccinated time. Missing diagnoses alone explain the ratio only if they
        conceal enough difference in underlying risk. Several smaller biases could act together.
      </Note>
    </Page>
  );
}
function National() {
  const annual = life.rows.filter((r) => r.score === "0" && r.age === ages[0] && r.sex === "Both");
  const overall = annual.find((r) => r.period === "All")!;
  const [archive, definitions, model] = life.sources;
  return (
    <Page
      page={8}
      section="National comparison"
      title="Both groups fall below national rates"
      lead="The Czech life tables provide a benchmark across all health profiles. At score zero, the shortfall is larger during unvaccinated time. The expected counts cannot tell us how many deaths went unrecorded."
      links={[
        weekly,
        ["ČSÚ · life tables", archive.url],
        ["ČSÚ · indicators", definitions.url],
        ["ČSÚ · modelling", model.url],
      ]}
    >
      <h3>Score zero · recorded deaths against national expectations</h3>
      <Table
        heads={["Year", "V deaths", "V expected", "V SMR", "U deaths", "U expected", "U SMR"]}
        rows={annual.map((r) => [
          r.period,
          r.vDeaths,
          f(r.vExpected, 1),
          f(r.vSMR),
          r.uDeaths,
          f(r.uExpected, 1),
          f(r.uSMR),
        ])}
      />
      <p>
        Each standardized mortality ratio (SMR) divides recorded deaths by expected deaths. For each
        group, multiply its weeks by 7/365.25 and the national death rate for that age, sex and calendar
        year, then sum across shared strata. A value of one matches the national rate.
      </p>
      <p className="fp-small">
        ČSÚ indicator 8817 models rates at advanced ages. Using recorded national deaths divided by
        midyear population instead gives {f(overall.vRawSMR)} for V and {f(overall.uRawSMR)} for U. Exact
        birthdays are unknown. We approximate the age mix using national population weights and time
        through the year.
      </p>
      <h3>Apply the same weights to both groups</h3>
      <Table
        heads={["DCCI", "V SMR", "U SMR", "Weighted V", "Weighted U", "Matched RR"]}
        rows={[...scoreNames, "1+"].map((score) => {
          const r = life.scoreRows.find((r) => r.score === score)!;
          return [score, f(r.vSMR), f(r.uSMR), f(r.weightedVSMR, 3), f(r.weightedUSMR, 3), f(r.ratio)];
        })}
      />
      <p className="fp-small">
        For weighted columns, apply the page 5 weights to observed and national rates. Dividing each side
        by the same national rate preserves the matched ratio. The 1+ row pools all positive scores after
        matching each score separately.
      </p>
      <h3>When did the gap open at score zero?</h3>
      <Table
        heads={["Year", "Weighted V", "Weighted U", "Matched RR"]}
        rows={annual
          .filter((q) => q.period !== "All")
          .map((r) => [r.period, f(r.weightedVSMR, 3), f(r.weightedUSMR, 3), f(r.ratio)])}
      />
      <Note title="Selection matters">
        These records require survival after a documented infection, no dose before entry and a zero
        score. The national population combines health histories and vaccination states. Annual rates
        also smooth seasonal changes. Differences in residence, frailty or vital-status linkage could
        affect either comparison.
      </Note>
    </Page>
  );
}
function Clinical() {
  const scenarios = [
    "Both checks",
    "Recovered before entry",
    "Prior hospital admission",
    "No admission flag",
    "Symptoms recorded as present",
    "Symptoms recorded as absent",
    "Symptoms or admission",
    "Neither symptom nor admission",
    "First positive in 2020",
    "PCR only",
  ];
  return (
    <Page
      page={9}
      section="Insurance & clinical evidence"
      title="Zero scores in an insured population"
      lead="A score of zero also occurs when insurance and registry matching are required. The Czech annual series lets us count these cases, although it cannot identify them in the weekly COVID file."
      links={[
        weekly,
        method,
        ["NR-04-76 · data", insured.sources[0].url],
        ["NR-04-76 · methods", insured.sources[3].url],
        ["Age codes", insured.sources[2].url],
      ]}
    >
      <h3>Publicly insured people aged 90+ · annual counts</h3>
      <Table
        heads={[
          "Year",
          "Insured",
          "Score 0",
          "Share at 0",
          "Deaths at 0",
          "Death % at 0",
          "Death % at 1+",
        ]}
        rows={insured.rows
          .filter((r) => Number(r[0]) >= 2020 && r[1] === "90+" && r[2] === "Both")
          .map(([year, , , total, , zero, died, share, p0, p1]) => [
            year,
            n(Number(total)),
            n(Number(zero)),
            f(Number(share)) + "%",
            n(Number(died)),
            f(Number(p0)) + "%",
            f(Number(p1)) + "%",
          ])}
      />
      <p className="fp-small">
        Each person counts once annually. New diagnoses during the year of death can move ill people out
        of score zero. The 5–7% annual death fraction at zero mixes vaccination histories. It cannot be
        compared directly with 70 U and 136 V deaths per 1,000 person-years in the weekly study. Ages,
        timing and denominators differ.
      </p>
      <h3>How common is score zero in the weekly file?</h3>
      <Table
        heads={["First positive", "Eligible¹", "Score 0", "Weekly share at 0", "Insured share at 0"]}
        rows={insured.comparison.map(([year, total, z]) => [
          year,
          n(total),
          n(z),
          pct(z / total),
          f(
            Number(insured.rows.find((r) => r[0] === year && r[1] === "90+" && r[2] === "Both")![7]),
            1,
          ) + "%",
        ])}
      />
      <p className="fp-small">
        ¹ Born in 1920–29 and passing both checks. These birth cohorts differ from the open-ended 90+
        group. Later infection cohorts select a smaller set still alive and unvaccinated at entry.
        Neither series validates the other.
      </p>
      <h3>Weekly records · compare selected groups at ages 87–101</h3>
      <Table
        heads={[
          "Restriction",
          "DCCI 0 N",
          "DCCI 0 · deaths V / U",
          "DCCI 0 · RR (95% CI)",
          "1+ RR (95% CI)",
        ]}
        rows={scenarios.map((id) => {
          const r = scenario(id);
          return [id, n(r.n), r.deaths, r.interval, scenario(id, "1+").interval];
        })}
      />
      <p>
        Across ages 87–101, {n(original.recoveredBefore)} of {n(original.n)} score-zero records have a
        recovery date before entry and {n(original.admittedBefore)} show a prior admission. These are
        signs of contact with the reporting system. They do not establish complete claims coverage.
      </p>
      <Note title="What would resolve the ambiguity?">
        Verify claims coverage, residence, departures and deaths through 2023. Compare people with
        similar prior care use and frailty under a predeclared age split. A zero score alone establishes
        neither good health nor missing claims.
      </Note>
    </Page>
  );
}
export default function DcciPrint() {
  return (
    <div className="vx-print ft-print dz-print dc-print">
      <Summary />
      <Definitions />
      <Groups />
      <Exposure />
      <Comparison />
      <Capture />
      <Bias />
      <National />
      <Clinical />
      <Causes />
    </div>
  );
}

function Causes() {
  return (
    <Page
      page={10}
      section="Cause of death"
      title="What can a blank field tell us?"
      lead="In the annual insured register, a blank condition field is consistent with the way a score of zero is recorded. We also checked what the death records said for the same annual entries."
      links={[
        ["NR-04-76 · data", insured.sources[0].url],
        ["Field definitions", insured.sources[1].url],
        ["Death coding", diagnoses.url],
        method,
      ]}
    >
      <h3>Insured ages 90+ · both sexes · 2020–23</h3>
      <Table
        heads={["DCCI", "Annual records", "All 16 fields blank", "Any positive field"]}
        rows={diagnoses.control.map(([zero, ...vs]) => [
          zero ? "0" : "1+",
          ...vs.map((v) => n(Number(v))),
        ])}
      />
      <p>
        Every score-zero record had blanks in all 16 component fields. Every positive score had at least
        one positive component. These fields help explain the recorded score, but they use the same
        claims. They cannot independently verify whether five years of care were observed.
      </p>
      <h3>Selected recorded causes among deaths at score zero</h3>
      <Table
        heads={[
          "Year",
          "Deaths",
          "Dementia¹",
          "Diabetes",
          "Chronic kidney disease",
          "Heart failure",
          "Cancer",
        ]}
        rows={[
          ...diagnoses.rows.map(([y, , , d, , ...causes]) => [y, n(d), ...causes.map((v) => n(v))]),
          [
            "Total",
            ...[3, 5, 6, 7, 8, 9].map((i) => n(diagnoses.rows.reduce((sum, r) => sum + r[i], 0))),
          ],
        ]}
      />
      <p className="fp-small">
        ¹ Selected dementia and Alzheimer’s diagnoses. We grouped the single cause-of-death field (DGP)
        by ICD-10 code. The five non-overlapping groups, in order, are {diagnoses.codes.join(", ")}. All
        2,821 deaths had a recorded code. We did not attempt to rebuild the Charlson score from death
        certificates.
      </p>
      <Note title="323 of 2,821 deaths (11.4%)">
        Each of these deaths had a recorded cause in one of the five selected groups despite a zero
        score. A disease could have emerged recently, first been recognized at death or fallen outside
        the claims used for scoring. This percentage cannot tell us how many people had an unrecorded
        diagnosis before vaccination.
      </Note>
      <h3>Can that explain the weekly result?</h3>
      <p>
        The annual figures establish that a zero can coexist with serious disease at death. They contain
        no vaccination history and cannot be linked to the weekly COVID records. They give no estimate of
        whether undetected illness was more common among vaccinated people.
      </p>
      <p>
        To explain the higher rate through hidden illness alone, that illness would have to be more
        common or more severe in vaccinated time. If the unvaccinated group instead contained more very
        ill people, its true death rate would tend to rise. Missed deaths in that group could lower its
        recorded rate. Those are different mechanisms.
      </p>
    </Page>
  );
}

export function FollowUpPrint() {
  const { opening: o, closing, weeks, links, allU, allV } = followup;
  const paths = [
    ["Stayed unvaccinated", o.stayedU],
    ["Started vaccination", o.switch],
    ["Vaccinated at opening", o.vaccinated],
  ] as const;
  return (
    <div className="vx-print ft-print dz-print dc-print fu-print">
      <Page
        page={1}
        total={2}
        section="Czechia · 28 Dec 2026"
        title="Who could we follow through 2023?"
        lead="The Czech file records individual events. It cannot verify continuous residence, medical observation and vital status in either group. The mortality ratio restricted to confirmed follow-up is unavailable."
        links={[weekly, method, schema, ["NZIP · aggregate requests", links.request]]}
      >
        <h3>The 566 unvaccinated records at the start of 2022</h3>
        <p>
          We traced the original first-infection records with DCCI zero, ages 87–101 in 2021. Of{" "}
          {o.startU} classified as unvaccinated in the week of 3 January 2022, {o.switch.records} started
          vaccination during follow-up and {o.stayedU.deaths} died while still unvaccinated. The
          remaining {o.fixedBothYears} had neither a recorded death nor a dose through 31 December 2023.
        </p>
        <Note title="19 later death records support survival past year-end">
          Among those {o.fixedBothYears} apparent survivors, {o.stayedU.laterDeath} have a 2024 death
          week and {o.stayedU.noLaterDeathOrDose} have no later event in the release. None has a
          subsequent dose, hospital field or Long COVID claim. A silent record cannot distinguish
          continued survival from departure, a missed death or loss of linkage.
        </Note>
        <h3>Opening cohort · both vaccination groups before matching</h3>
        <Table
          heads={[
            "Path",
            "Records",
            "Died by end 2023",
            "Later death",
            "Later dose only",
            "No later event",
          ]}
          rows={paths.map(([name, r]) => [
            name,
            r.records,
            r.deaths,
            r.laterDeath,
            r.laterDoseOnly,
            r.noLaterDeathOrDose,
          ])}
        />
        <p className="fp-small">
          The first two rows make up the initial unvaccinated group. The {o.switch.deaths} deaths after
          vaccination occurred in or after the injection week. Each row partitions the opening records
          into four mutually exclusive outcomes. Selecting these paths in retrospect cannot estimate a
          vaccine effect.
        </p>
        <h3>How sensitive is the count to the release dates?</h3>
        <p>
          The catalogue lists coverage through 31 August 2024, but the file includes later dates. One of
          the 19 death weeks is beyond August. Counting only full weeks through 25 August leaves{" "}
          {o.stayedU.dateLimitedDeath} later deaths. Among those vaccinated at opening the same date
          limit leaves {o.vaccinated.dateLimitedDeath} later deaths and{" "}
          {o.vaccinated.dateLimitedDoseOnly} others with a later dose.
        </p>
        <p className="fp-small">
          The working copy has 16,726 more rows than the methods document. Size, schema and the sampled
          35.7% of official CSV bytes agreed. We could not verify the entire file. We used the first
          infection row only, without attempting to identify people across records.
        </p>
        <h3>Why there is no restricted rate</h3>
        <p>
          The 53 fields contain no person-level residence history, insurance spells or confirmation of
          continuous claims and death registration. Counting only records with a death would select
          deaths. Requiring a future vaccination would select survivors. Neither approach gives the
          requested denominator.
        </p>
        <p>
          To calculate the rate, verify both groups through each week, count deaths while observable and
          stop follow-up at the first loss of coverage, migration or the study end. Do not require anyone
          to survive the full period to enter the study.
        </p>
      </Page>
      <Page
        page={2}
        total={2}
        section="Evidence audit"
        title="What supports each year-end count?"
        lead="The original comparison admitted more people during 2022 and 2023. It therefore includes a larger group than the 566 initially unvaccinated records on page one."
        links={[
          weekly,
          ["Weekly fields", links.methods],
          ["Insurance records", links.insurance],
          ["Working copy", a.source.download],
        ]}
      >
        <h3>Events recorded after the final week of each year</h3>
        <Table
          heads={[
            "Year",
            "Group",
            "Apparent survivors",
            "Later death",
            "Dose only¹",
            "Clinical only¹",
            "No later event",
          ]}
          rows={closing
            .filter((r) => !r.matched)
            .map((r) => [
              r.year,
              r.arm,
              r.atYearEnd,
              r.laterDeath,
              r.laterDoseOnly,
              r.onlyClinicalField,
              r.noLaterEvent,
            ])}
        />
        <p className="fp-small">
          ¹ Count a later LPZ all-cause death first, then a later dose without a death, then a hospital
          date or Long COVID field alone. Clinical fields do not certify survival. A recovery week
          followed death in one record. We excluded administrative recovery and result dates. There is
          more time to observe events after 2022 than after 2023.
        </p>
        <p>
          Before matching, {allU.contributed} records supplied unvaccinated time, including{" "}
          {allU.entryAfterStart} later entrants. There were {allU.deaths} deaths during that time and 17
          first doses. Of {allV.contributed} records supplying vaccinated time, {allV.deaths} died by
          year-end 2023. Fifteen contributed to both groups. Two started another product and left the
          comparison.
        </p>
        <h3>Original matched person-weeks · source of the denominator</h3>
        <Table
          heads={[
            "Period",
            "Group",
            "Weeks",
            "Death that week",
            "Later death",
            "Later dose only",
            "Neither later event",
          ]}
          rows={weeks
            .filter((w) => w.matched)
            .map((w) => [
              w.period,
              w.arm,
              n(w.weeks),
              n(w.deathWeek),
              n(w.laterLPZ),
              n(w.laterDoseOnly),
              n(w.noLaterDeathOrDose),
            ])}
        />
        <p className="fp-small">
          Read each row as a partition of the weeks counted in the original analysis. People can
          contribute many weeks. Match by calendar week, sex, five-year birth band and 13-week
          first-positive block. Keep the entire first injection week for Pfizer, Moderna and AstraZeneca.
          Weeks follow their Mondays.
        </p>
        <p>
          Of the {o.fixedBothYears} apparent unvaccinated survivors from page one, {o.fixedAnyMatched}{" "}
          had a vaccinated comparator at least once and {o.fixedAllMatched} in all 104 weeks. A
          comparator tells us nothing about whether a particular person remained observable.
        </p>
        <Note title="A later event is more likely to appear for some groups">
          The vaccination fields capture later doses, giving recipients an additional way to appear
          again. Older people with higher mortality can also have more later death records. The absence
          of these two events cannot measure the fraction of time lost to follow-up.
        </Note>
        <p>
          Two independent calculations agreed on counts and weeks. The requested mortality rates remain
          undefined for both groups. No proxy for continuous follow-up was used.
        </p>
      </Page>
    </div>
  );
}
