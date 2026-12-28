"use client";

import { useId, useState, type FormEvent } from "react";
import { CircleCheck, Plus } from "lucide-react";
import type { Rating, RatingInput } from "./synthesis";
import "./certainty.css";

type Domain = RatingInput["domains"][number];
const domains: { id: Domain["id"]; title: string; prompt: string }[] = [
  {
    id: "bias",
    title: "Risk of bias",
    prompt: "Could study methods or missing data distort this result?",
  },
  {
    id: "inconsistency",
    title: "Inconsistency",
    prompt: "How do the size and direction of effects compare?",
  },
  {
    id: "indirectness",
    title: "Indirectness",
    prompt: "Do the populations, treatments and outcomes fit the question?",
  },
  {
    id: "imprecision",
    title: "Imprecision",
    prompt: "Which meaningful effects fall within the intervals?",
  },
  {
    id: "publication",
    title: "Publication bias",
    prompt: "Which studies or results might be missing from the search?",
  },
];
const concerns: Record<Domain["concern"], string> = {
  none: "No serious concern",
  serious: "Serious",
  very_serious: "Very serious",
  unclear: "Unclear",
};
const levels: Record<RatingInput["level"], string> = {
  high: "High",
  moderate: "Moderate",
  low: "Low",
  very_low: "Very low",
};

type Props = {
  entries: Rating[];
  busy: boolean;
  blocked: string;
  onSave: (input: RatingInput) => Promise<boolean>;
};

function Assessment({ entry, latest }: { entry: Rating; latest: boolean }) {
  return (
    <article className="ce-entry">
      <header>
        <span className="ce-level">{levels[entry.level]} certainty</span>
        <strong>{entry.reviewer}</strong>
        <small>
          {latest ? "Latest" : "Earlier"} ·{" "}
          <time dateTime={entry.created}>{new Date(entry.created).toLocaleString()}</time>
        </small>
      </header>
      <p>{entry.rationale}</p>
      <dl>
        {entry.domains.map(({ id, concern, reason }) => (
          <div key={id}>
            <dt>{domains.find((d) => d.id === id)?.title}</dt>
            <dd className="ce-concern" data-concern={concern}>
              {concerns[concern]}
            </dd>
            <dd>{reason}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export function Certainty({ entries, busy, blocked, onSave }: Props) {
  const prefix = useId();
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const disabled = busy || status === "saving";
  const history = [...entries].sort((a, b) => b.id - a.id);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled || blocked) return;
    const form = event.currentTarget;
    for (const field of form.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
      "input,textarea",
    )) {
      if (!field.value.trim()) {
        field.setCustomValidity("Enter text for this field.");
        field.reportValidity();
        return;
      }
    }
    const data = new FormData(form);
    const value = (name: string) => String(data.get(name) ?? "").trim();
    setStatus("saving");
    try {
      const saved = await onSave({
        domains: domains.map(({ id }) => ({
          id,
          concern: value(id) as Domain["concern"],
          reason: value(id + "-reason"),
        })),
        level: value("level") as RatingInput["level"],
        rationale: value("rationale"),
        reviewer: value("reviewer"),
      });
      if (saved) {
        setOpen(false);
        setStatus("saved");
      } else setStatus("failed");
    } catch {
      setStatus("failed");
    }
  }

  return (
    <section className="certainty" aria-labelledby={prefix}>
      <div className="between">
        <h3 id={prefix}>Certainty of evidence</h3>
        {!blocked && (
          <button
            type="button"
            className="outline"
            aria-expanded={open}
            disabled={disabled}
            onClick={() => {
              setOpen(!open);
              setStatus("idle");
            }}
          >
            {!open && <Plus size={15} aria-hidden="true" />}
            {open ? "Cancel" : "Add assessment"}
          </button>
        )}
      </div>
      <p>
        Assess confidence in this outcome for the selected studies. The search is incomplete. These
        reviewer judgments do not constitute a formal GRADE assessment.
      </p>
      {blocked ? (
        <p className="ce-blocked">{blocked}</p>
      ) : open ? (
        <form
          onSubmit={submit}
          onInput={(event) => {
            const field = event.target;
            if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement)
              field.setCustomValidity("");
          }}
        >
          <fieldset disabled={disabled}>
            <legend>Choose a level of concern and cite the evidence for each judgment.</legend>
            {domains.map(({ id, title, prompt }) => (
              <div className="ce-field" key={id}>
                <div>
                  <label htmlFor={prefix + id}>{title}</label>
                  <small id={prefix + id + "-prompt"}>{prompt}</small>
                </div>
                <select
                  id={prefix + id}
                  name={id}
                  required
                  defaultValue=""
                  aria-describedby={prefix + id + "-prompt"}
                >
                  <option value="" disabled>
                    Choose concern
                  </option>
                  {Object.entries(concerns).map(([v, name]) => (
                    <option value={v} key={v}>
                      {name}
                    </option>
                  ))}
                </select>
                <textarea
                  aria-label={title + " reason"}
                  name={id + "-reason"}
                  placeholder="Reason and source"
                  rows={2}
                  maxLength={800}
                  required
                />
              </div>
            ))}
            <div className="ce-final">
              <div>
                <label htmlFor={prefix + "level"}>Overall certainty</label>
                <select id={prefix + "level"} name="level" required defaultValue="">
                  <option value="" disabled>
                    Choose certainty
                  </option>
                  {Object.entries(levels).map(([v, name]) => (
                    <option value={v} key={v}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor={prefix + "reviewer"}>Reviewer</label>
                <input
                  id={prefix + "reviewer"}
                  name="reviewer"
                  required
                  maxLength={100}
                  placeholder="Your name"
                />
              </div>
              <div>
                <label htmlFor={prefix + "rationale"}>Overall rationale</label>
                <textarea
                  id={prefix + "rationale"}
                  name="rationale"
                  rows={3}
                  maxLength={2500}
                  required
                  placeholder="Explain how the evidence and its limits inform your overall judgment."
                />
              </div>
            </div>
          </fieldset>
          {status === "failed" && (
            <p role="alert">
              Could not save your assessment. Your draft is still here. Please try again.
            </p>
          )}
          <div className="between">
            <small>
              Other reviewers can see all saved assessments. Reviewer names are unverified. Leave out
              patient identifiers.
            </small>
            <button type="submit" className="export" disabled={disabled}>
              {status === "saving" ? "Saving…" : "Save assessment"}
            </button>
          </div>
        </form>
      ) : status === "saved" ? (
        <p role="status">
          <CircleCheck size={16} aria-hidden="true" /> Assessment saved.
        </p>
      ) : null}
      {history.length ? (
        <div className="ce-history">
          <h4>Assessment history · {history.length}</h4>
          {history.map((entry, i) => (
            <Assessment key={entry.id} entry={entry} latest={i === 0} />
          ))}
        </div>
      ) : (
        !open && !blocked && <small>No reviewer has assessed this selection yet.</small>
      )}
    </section>
  );
}
