"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { displayDate } from "./common";
import type { Statement, StatementInput, AppraisalInput, Publication, TimelineView } from "./timeline";
import "./timeline-forms.css";

type Actions<T> = {
  busy: boolean;
  error: string;
  onCancel: () => void;
  onSave: (input: T) => Promise<boolean>;
};

const field = (data: FormData, key: string) => String(data.get(key) ?? "").trim();

function ReviewForm({
  title,
  intro,
  children,
  action,
  busy,
  error,
  onSave,
  onCancel,
}: Actions<FormData> & {
  title: string;
  intro: ReactNode;
  children: ReactNode;
  action: string;
}) {
  const id = useId();
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const disabled = busy || saving;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (disabled) return;
    const data = new FormData(event.currentTarget);
    setSaving(true);
    setFailed(false);
    try {
      setFailed(!(await onSave(data)));
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="tf-form"
      aria-labelledby={id}
      aria-busy={disabled}
      onSubmit={submit}
      onInput={(event) => {
        const input = event.target;
        if (
          input instanceof HTMLTextAreaElement ||
          (input instanceof HTMLInputElement && input.type === "text")
        ) {
          input.setCustomValidity(
            input.value && !input.value.trim() ? "Enter text for this field." : "",
          );
        }
      }}
    >
      <h2 id={id}>{title}</h2>
      <p className="tf-intro">{intro}</p>
      <fieldset className="tf-fields" disabled={disabled}>
        {children}
        <label className="tf-wide">
          Reviewer
          <input required name="reviewer" maxLength={90} placeholder="Your name" />
        </label>
        {(error || failed) && (
          <p className="tf-wide" role="alert">
            {error || "Could not save your entry. Check the fields and try again."}
          </p>
        )}
        <div className="tf-actions tf-wide">
          <small>
            Anyone using this instance can read saved entries. Names are self-reported. Leave out
            personal health information.
          </small>
          <div>
            <button type="button" className="outline" onClick={onCancel}>
              Cancel
            </button>
            <button type="submit" className="export">
              {saving ? "Saving…" : action}
            </button>
          </div>
        </div>
      </fieldset>
    </form>
  );
}

function Choices({
  legend,
  hint,
  name,
  options,
  requiredIds,
  fixed,
}: {
  legend: string;
  hint: string;
  name: string;
  options: { id: string; title: string }[];
  requiredIds: string[];
  fixed?: string;
}) {
  const hintId = useId();
  const [selected, setSelected] = useState<string[]>([]);
  // Require one checkbox from the relevant subset, while leaving each choice independent.
  const unmet = !requiredIds.some((id) => id === fixed || selected.includes(id));
  const first = unmet ? options.find((option) => requiredIds.includes(option.id))?.id : null;
  return (
    <fieldset className="tf-options tf-wide" aria-describedby={hintId}>
      <legend>{legend}</legend>
      <small id={hintId}>{hint}</small>
      {options.map(({ id, title }) => (
        <label className="tf-check" key={id}>
          <input
            name={name}
            type="checkbox"
            value={id}
            checked={fixed === id || selected.includes(id)}
            disabled={fixed === id}
            required={first === id}
            onChange={(event) => {
              setSelected(
                event.target.checked ? [...selected, id] : selected.filter((item) => item !== id),
              );
            }}
          />
          <span>{title}</span>
        </label>
      ))}
    </fieldset>
  );
}

function ReleaseDate({ min = "2019-12-01", today }: { min?: string; today: string }) {
  return (
    <label>
      Public release date
      <input required name="date" type="date" min={min} max={today} />
    </label>
  );
}

function SourceFields() {
  return (
    <>
      <label>
        Source URL
        <input
          type="url"
          required
          name="url"
          maxLength={1000}
          pattern="https://.+"
          title="Use a public HTTPS address"
          placeholder="https://"
        />
      </label>
      <label>
        Source location
        <input required name="locator" maxLength={350} placeholder="Page, section or paragraph" />
      </label>
    </>
  );
}

type PublicationProps = Actions<Publication> & {
  source: TimelineView["undated"][number];
};

