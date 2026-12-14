CREATE TABLE IF NOT EXISTS sentinel_login_events (
    id bigserial PRIMARY KEY,
    source text NOT NULL,
    event_key text NOT NULL,
    account text NOT NULL,
    payload jsonb NOT NULL,
    archived_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, event_key)
);
CREATE INDEX IF NOT EXISTS login_source_idx ON sentinel_login_events(source,id DESC);
CREATE INDEX IF NOT EXISTS login_account_idx ON sentinel_login_events(account,id DESC);

CREATE TABLE IF NOT EXISTS sentinel_incidents (
    source text NOT NULL,
    incident_id text NOT NULL,
    latest timestamp without time zone NOT NULL,
    priority text NOT NULL CHECK (priority IN ('high', 'medium')),
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz,
    PRIMARY KEY (source, incident_id)
);
CREATE INDEX IF NOT EXISTS sentinel_incidents_latest
    ON sentinel_incidents (latest DESC, source, incident_id);
CREATE INDEX IF NOT EXISTS sentinel_incidents_priority
    ON sentinel_incidents (priority, latest DESC, source, incident_id);

CREATE TABLE IF NOT EXISTS sentinel_case_events (
    source text NOT NULL,
    incident_id text NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor text NOT NULL CHECK (length(actor) BETWEEN 1 AND 80),
    status text NOT NULL CHECK (status IN ('Open', 'Investigating', 'Resolved', 'Closed')),
    assignee text NOT NULL CHECK (length(assignee) <= 80),
    note text NOT NULL CHECK (length(note) <= 4000),
    PRIMARY KEY (source, incident_id, revision),
    FOREIGN KEY (source, incident_id) REFERENCES sentinel_incidents(source, incident_id)
);

CREATE TABLE IF NOT EXISTS sentinel_reports (
    source text NOT NULL,
    incident_id text NOT NULL,
    fingerprint text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    facts jsonb NOT NULL,
    analysis jsonb,
    model text,
    requested_by text,
    analyzed_at timestamptz,
    PRIMARY KEY (source, incident_id, fingerprint),
    FOREIGN KEY (source, incident_id) REFERENCES sentinel_incidents(source, incident_id)
);
ALTER TABLE sentinel_incidents ADD COLUMN IF NOT EXISTS report_key text;
ALTER TABLE sentinel_incidents ADD COLUMN IF NOT EXISTS remediation jsonb;
ALTER TABLE sentinel_case_events ADD COLUMN IF NOT EXISTS remediation jsonb;
CREATE INDEX IF NOT EXISTS sentinel_pending_review
    ON sentinel_incidents (latest DESC, source, incident_id)
    WHERE remediation->>'state' = 'Pending';

CREATE TABLE IF NOT EXISTS sentinel_rules (
    id text PRIMARY KEY,
    policy jsonb NOT NULL
);
