"use client";

import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowUpRight, LibraryBig, Plus, Trash2 } from "lucide-react";
import { human, percentage } from "./common";
import type { Candidate, QuestionInput } from "./synthesis";
import "./new-question.css";

type Props = {
  sources: Candidate[];
  onCreate: (input: QuestionInput) => Promise<boolean>;
  busy: boolean;
  onClose: () => void;
  error: string;
};
type Study = QuestionInput["studies"][number];
type Slot = { key: number; source?: Candidate };

function identity(source: Candidate) {
  return source.id + ":" + source.nct;
}
function conflicts(a: Candidate, b: Candidate) {
  return a.id === b.id || a.nct === b.nct;
}

function Counts({ arm, prefix }: { arm: "treatment" | "control"; prefix: string }) {
  const title = human(arm);
  const [events, setEvents] = useState("");
  const [total, setTotal] = useState("");
  const valid =
    Number.isInteger(+events) &&
    Number.isInteger(+total) &&
    +events > 0 &&
    +total > +events &&
    +total <= 1e8;
  return (
    <div className="nq-counts">
      <strong>{title}</strong>
      <label>
        Events
        <input
          aria-label={title + " events"}
          name={prefix + arm + "_events"}
          type="number"
          inputMode="numeric"
          min={1}
          max={99999999}
          required
          value={events}
          onChange={(e) => setEvents(e.target.value)}
        />
      </label>
      <label>
        Analyzed
        <input
          aria-label={title + " analyzed"}
          name={prefix + arm + "_n"}
          type="number"
          inputMode="numeric"
          min={Number.isInteger(+events) && +events > 0 ? +events + 1 : 2}
          max={100000000}
          required
          value={total}
          onChange={(e) => setTotal(e.target.value)}
        />
      </label>
      <span aria-live="polite">{valid ? percentage(+events, +total) : "—"}</span>
      {events && total && !valid && (
        <small>
          Use whole numbers. Events must be positive and below the analyzed total, up to 100,000,000
          participants.
        </small>
      )}
    </div>
  );
}

function ReportFields({ source, prefix }: { source: Candidate; prefix: string }) {
  return (
    <>
      <div className="nq-reference">
        <p>{source.title}</p>
        <div>
          <a
            target="_blank"
            rel="noopener noreferrer"
            href={"?view=library&source=" + source.id + "&v=" + source.revision}
          >
            PMID {source.id} · v{source.revision} · {human(source.coverage)} <ArrowUpRight size={14} />
          </a>
          <a
            target="_blank"
            rel="noopener noreferrer"
            href={"?view=library&source=" + source.nct + "&v=" + source.registry}
          >
            {source.nct} · v{source.registry} <ArrowUpRight size={14} />
          </a>
        </div>
        <small>Changing reports clears the fields below.</small>
      </div>
      <div className="nq-fields">
        <label className="nq-wide">
          Study name
          <input
            name={prefix + "name"}
            required
            maxLength={100}
            placeholder="Unique name for the plot"
          />
        </label>
        <label>
          Comparator
          <input name={prefix + "comparator"} required maxLength={180} placeholder="Control regimen" />
        </label>
        <label>
          Outcome role
          <select name={prefix + "role"} aria-label="Outcome role" required defaultValue="">
            <option value="" disabled>
              Choose role
            </option>
            <option value="primary">Primary</option>
            <option value="secondary">Secondary</option>
          </select>
        </label>
      </div>
      <div className="nq-arms">
        <Counts arm="treatment" prefix={prefix} />
        <Counts arm="control" prefix={prefix} />
      </div>
      <label>
        Source location
        <input
          name={prefix + "locator"}
          required
          maxLength={500}
          placeholder="Page, table, row or abstract section"
        />
      </label>
    </>
  );
}

