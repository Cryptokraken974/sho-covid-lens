import { ArrowRight, BookOpen, ChevronRight, CircleAlert } from "lucide-react";
import type { Study, Evidence, Options } from "./synthesis";
import { Forest, valueLabel } from "./forest";
import { displayDate, External, human, num, percentage, version } from "./common";
import { labels } from "./source-ui";

type SelectStudy = (id: string) => void;
type Run = (settings: Options) => void;
export function finding(row: Study) {
  return row.case.results.find((r) => r.id === row.result_id);
}
function population(row: Study) {
  const r = finding(row)!;
  return num(r.treatment_n + r.control_n);
}
export function Plots({
  report,
  selected,
  onSelect,
}: {
  report: Evidence;
  selected: string;
  onSelect: SelectStudy;
}) {
  const { metric, model } = report.settings;
  const shared = { model, selected, onSelect, direction: report.direction };
  const selectedRows = report.studies.filter((s) => report.included.includes(s.case.id));
  function label(row: Study) {
    return {
      id: row.case.id,
      name: row.case.study.name,
      label: human(row.case.comparison.endpoint_role) + " · " + population(row) + " analyzed",
    };
  }
  if (metric === "reported")
    return (
      <>
        <p className="sy-help">
          Each report keeps its original measure and 95% interval. Compare estimates within each scale.
          CI means confidence interval and CrI means credible interval.
        </p>
        {selectedRows.map((row) => {
          const r = finding(row)!;
          if (r.measure === "none") return null;
          const point = {
            ...label(row),
            estimate: r.estimate!,
            low: r.low!,
            high: r.high!,
            weight: null,
          };
          return (
            <Forest
              {...shared}
              key={row.case.id}
              metric={r.measure}
              interval={r.interval!}
              rows={[point]}
              pooled={null}
            />
          );
        })}
      </>
    );
  const rows = report.effects.map((e) => ({
    ...label(selectedRows.find((s) => s.case.id === e.id)!),
    ...e,
    weight: report.pooled ? e.weight : null,
  }));
  const p = report.pooled;
  return (
    <>
      <Forest {...shared} metric={metric} interval="confidence" rows={rows} pooled={p} />
      {p ? (
        <div className="sy-hetero">
          <div>
            <span>Heterogeneity</span>
            <b>I² {p.i2.toFixed(1)}%</b>
            <b>τ² {p.tau2.toPrecision(3)}</b>
            <b>
              Q {p.q.toFixed(2)} · {p.df} df
            </b>
          </div>
          <span>Few studies make these estimates uncertain.</span>
        </div>
      ) : (
        <p className="sy-help">
          One eligible estimate. Pooling requires at least two independent studies.
        </p>
      )}
      <p className="sy-help">
        Recalculated from observed events and denominators.{" "}
        {metric === "rd"
          ? "Differences are treatment minus control, per 1,000."
          : "Ratios compare treatment risk with control risk."}{" "}
        {p &&
          "Square area shows study weight. The diamond shows the pooled estimate and its 95% confidence interval."}
      </p>
    </>
  );
}