export function PublicationForm({ source, onSave, ...actions }: PublicationProps) {
  const { fingerprint, revision } = source;
  if (!source.can_date || !fingerprint || !revision) {
    return (
      <div className="tf-form">
        <h2>Release date unavailable</h2>
        <p className="tf-empty">{source.reason}</p>
        <button className="outline" type="button" onClick={actions.onCancel}>
          Cancel
        </button>
      </div>
    );
  }
  return (
    <ReviewForm
      {...actions}
      key={fingerprint}
      title="Verify a public release"
      intro={
        <>
          <strong>{source.title}</strong>
          Check when this exact edition and its counts became public. A data cutoff or the date the
          library captured the report cannot establish its release date.{" "}
          <a
            href={"?view=library&source=" + source.id + "&v=" + revision}
            target="_blank"
            rel="noopener noreferrer"
          >
            Open PMID {source.id} · v{revision} ↗
          </a>
        </>
      }
      action="Record release"
      onSave={(data) =>
        onSave({
          source: source.id,
          fingerprint,
          date: field(data, "date"),
          url: field(data, "url"),
          locator: field(data, "locator"),
          reviewer: field(data, "reviewer"),
          confirmed: true,
        })
      }
    >
      <div className="tf-wide">
        <ReleaseDate today={new Date().toISOString().slice(0, 10)} />
      </div>
      <SourceFields />
      <label className="tf-check tf-confirm tf-wide">
        <input type="checkbox" required name="confirmed" />
        <span>
          I checked the dated public version and confirmed that it contains the event counts and
          denominators used for this question.
        </span>
      </label>
    </ReviewForm>
  );
}

type StatementProps = Actions<StatementInput> & {
  claims: { id: string; label: string; topic: string }[];
  statements: Statement[];
  current: string;
};

export function StatementForm({ claims, statements, current, onSave, ...actions }: StatementProps) {
  const [priorId, setPriorId] = useState("");
  const [institution, setInstitution] = useState("");
  const today = new Date().toISOString().slice(0, 10);
  const superseded = new Set(statements.map((s) => s.previous));
  const latest = statements
    .filter(
      (s) =>
        !superseded.has(s.id) &&
        s.date < today &&
        s.claims.some((key) => claims.some((c) => c.id === key)),
    )
    .sort((a, b) => b.date.localeCompare(a.date));
  const prior = latest.find((s) => s.id === priorId);
  const earliest = prior
    ? new Date(Date.parse(prior.date) + 86400000).toISOString().slice(0, 10)
    : undefined;
  const needsShared = prior && !prior.claims.includes(current);

  return (
    <ReviewForm
      {...actions}
      title="Record an institutional statement"
      intro="Use a dated public source. Preserve the institution’s qualifications and distinguish a trial decision from advice to patients."
      action="Add statement"
      onSave={(data) =>
        onSave({
          institution: field(data, "institution"),
          date: field(data, "date"),
          kind: field(data, "kind") as StatementInput["kind"],
          title: field(data, "title"),
          summary: field(data, "summary"),
          scope: field(data, "scope"),
          url: field(data, "url"),
          locator: field(data, "locator"),
          claims: [current, ...data.getAll("claims").map(String)],
          previous: prior?.id ?? null,
          reviewer: field(data, "reviewer"),
          confirmed: true,
        })
      }
    >
      <label className="tf-wide">
        Previous statement
        <select
          name="previous"
          aria-label="Previous statement"
          value={prior?.id ?? ""}
          onChange={(e) => setPriorId(e.target.value)}
        >
          <option value="">Start a new series</option>
          {latest.map((s) => (
            <option key={s.id} value={s.id}>
              {s.institution} · {displayDate(s.date)} · {s.title}
            </option>
          ))}
        </select>
      </label>
      <label>
        Institution
        <input
          required
          name="institution"
          maxLength={90}
          readOnly={!!prior}
          placeholder="Issuing organization"
          value={prior?.institution ?? institution}
          onChange={(e) => setInstitution(e.target.value)}
        />
      </label>
      <ReleaseDate min={earliest} today={today} />
      <label className="tf-wide">
        Statement type
        <select required name="kind" aria-label="Statement type" defaultValue="">
          <option value="" disabled>
            Choose a type
          </option>
          <option value="recommendation">Recommendation</option>
          <option value="regulatory">Regulatory action</option>
          <option value="trial">Trial decision</option>
          <option value="statement">Public statement</option>
        </select>
      </label>
      <label className="tf-wide">
        Title
        <input
          required
          name="title"
          maxLength={130}
          placeholder="Describe the claim or action in a few words"
        />
      </label>
      <label className="tf-wide">
        Summary
        <textarea
          required
          name="summary"
          maxLength={1200}
          rows={3}
          placeholder="Paraphrase what the institution said or decided, including any uncertainty."
        />
      </label>
      <label className="tf-wide">
        Scope
        <textarea
          required
          name="scope"
          maxLength={600}
          rows={2}
          placeholder="Who was affected, in what setting and under which conditions?"
        />
      </label>
      <SourceFields />
      <Choices
        legend="Linked questions"
        hint={
          needsShared
            ? "Include at least one of the previous questions (" +
              claims
                .filter((c) => prior.claims.includes(c.id))
                .map((c) => c.label)
                .join(", ") +
              ")."
            : "The current question stays linked. Select any other relevant questions."
        }
        name="claims"
        options={claims.map((c) => ({ id: c.id, title: c.topic + " · " + c.label }))}
        requiredIds={prior?.claims ?? []}
        fixed={current}
      />
      <label className="tf-check tf-confirm tf-wide">
        <input type="checkbox" required name="confirmed" />
        <span>
          I checked the source, public release date, summary and scope. The linked questions provide
          context and do not imply that the institution cited these studies.
        </span>
      </label>
    </ReviewForm>
  );
}

