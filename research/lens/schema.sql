-- A registry can cover several comparisons. A DOI can identify several versions.
CREATE TABLE studies (
    id TEXT NOT NULL PRIMARY KEY,
    name TEXT NOT NULL,
    registry_id TEXT,
    design TEXT NOT NULL,
    population TEXT NOT NULL,
    intervention TEXT NOT NULL,
    comparator TEXT NOT NULL
);
CREATE INDEX studies_registry ON studies (registry_id);

CREATE TABLE claims (
    id TEXT NOT NULL PRIMARY KEY,
    question TEXT NOT NULL,
    population TEXT NOT NULL,
    outcome TEXT NOT NULL,
    horizon TEXT NOT NULL
);

CREATE TABLE comparisons (
    id TEXT NOT NULL PRIMARY KEY,
    study_id TEXT NOT NULL REFERENCES studies,
    claim_id TEXT NOT NULL REFERENCES claims,
    label TEXT NOT NULL,
    endpoint_role TEXT NOT NULL CHECK (endpoint_role IN ('primary', 'secondary', 'other'))
);
CREATE INDEX comparisons_for_claim ON comparisons (claim_id, study_id);
CREATE INDEX comparisons_for_study ON comparisons (study_id);

-- Each row describes one published version. Coverage describes the reviewed material.
CREATE TABLE documents (
    id TEXT NOT NULL PRIMARY KEY,
    title TEXT NOT NULL,
    venue TEXT NOT NULL,
    doi TEXT,
    kind TEXT NOT NULL CHECK (kind IN (
        'article', 'preprint', 'correction', 'retraction', 'protocol',
        'registry', 'supplement', 'analysis'
    )),
    status TEXT NOT NULL CHECK (status IN ('current', 'superseded', 'retracted', 'corrected')),
    published_on TEXT NOT NULL,
    url TEXT NOT NULL,
    coverage TEXT NOT NULL CHECK (coverage IN (
        'abstract', 'selected_sections', 'notice', 'full_text', 'metadata'
    )),
    supersedes_id TEXT REFERENCES documents DEFERRABLE INITIALLY DEFERRED,
    notice_for_id TEXT REFERENCES documents DEFERRABLE INITIALLY DEFERRED,
    CHECK ((kind IN ('correction', 'retraction')) = (notice_for_id IS NOT NULL)),
    CHECK (id <> notice_for_id),
    CHECK (id <> supersedes_id)
);
CREATE INDEX documents_notices ON documents (notice_for_id);
CREATE INDEX documents_doi ON documents (doi);
CREATE INDEX documents_lineage ON documents (supersedes_id);

CREATE TABLE links (
    comparison_id TEXT NOT NULL REFERENCES comparisons,
    document_id TEXT NOT NULL REFERENCES documents,
    role TEXT NOT NULL CHECK (role IN ('report', 'notice', 'context')),
    PRIMARY KEY (comparison_id, document_id)
);
CREATE INDEX links_for_document ON links (document_id, comparison_id);