type Datum = { estimate: number; low: number; high: number };
function interval(x: Datum, ratio: boolean, places?: number) {
  const fmt = (n: number) => valueLabel(n, ratio, places);
  return (
    <>
      <b>{fmt(x.estimate)}</b> [{fmt(x.low)}, {fmt(x.high)}]
    </>
  );
}
function paperDate(date: string) {
  return date.length === 10 ? displayDate(date) : date || "Date unavailable";
}
export function StudyDetail({
  row,
  brief = false,
  registryRevision,
}: {
  row: Study;
  brief?: boolean;
  registryRevision?: number;
}) {
  const c = row.case,
    r = finding(row),
    d = c.sources.find((s) => s.id === r?.document_id) ?? c.sources.find((s) => s.role === "report")!;
  const manual = c.rule === "EXTRACTION";
  const source =
    manual || (row.local.length === 1 && !row.blocked)
      ? row.local[0]
      : row.local.find((s) => s.doi.toLowerCase() === d.doi?.toLowerCase());
  const nct = c.study.registry_id;
  return (
    <section className="sy-detail">
      <div className="between">
        <h3>{c.study.name}</h3>
        <span className="sy-role">{human(c.comparison.endpoint_role)} outcome</span>
      </div>
      {row.reason && <p className="sy-warning">{row.reason}</p>}
      <p>
        {c.study.design} · {c.study.population}
      </p>
      {r && (
        <>
          <div className="sy-arms">
            {(["treatment", "control"] as const).map((arm) => {
              const events = arm === "treatment" ? r.treatment_events : r.control_events;
              const n = arm === "treatment" ? r.treatment_n : r.control_n;
              const randomized = arm === "treatment" ? r.randomized_treatment_n : r.randomized_control_n;
              return (
                <div key={arm}>
                  <small>{arm === "control" ? c.study.comparator : c.study.intervention}</small>
                  <b>{events === null ? num(n) + " analyzed" : num(events) + " / " + num(n)}</b>
                  {events !== null && <span> · {percentage(events, n)}</span>}
                  {randomized !== null && n !== randomized && (
                    <small>
                      {num(randomized)} randomized · {num(randomized - n)} missing
                    </small>
                  )}
                </div>
              );
            })}
            {r.estimate !== null && r.low !== null && r.high !== null && (
              <div>
                <small>
                  Reported {r.measure.replaceAll("_", " ")}{" "}
                  {r.measure === "risk_difference" ? "(pp)" : ""}
                </small>
                <span>
                  {interval(
                    { estimate: r.estimate, low: r.low, high: r.high },
                    r.measure !== "risk_difference",
                  )}
                </span>
                <small>95% {r.interval} interval</small>
              </div>
            )}
          </div>
          <p>{r.notes}</p>
        </>
      )}
      <div className="sy-locator">
        <BookOpen size={16} />
        <div>
          <External url={d.url}>
            {d.venue} · {paperDate(d.published_on)}
          </External>
          <small>
            {r?.locator ?? c.evidence[0]?.locator}
            {r?.cutoff && " · Cutoff " + displayDate(r.cutoff)}
          </small>
        </div>
      </div>
      <div className="sy-refs">
        {!manual && (
          <a href={"?case=" + c.id + "&tab=Sources"}>
            Source trail <ArrowRight size={14} />
          </a>
        )}
        {source && (
          <a href={"?view=library&source=" + source.id + "&v=" + source.revision}>
            {labels[source.coverage]} · v{source.revision}
          </a>
        )}
        {registryRevision && nct && (
          <a href={"?view=library&source=" + nct + "&v=" + registryRevision}>
            Registration · v{registryRevision}
          </a>
        )}
        {source && nct && (
          <a href={"?view=protocols&pmid=" + source.id + "&nct=" + nct}>Protocol review</a>
        )}
        {source?.coverage === "full_text" && (
          <a href={"?view=audits&source=" + source.id + "&v=" + source.revision}>Numerical audit</a>
        )}
      </div>
      {!brief && (
        <>
          <h4>Publication history</h4>
          {c.sources.map((s) => {
            const x = c.results.find((v) => v.document_id === s.id);
            return (
              <div className="sy-version" key={s.id}>
                <External url={s.url}>
                  {version(s)} · {paperDate(s.published_on)}
                </External>
                <small>
                  {s.id === r?.document_id
                    ? row.reason
                      ? "Omitted"
                      : "Included"
                    : s.role === "notice"
                      ? "Notice only"
                      : human(s.status)}
                  {x && " · " + num(x.treatment_n + x.control_n) + " analyzed"}
                </small>
              </div>
            );
          })}
          <p>{c.explanation}</p>
        </>
      )}
    </section>
  );
}