type AppraisalProps = Actions<AppraisalInput> & {
  statement: Statement;
  asOf: string;
  available: { id: string; title: string }[];
};

export function AppraisalForm({ statement, asOf, available, onSave, ...actions }: AppraisalProps) {
  const [fit, setFit] = useState("");
  const empty = available.length === 0;
  const needsSource = fit === "supports" || fit === "challenges" || fit === "mixed";

  return (
    <ReviewForm
      {...actions}
      title="Appraise the statement"
      intro={
        <>
          <strong>
            {statement.institution} · {statement.title}
          </strong>
          Use only evidence public by {displayDate(asOf)}. This retrospective appraisal covers the
          selected question and the available sample.
        </>
      }
      action="Save appraisal"
      onSave={(data) =>
        onSave({
          reviewer: field(data, "reviewer"),
          fit: field(data, "fit") as AppraisalInput["fit"],
          strength: empty ? "unassessed" : (field(data, "strength") as AppraisalInput["strength"]),
          reason: field(data, "reason"),
          counterpoint: field(data, "counterpoint"),
          sources: data.getAll("sources").map(String),
        })
      }
    >
      <label>
        Evidence fit
        <select
          required
          aria-label="Evidence fit"
          name="fit"
          value={fit}
          onChange={(e) => setFit(e.target.value)}
        >
          <option value="" disabled>
            Choose fit
          </option>
          <option value="supports" disabled={empty}>
            Supports the statement
          </option>
          <option value="challenges" disabled={empty}>
            Challenges the statement
          </option>
          <option value="mixed" disabled={empty}>
            Mixed evidence
          </option>
          <option value="insufficient">Insufficient evidence</option>
          <option value="different_scope">Different scope</option>
        </select>
      </label>
      <label>
        Evidence strength
        <select
          required
          aria-label="Evidence strength"
          name="strength"
          disabled={empty}
          defaultValue={empty ? "unassessed" : ""}
        >
          <option value="" disabled>
            Choose strength
          </option>
          <option value="high">High</option>
          <option value="moderate">Moderate</option>
          <option value="low">Low</option>
          <option value="very_low">Very low</option>
          <option value="unassessed">Unassessed</option>
        </select>
      </label>
      {empty ? (
        <p className="tf-empty tf-wide">
          No eligible sources for this date. Record the evidence gap or explain how the question differs
          in scope. Strength remains unassessed.
        </p>
      ) : (
        <Choices
          name="sources"
          legend="Sources reviewed"
          hint={
            needsSource
              ? "Select at least one source for this judgment."
              : "Select the sources you checked for this appraisal."
          }
          options={available}
          requiredIds={needsSource ? available.map((s) => s.id) : []}
        />
      )}
      <label className="tf-wide">
        Reasoning
        <textarea
          required
          name="reason"
          maxLength={1400}
          rows={3}
          placeholder="Explain your judgments. Cite specific findings, limitations or missing evidence."
        />
      </label>
      <label className="tf-wide">
        Counterpoint
        <textarea
          required
          name="counterpoint"
          maxLength={1000}
          rows={3}
          placeholder="Describe the strongest counterevidence or alternative explanation available by this date."
        />
      </label>
    </ReviewForm>
  );
}