-- Keep reported percentages independent from counts so an audit can flag differences.
-- Risk differences are in percentage points. All intervals are 95%.
CREATE TABLE results (
    id TEXT NOT NULL PRIMARY KEY,
    comparison_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    locator TEXT NOT NULL,
    cutoff TEXT,
    treatment_n INTEGER NOT NULL CHECK (treatment_n > 0),
    control_n INTEGER NOT NULL CHECK (control_n > 0),
    randomized_treatment_n INTEGER CHECK (randomized_treatment_n >= treatment_n),
    randomized_control_n INTEGER CHECK (randomized_control_n >= control_n),
    treatment_events INTEGER CHECK (treatment_events BETWEEN 0 AND treatment_n),
    control_events INTEGER CHECK (control_events BETWEEN 0 AND control_n),
    treatment_pct REAL CHECK (treatment_pct BETWEEN 0 AND 100),
    control_pct REAL CHECK (control_pct BETWEEN 0 AND 100),
    measure TEXT NOT NULL CHECK (measure IN (
        'hazard_ratio', 'rate_ratio', 'odds_ratio', 'risk_ratio', 'risk_difference', 'none'
    )),
    estimate REAL,
    low REAL,
    high REAL,
    interval TEXT CHECK (interval IN ('confidence', 'credible')),
    notes TEXT NOT NULL,
    FOREIGN KEY (comparison_id, document_id) REFERENCES links,
    CHECK ((randomized_treatment_n IS NULL) = (randomized_control_n IS NULL)),
    CHECK ((treatment_events IS NULL) = (control_events IS NULL)),
    CHECK ((treatment_pct IS NULL) = (control_pct IS NULL)),
    CHECK ((measure = 'none') = (estimate IS NULL)),
    CHECK ((interval IS NULL) = (low IS NULL) AND (low IS NULL) = (high IS NULL)),
    CHECK (interval IS NULL OR (estimate IS NOT NULL AND estimate BETWEEN low AND high)),
    CHECK (CASE WHEN measure = 'risk_difference'
        THEN estimate BETWEEN -100 AND 100 AND low >= -100 AND high <= 100
        ELSE estimate >= 0 AND low >= 0 END)
);
CREATE INDEX results_by_source ON results (comparison_id, document_id);

-- Curated reference labels are separate from observed engine findings.
CREATE TABLE cases (
    id TEXT NOT NULL PRIMARY KEY,
    comparison_id TEXT NOT NULL REFERENCES comparisons,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    explanation TEXT NOT NULL,
    rule TEXT NOT NULL CHECK (rule IN (
        'CORRECTION', 'FOLLOW_UP', 'DENOMINATOR', 'ELIGIBILITY', 'RETRACTION'
    )),
    expected TEXT NOT NULL,
    UNIQUE (id, comparison_id)
);
CREATE INDEX cases_by_rule ON cases (rule, comparison_id);

CREATE TABLE case_evidence (
    case_id TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    comparison_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    locator TEXT NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (case_id, position),
    FOREIGN KEY (case_id, comparison_id) REFERENCES cases (id, comparison_id),
    FOREIGN KEY (comparison_id, document_id) REFERENCES links
);

-- Reserved for real acquisitions and executions. No snapshot is implied by a URL.
CREATE TABLE source_snapshots (
    id TEXT NOT NULL PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    accessed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    access TEXT NOT NULL CHECK (access IN ('open', 'restricted', 'licensed')),
    UNIQUE (id, document_id)
);
CREATE INDEX snapshots_by_document ON source_snapshots (document_id, accessed_at);

CREATE TABLE audit_runs (
    id TEXT NOT NULL PRIMARY KEY,
    engine TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    ruleset_version TEXT NOT NULL,
    input_sha256 TEXT NOT NULL CHECK (length(input_sha256) = 64),
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE findings (
    id TEXT NOT NULL PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES audit_runs,
    comparison_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    snapshot_id TEXT,
    locator TEXT NOT NULL,
    rule TEXT NOT NULL,
    observed TEXT NOT NULL,
    explanation TEXT NOT NULL,
    FOREIGN KEY (comparison_id, document_id) REFERENCES links,
    FOREIGN KEY (snapshot_id, document_id) REFERENCES source_snapshots (id, document_id)
);
CREATE INDEX findings_for_run ON findings (run_id, comparison_id);

CREATE TABLE reviewer_decisions (
    id TEXT NOT NULL PRIMARY KEY,
    finding_id TEXT NOT NULL REFERENCES findings,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('confirm', 'dismiss', 'defer')),
    rationale TEXT NOT NULL CHECK (length(trim(rationale)) > 0),
    decided_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    supersedes_id TEXT,
    UNIQUE (id, finding_id),
    FOREIGN KEY (supersedes_id, finding_id) REFERENCES reviewer_decisions (id, finding_id),
    CHECK (id <> supersedes_id)
);
CREATE INDEX decisions_for_finding ON reviewer_decisions (finding_id, decided_at);