export function Selection({ report, run, disabled }: { report: Evidence; run: Run; disabled: boolean }) {
  const opt = report.settings;
  return (
    <>
      <div className="between">
        <h3>Study selection</h3>
        <label className="sy-toggle">
          <input
            type="checkbox"
            checked={opt.primary}
            disabled={
              disabled ||
              !report.studies.some((s) => !s.blocked && s.case.comparison.endpoint_role !== "primary")
            }
            onChange={(e) => run({ ...opt, primary: e.currentTarget.checked })}
          />{" "}
          Primary outcomes only
        </label>
      </div>
      <p className="sy-help">
        Each reviewed study contributes at most one result. Removing a study saves a separate analysis.
        Identified retractions and unresolved overlaps stay excluded.
      </p>
      <div className="sy-compare">
        {report.studies.map((row) => {
          const id = row.case.id,
            excluded = opt.omit.includes(id);
          const fixed =
            !!row.blocked || (opt.primary && row.case.comparison.endpoint_role !== "primary");
          return (
            <div className="sy-column" key={id}>
              <div className="between">
                <label className="sy-toggle">
                  <input
                    aria-label={"Include " + row.case.study.name}
                    type="checkbox"
                    checked={!row.reason}
                    disabled={disabled || fixed || (!excluded && !!row.reason)}
                    onChange={() =>
                      run({
                        ...opt,
                        omit: excluded ? opt.omit.filter((i) => i !== id) : [...opt.omit, id],
                      })
                    }
                  />
                  {row.reason ? "Excluded" : "Included"}
                </label>
                {row.case.study.registry_id && (
                  <External url={"https://clinicaltrials.gov/study/" + row.case.study.registry_id}>
                    {row.case.study.registry_id}
                  </External>
                )}
              </div>
              <StudyDetail
                row={row}
                registryRevision={
                  report.manual?.studies.find((s) => s.nct === row.case.study.registry_id)?.registry
                }
              />
            </div>
          );
        })}
      </div>
    </>
  );
}
export function Sensitivity({
  report: r,
  run,
  disabled,
}: {
  report: Evidence;
  run: Run;
  disabled: boolean;
}) {
  const metric = r.settings.metric;
  if (metric === "reported" || !r.included.length)
    return (
      <div className="sy-empty">
        <CircleAlert size={20} />
        <p>Choose an eligible binary comparison on a common scale to run sensitivity analyses.</p>
      </div>
    );
  const trials = r.studies.filter((s) => r.included.includes(s.case.id));
  const missing = trials.reduce((sum, row) => {
    const v = finding(row)!;
    return (
      sum +
      (v.randomized_treatment_n ?? v.treatment_n) -
      v.treatment_n +
      (v.randomized_control_n ?? v.control_n) -
      v.control_n
    );
  }, 0);
  const rows = [{ ...r, label: "Current analysis" }, ...r.sensitivity];
  return (
    <>
      <h3>How sensitive is the estimate?</h3>
      <p className="sy-help">
        {metric === "rr" ? "Risk ratios" : "Risk differences per 1,000"} with 95% confidence intervals.{" "}
        {r.pooled
          ? "Remove one trial at a time or switch the model. A single remaining trial shows its own estimate."
          : "There is no combined estimate with this selection."}
      </p>
      <div className="sy-scenarios">
        {rows.map((row, i) => {
          const point = row.pooled ?? row.effects[0];
          return (
            <div key={i}>
              <div>
                <b>{row.label}</b>
                <small>
                  {row.included.length > 1
                    ? row.included.length + " trials · pooled"
                    : (trials.find((x) => x.case.id === row.included[0])?.case.study.name ??
                      "No estimate")}{" "}
                  · {num(row.counts.reduce((sum, c) => sum + c.control_n + c.treatment_n, 0))} analyzed
                </small>
              </div>
              <span>
                {point ? interval(point, metric === "rr", metric === "rr" ? 3 : 2) : "Unavailable"}
              </span>
              {i > 0 && row.settings && (
                <button className="action" disabled={disabled} onClick={() => run(row.settings!)}>
                  Apply <ChevronRight size={14} />
                </button>
              )}
              {!row.settings && (
                <details>
                  <summary>Inputs</summary>
                  {row.counts.map((c) => (
                    <small key={c.id}>
                      {trials.find((x) => x.case.id === c.id)?.case.study.name} ·{" "}
                      {num(c.treatment_events)}/{num(c.treatment_n)} vs {num(c.control_events)}/
                      {num(c.control_n)}
                    </small>
                  ))}
                </details>
              )}
            </div>
          );
        })}
      </div>
      {missing > 0 && (
        <div className="sy-note">
          <h4>Missing outcomes · {num(missing)} participants</h4>
          <p>
            These two hypothetical scenarios count every missing outcome as an event in one arm and as a
            non-event in the other, using the supplied randomized totals. The main analysis keeps
            observed denominators. These scenarios do not replace the original data.
          </p>
        </div>
      )}
      <p className="sy-help">
        Each scenario uses the selected metric. Model changes preserve the same trials. The scenarios and
        their counts are part of the exported record.
      </p>
    </>
  );
}
