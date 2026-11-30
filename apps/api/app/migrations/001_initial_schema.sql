CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS households (
    household_id TEXT PRIMARY KEY,
    persona TEXT NOT NULL,
    bank_provider TEXT NOT NULL,
    goal_name TEXT NOT NULL,
    goal_target_amount DOUBLE PRECISION NOT NULL,
    goal_target_date DATE NOT NULL,
    risk_score INTEGER NOT NULL,
    risk_bucket TEXT NOT NULL,
    cash_buffer_months DOUBLE PRECISION NOT NULL,
    risk_narrative TEXT NOT NULL,
    cash DOUBLE PRECISION NOT NULL,
    quotes_json JSONB NOT NULL,
    snapshot_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
    household_id TEXT NOT NULL REFERENCES households(household_id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    shares DOUBLE PRECISION NOT NULL,
    avg_cost DOUBLE PRECISION NOT NULL,
    target_weight DOUBLE PRECISION NOT NULL,
    sector TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (household_id, symbol)
);

CREATE TABLE IF NOT EXISTS activity_feed_entries (
    entry_id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(household_id) ON DELETE CASCADE,
    sequence_no INTEGER NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS onboarding_sessions (
    session_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    session_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_connections (
    connection_id TEXT PRIMARY KEY,
    household_id TEXT REFERENCES households(household_id) ON DELETE SET NULL,
    provider_name TEXT NOT NULL,
    status TEXT NOT NULL,
    external_item_id TEXT,
    metadata_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS market_quote_snapshots (
    batch_id TEXT PRIMARY KEY,
    household_id TEXT REFERENCES households(household_id) ON DELETE SET NULL,
    provider_name TEXT NOT NULL,
    requested_state TEXT NOT NULL,
    effective_state TEXT NOT NULL,
    market_clock_policy TEXT NOT NULL,
    scenario_name TEXT,
    quotes_json JSONB NOT NULL,
    validation_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS rebalance_runs (
    rebalance_id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(household_id) ON DELETE CASCADE,
    mode TEXT NOT NULL,
    market_clock_policy TEXT NOT NULL,
    scenario_name TEXT,
    idempotency_key TEXT,
    preview_json JSONB NOT NULL,
    decision_json JSONB NOT NULL,
    report_json JSONB,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS rebalance_orders (
    rebalance_id TEXT NOT NULL REFERENCES rebalance_runs(rebalance_id) ON DELETE CASCADE,
    sequence_no INTEGER NOT NULL,
    order_json JSONB NOT NULL,
    PRIMARY KEY (rebalance_id, sequence_no)
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    household_id TEXT REFERENCES households(household_id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS scheduler_job_runs (
    run_id TEXT PRIMARY KEY,
    job_name TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS scenario_activations (
    activation_id TEXT PRIMARY KEY,
    household_id TEXT REFERENCES households(household_id) ON DELETE SET NULL,
    scenario_name TEXT NOT NULL,
    payload_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS rebalance_runs_household_idempotency_idx
ON rebalance_runs (household_id, idempotency_key)
WHERE idempotency_key IS NOT NULL;
