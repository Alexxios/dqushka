CREATE TABLE iam_sessions (
    token_hash bytea PRIMARY KEY CHECK (octet_length(token_hash) = 32),
    subject_id uuid NOT NULL REFERENCES iam_accounts,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);

CREATE TABLE iam_login_failures (
    failure_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username varchar(128) NOT NULL,
    address inet NOT NULL,
    failed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON iam_login_failures (username, failed_at);
CREATE INDEX ON iam_login_failures (address, failed_at);
CREATE INDEX ON iam_login_failures (failed_at);
