CREATE TABLE iam_accounts (
    subject_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username varchar(128) UNIQUE NOT NULL,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role = 'administrator')
);
