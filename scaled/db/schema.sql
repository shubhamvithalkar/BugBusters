CREATE TABLE customers (id text PRIMARY KEY, name text, email text, phone text, dob date, city text, pincode text, address text, signup_at date, last_active date);
CREATE TABLE orders (id text PRIMARY KEY, customer_id text, item text, amount int, status text, created_at date, delivery_address text, delivery_phone text);
CREATE TABLE tickets (id text PRIMARY KEY, customer_id text, subject text, message text, created_at date, status text);
CREATE TABLE marketing_list (customer_id text, name text, phone text, email text, added_at date);
CREATE TABLE consent_events (customer_id text, purpose text, state text, ts timestamp);
CREATE TABLE access_log (ts timestamp, actor text, endpoint text, rows int);
CREATE INDEX ON orders (customer_id); CREATE INDEX ON tickets (customer_id);
CREATE INDEX ON marketing_list (customer_id); CREATE INDEX ON consent_events (customer_id, ts);
-- Consent log: one row per change, each locked to the one before by a hash (same idea as the single-server build)
CREATE TABLE ledger (seq bigserial PRIMARY KEY, ts timestamptz DEFAULT now(), kind text, subject text, detail jsonb, prev_hash text, hash text);
CREATE TABLE erasure_requests (id text PRIMARY KEY, customer_id text, status text, requested_at timestamptz DEFAULT now(), done_at timestamptz, handled_by text, details jsonb);