export function NewQuestion({ sources, onCreate, busy, onClose, error }: Props) {
  const [slots, setSlots] = useState<Slot[]>([{ key: 1 }, { key: 2 }]);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [duplicate, setDuplicate] = useState<number>();
  const disabled = busy || saving;
  const max = Math.min(
    12,
    new Set(sources.map((s) => s.id)).size,
    new Set(sources.map((s) => s.nct)).size,
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const value = (name: string) => String(data.get(name) ?? "").trim();
    const names = new Set<string>();
    const studies: Study[] = [];
    for (const { key, source } of slots) {
      if (!source) return;
      const prefix = key + "-";
      const name = value(prefix + "name");
      const normalized = name.replace(/\s+/g, " ").toLowerCase();
      if (names.has(normalized)) {
        const input = form.elements.namedItem(prefix + "name") as HTMLInputElement;
        setDuplicate(key);
        input.focus();
        return;
      }
      names.add(normalized);
      const { id, revision, fingerprint, nct, registry, trial_hash } = source;
      studies.push({
        id,
        revision,
        fingerprint,
        nct,
        registry,
        trial_hash,
        name,
        comparator: value(prefix + "comparator"),
        role: value(prefix + "role") as Study["role"],
        locator: value(prefix + "locator"),
        treatment_events: Number(value(prefix + "treatment_events")),
        treatment_n: Number(value(prefix + "treatment_n")),
        control_events: Number(value(prefix + "control_events")),
        control_n: Number(value(prefix + "control_n")),
      });
    }
    if (!data.has("confirmed")) return;
    setSaving(true);
    setFailed(false);
    try {
      const created = await onCreate({
        label: value("label"),
        topic: value("topic"),
        question: value("question"),
        population: value("population"),
        outcome: value("outcome"),
        horizon: value("horizon"),
        direction: value("direction") as QuestionInput["direction"],
        reviewer: value("reviewer"),
        rationale: value("rationale"),
        confirmed: true,
        studies,
      });
      setFailed(!created);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }
  return (
    <section className="nq">
      <button className="action" disabled={disabled} onClick={onClose}>
        <ArrowLeft size={15} />
        Back to synthesis
      </button>
      <h1>New question</h1>
      <p>
        Compare one binary outcome across 2–12 independent randomized trials. Enter aggregate counts from
        the saved reports.
      </p>
      {max < 2 ? (
        <div className="panel nq-empty">
          <LibraryBig size={23} />
          <h2>{busy ? "Finding saved reports…" : "More trial reports needed"}</h2>
          {!busy && (
            <>
              <p>
                Save at least two eligible papers with distinct PubMed IDs and trial registrations. Check
                each link to its ClinicalTrials.gov record before combining studies.
              </p>
              <a className="action" href="?view=library">
                Open source library <ArrowUpRight size={15} />
              </a>
            </>
          )}
          {error && <p role="alert">{error}</p>}
        </div>
      ) : (
        <form
          onSubmit={submit}
          aria-busy={disabled}
          onInput={(event) => {
            const field = event.target;
            setDuplicate(undefined);
            if (
              field instanceof HTMLTextAreaElement ||
              (field instanceof HTMLInputElement && field.type === "text")
            )
              field.setCustomValidity(
                field.value && !field.value.trim() ? "Enter text for this field." : "",
              );
          }}
        >
          <fieldset disabled={disabled} className="panel">
            <h2>
              <span>1</span>Define the comparison
            </h2>
            <div className="nq-fields">
              <label>
                Short label
                <input name="label" required maxLength={100} placeholder="Name for the question list" />
              </label>
              <label>
                Intervention
                <input name="topic" required maxLength={100} placeholder="Treatment and regimen" />
              </label>
              <label className="nq-wide">
                Research question
                <input
                  name="question"
                  required
                  maxLength={500}
                  placeholder="What are you comparing, in whom and over what period?"
                />
              </label>
              <label>
                Population
                <input
                  name="population"
                  required
                  maxLength={500}
                  placeholder="Participants and setting"
                />
              </label>
              <label>
                Binary outcome
                <input
                  name="outcome"
                  required
                  maxLength={500}
                  placeholder="Event counted in both arms"
                />
              </label>
              <label>
                Follow-up
                <input
                  name="horizon"
                  required
                  maxLength={180}
                  placeholder="Time window and starting point"
                />
              </label>
              <label>
                Better outcome
                <select name="direction" aria-label="Better outcome" defaultValue="" required>
                  <option value="" disabled>
                    Choose direction
                  </option>
                  <option value="lower">Fewer events</option>
                  <option value="higher">More events</option>
                </select>
              </label>
            </div>
          </fieldset>
          <div className="nq-heading">
            <h2>
              <span>2</span>Study reports
            </h2>
            <p>
              Use the analyzed denominator for this outcome in each arm. Each arm must have at least one
              event and one non-event.
            </p>
          </div>
          <div className="nq-studies">
            {slots.map(({ key, source }, i) => (
              <fieldset key={key} className="panel" disabled={disabled} aria-label={"Study " + (i + 1)}>
                <div className="between">
                  <h3>Study {i + 1}</h3>
                  {slots.length > 2 && (
                    <button
                      className="action"
                      type="button"
                      aria-label={"Remove study " + (i + 1)}
                      onClick={() => {
                        setDuplicate(undefined);
                        setSlots(slots.filter((s) => s.key !== key));
                      }}
                    >
                      <Trash2 size={14} />
                      Remove
                    </button>
                  )}
                </div>
                <label>
                  Saved report
                  <select
                    aria-label="Saved report"
                    required
                    value={source ? identity(source) : ""}
                    onChange={(event) => {
                      const next = sources.find((s) => identity(s) === event.target.value);
                      setSlots(slots.map((s) => (s.key === key ? { key, source: next } : s)));
                    }}
                  >
                    <option value="">
                      {source ? "Clear selection" : "Choose a report and registration"}
                    </option>
                    {sources.map((s) => (
                      <option
                        value={identity(s)}
                        key={identity(s)}
                        disabled={slots.some(
                          (other) => other.key !== key && other.source && conflicts(s, other.source),
                        )}
                      >
                        PMID {s.id} · {s.nct} · {s.title}
                      </option>
                    ))}
                  </select>
                </label>
                {duplicate === key && <p role="alert">Use a different name for each study.</p>}
                {source && <ReportFields key={identity(source)} source={source} prefix={key + "-"} />}
              </fieldset>
            ))}
          </div>
          {slots.length < max && (
            <button
              className="outline"
              type="button"
              disabled={disabled}
              onClick={() => setSlots([...slots, { key: slots[slots.length - 1].key + 1 }])}
            >
              <Plus size={16} />
              Add study
            </button>
          )}
          <fieldset disabled={disabled} className="panel nq-review">
            <h2>
              <span>3</span>Reviewer confirmation
            </h2>
            <label>
              Reviewer
              <input name="reviewer" required maxLength={100} placeholder="Your name" />
            </label>
            <label>
              Rationale
              <textarea
                name="rationale"
                required
                maxLength={1500}
                rows={3}
                placeholder="Explain how you checked study independence and why these comparisons belong together. Describe important differences."
              />
            </label>
            <label className="nq-check">
              <input type="checkbox" name="confirmed" required />
              <span>
                I confirm these randomized comparisons use the same intervention, compatible populations,
                controls, outcomes and follow-up, and independent participants with no shared controls. I
                checked the counts and source locations.
              </span>
            </label>
            {(error || failed) && (
              <p role="alert">
                {error || "Could not save this question. Check your entries and try again."}
              </p>
            )}
            <div className="between">
              <small>
                Other reviewers can see the saved question and reviewer notes. Names are self-reported.
                Leave out patient identifiers and private health information.
              </small>
              <button type="submit" className="export">
                {saving ? "Creating…" : "Create question"}
              </button>
            </div>
          </fieldset>
        </form>
      )}
    </section>
  );
}
