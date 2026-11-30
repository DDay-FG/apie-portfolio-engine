CREATE DATABASE IF NOT EXISTS {{CLICKHOUSE_DATABASE}};

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.ref_symbol_catalog (
    as_of DateTime64(3, 'UTC'),
    symbol LowCardinality(String),
    asset_class LowCardinality(String) DEFAULT '',
    sector LowCardinality(String) DEFAULT '',
    replacement_symbol LowCardinality(String) DEFAULT '',
    is_primary Bool DEFAULT 1
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (symbol);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.state_household_profile_current (
    as_of DateTime64(3, 'UTC'),
    household_id String,
    persona LowCardinality(String) DEFAULT '',
    bank_provider LowCardinality(String),
    goal_name LowCardinality(String) DEFAULT '',
    risk_bucket LowCardinality(String),
    total_value Decimal(18, 2),
    cash Decimal(18, 2),
    cash_buffer_months Decimal(9, 2),
    held_away_symbols Array(String),
    tax_lot_count UInt16,
    open_wash_window_count UInt16
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (household_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.state_tax_lot_current (
    version_ts DateTime64(3, 'UTC'),
    household_id String,
    lot_id String,
    account_id String,
    account_tax_status LowCardinality(String),
    symbol LowCardinality(String),
    shares Decimal(18, 6),
    cost_basis Decimal(18, 4),
    opened_date Date,
    status LowCardinality(String),
    realized_gain_loss Decimal(18, 2),
    unrealized_gain_loss Decimal(18, 2),
    last_mark_price Decimal(18, 4),
    INDEX idx_symbol symbol TYPE bloom_filter GRANULARITY 4,
    INDEX idx_status status TYPE set(32) GRANULARITY 1
)
ENGINE = ReplacingMergeTree(version_ts)
ORDER BY (household_id, lot_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.state_wash_sale_window_current (
    version_ts DateTime64(3, 'UTC'),
    household_id String,
    window_id String,
    sell_symbol LowCardinality(String),
    replacement_symbol LowCardinality(String),
    opened_date Date,
    expires_date Date,
    reason LowCardinality(String)
)
ENGINE = ReplacingMergeTree(version_ts)
ORDER BY (expires_date, household_id, window_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.state_bank_transaction_current (
    version_ts DateTime64(3, 'UTC'),
    household_id String,
    item_id String DEFAULT '',
    account_id String,
    account_type LowCardinality(String) DEFAULT '',
    account_subtype LowCardinality(String) DEFAULT '',
    transaction_id String,
    posted_date Date,
    authorized_date Date DEFAULT toDate(0),
    pending Bool DEFAULT 0,
    direction Enum8('inflow' = 1, 'outflow' = 2),
    amount Decimal(18, 2),
    iso_currency FixedString(3) DEFAULT 'USD',
    merchant_name String DEFAULT '',
    merchant_id String DEFAULT '',
    primary_category LowCardinality(String) DEFAULT '',
    detailed_category LowCardinality(String) DEFAULT '',
    payment_channel LowCardinality(String) DEFAULT '',
    raw_json JSON
)
ENGINE = ReplacingMergeTree(version_ts)
PARTITION BY toStartOfMonth(posted_date)
ORDER BY (household_id, posted_date, transaction_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.raw_market_quote_events (
    fetched_at DateTime64(3, 'UTC'),
    provider_name LowCardinality(String),
    market_clock_policy LowCardinality(String),
    quote_state_requested LowCardinality(String),
    quote_state_effective LowCardinality(String),
    batch_key String,
    household_id String DEFAULT '',
    symbol LowCardinality(String),
    sector LowCardinality(String),
    price Decimal(18, 4),
    spread_bps UInt16,
    quality_flag LowCardinality(String),
    is_stale Bool,
    source_latency_ms UInt32
)
ENGINE = MergeTree()
PARTITION BY toStartOfMonth(fetched_at)
ORDER BY (provider_name, symbol, fetched_at, batch_key);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.raw_rebalance_run_events (
    created_at DateTime64(3, 'UTC'),
    household_id String,
    rebalance_id String,
    event_kind Enum8('preview' = 1, 'execute' = 2),
    market_provider LowCardinality(String),
    bank_provider LowCardinality(String),
    market_clock_policy LowCardinality(String),
    scenario_name LowCardinality(String) DEFAULT '',
    quote_state LowCardinality(String),
    decision_approved Bool,
    hold_reason LowCardinality(String) DEFAULT '',
    risk_bucket LowCardinality(String),
    optimizer_level LowCardinality(String),
    optimizer_requested_level LowCardinality(String),
    optimizer_fallback_reason LowCardinality(String) DEFAULT '',
    drift_score Float64,
    current_value Decimal(18, 2),
    target_value Decimal(18, 2),
    order_count UInt16,
    leftover_cash Decimal(18, 2),
    harvest_candidate_count UInt16,
    harvestable_loss_amount Decimal(18, 2),
    payload_json JSON
)
ENGINE = MergeTree()
PARTITION BY toStartOfMonth(created_at)
ORDER BY (household_id, created_at, rebalance_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.raw_rebalance_order_events (
    created_at DateTime64(3, 'UTC'),
    household_id String,
    rebalance_id String,
    sequence_no UInt16,
    symbol LowCardinality(String),
    action Enum8('buy' = 1, 'sell' = 2),
    shares Decimal(18, 6),
    price Decimal(18, 4),
    notional Decimal(18, 2),
    reason LowCardinality(String)
)
ENGINE = MergeTree()
PARTITION BY toStartOfMonth(created_at)
ORDER BY (symbol, created_at, household_id, rebalance_id, sequence_no);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.raw_tlh_candidate_events (
    created_at DateTime64(3, 'UTC'),
    candidate_date Date,
    household_id String,
    rebalance_id String,
    lot_id String,
    account_id String,
    account_tax_status LowCardinality(String),
    sell_symbol LowCardinality(String),
    replacement_symbol LowCardinality(String),
    shares Decimal(18, 6),
    loss_amount Decimal(18, 2),
    loss_pct_bps UInt32,
    replacement_shares Decimal(18, 6),
    replacement_notional Decimal(18, 2),
    blocked_reason LowCardinality(String) DEFAULT '',
    narrative String DEFAULT ''
)
ENGINE = MergeTree()
PARTITION BY toStartOfMonth(created_at)
ORDER BY (candidate_date, sell_symbol, blocked_reason, household_id, lot_id, rebalance_id);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.agg_market_quality_hourly (
    provider_name LowCardinality(String),
    symbol LowCardinality(String),
    hour DateTime,
    samples AggregateFunction(count),
    stale_samples AggregateFunction(sum, UInt64),
    delayed_samples AggregateFunction(sum, UInt64),
    cached_samples AggregateFunction(sum, UInt64),
    latency_ms_avg AggregateFunction(avg, UInt32)
)
ENGINE = AggregatingMergeTree()
ORDER BY (provider_name, symbol, hour);

CREATE MATERIALIZED VIEW IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.mv_market_quality_hourly
TO {{CLICKHOUSE_DATABASE}}.agg_market_quality_hourly
AS
SELECT
    provider_name,
    symbol,
    toStartOfHour(fetched_at) AS hour,
    countState() AS samples,
    sumState(toUInt64(quality_flag = 'stale')) AS stale_samples,
    sumState(toUInt64(quality_flag = 'delayed')) AS delayed_samples,
    sumState(toUInt64(quality_flag = 'cached')) AS cached_samples,
    avgState(source_latency_ms) AS latency_ms_avg
FROM {{CLICKHOUSE_DATABASE}}.raw_market_quote_events
GROUP BY provider_name, symbol, hour;

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.serving_market_reliability_current (
    as_of DateTime64(3, 'UTC'),
    provider_name LowCardinality(String),
    symbol LowCardinality(String),
    sample_count UInt64,
    stale_rate Float64,
    delayed_rate Float64,
    cached_rate Float64,
    avg_latency_ms Float64,
    reliability_score Float64
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (provider_name, symbol);

CREATE MATERIALIZED VIEW IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.mv_serving_market_reliability_current
REFRESH EVERY 1 MINUTE
TO {{CLICKHOUSE_DATABASE}}.serving_market_reliability_current
AS
SELECT
    now64(3) AS as_of,
    provider_name,
    symbol,
    sample_count,
    if(sample_count = 0, 0., stale_count / sample_count) AS stale_rate,
    if(sample_count = 0, 0., delayed_count / sample_count) AS delayed_rate,
    if(sample_count = 0, 0., cached_count / sample_count) AS cached_rate,
    avg_latency_ms,
    greatest(
        0.,
        round(
            100.
            - (if(sample_count = 0, 0., stale_count / sample_count) * 100.)
            - (if(sample_count = 0, 0., cached_count / sample_count) * 75.)
            - (if(sample_count = 0, 0., delayed_count / sample_count) * 40.)
            - least(avg_latency_ms / 1000., 30.),
            2
        )
    ) AS reliability_score
FROM (
    SELECT
        provider_name,
        symbol,
        countMerge(samples) AS sample_count,
        toFloat64(sumMerge(stale_samples)) AS stale_count,
        toFloat64(sumMerge(delayed_samples)) AS delayed_count,
        toFloat64(sumMerge(cached_samples)) AS cached_count,
        avgMerge(latency_ms_avg) AS avg_latency_ms
    FROM {{CLICKHOUSE_DATABASE}}.agg_market_quality_hourly
    WHERE hour >= now() - INTERVAL 1 DAY
    GROUP BY provider_name, symbol
);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.serving_cashflow_regime_current (
    as_of DateTime64(3, 'UTC'),
    household_id String,
    inflow_30d Float64,
    outflow_30d Float64,
    inflow_baseline_30d Float64,
    outflow_baseline_30d Float64,
    income_delta_pct Float64,
    spending_delta_pct Float64,
    linked_transaction_count UInt32,
    last_transaction_date Date
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (household_id);

CREATE MATERIALIZED VIEW IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.mv_serving_cashflow_regime_current
REFRESH EVERY 1 MINUTE
TO {{CLICKHOUSE_DATABASE}}.serving_cashflow_regime_current
AS
SELECT
    now64(3) AS as_of,
    household_id,
    inflow_30d,
    outflow_30d,
    inflow_baseline_30d,
    outflow_baseline_30d,
    if(
        inflow_baseline_30d = 0,
        0.,
        round((inflow_30d - inflow_baseline_30d) / inflow_baseline_30d, 4)
    ) AS income_delta_pct,
    if(
        outflow_baseline_30d = 0,
        0.,
        round((outflow_30d - outflow_baseline_30d) / outflow_baseline_30d, 4)
    ) AS spending_delta_pct,
    linked_transaction_count,
    last_transaction_date
FROM (
    SELECT
        household_id,
        round(
            sumIf(
                toFloat64(amount),
                direction = 'inflow'
                AND pending = 0
                AND posted_date >= today() - 30
            ),
            2
        ) AS inflow_30d,
        round(
            sumIf(
                toFloat64(amount),
                direction = 'outflow'
                AND pending = 0
                AND posted_date >= today() - 30
            ),
            2
        ) AS outflow_30d,
        round(
            sumIf(
                toFloat64(amount),
                direction = 'inflow'
                AND pending = 0
                AND posted_date >= today() - 180
                AND posted_date < today() - 30
            ) / 5.,
            2
        ) AS inflow_baseline_30d,
        round(
            sumIf(
                toFloat64(amount),
                direction = 'outflow'
                AND pending = 0
                AND posted_date >= today() - 180
                AND posted_date < today() - 30
            ) / 5.,
            2
        ) AS outflow_baseline_30d,
        toUInt32(uniqExact(transaction_id)) AS linked_transaction_count,
        max(posted_date) AS last_transaction_date
    FROM {{CLICKHOUSE_DATABASE}}.state_bank_transaction_current
    GROUP BY household_id
);

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.serving_household_tlh_summary_current (
    as_of DateTime64(3, 'UTC'),
    household_id String,
    latest_rebalance_id String,
    candidate_count UInt32,
    harvestable_candidate_count UInt32,
    blocked_candidate_count UInt32,
    harvestable_loss_amount Float64,
    top_loss_symbol LowCardinality(String),
    top_replacement_symbol LowCardinality(String),
    near_expiry_wash_count UInt32
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (household_id);

CREATE MATERIALIZED VIEW IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.mv_serving_household_tlh_summary_current
REFRESH EVERY 1 MINUTE
TO {{CLICKHOUSE_DATABASE}}.serving_household_tlh_summary_current
AS
SELECT
    now64(3) AS as_of,
    households.household_id AS household_id,
    ifNull(latest.rebalance_id, '') AS latest_rebalance_id,
    toUInt32(ifNull(candidates.candidate_count, 0)) AS candidate_count,
    toUInt32(ifNull(candidates.harvestable_candidate_count, 0)) AS harvestable_candidate_count,
    toUInt32(ifNull(candidates.blocked_candidate_count, 0)) AS blocked_candidate_count,
    ifNull(candidates.harvestable_loss_amount, 0.) AS harvestable_loss_amount,
    ifNull(candidates.top_loss_symbol, '') AS top_loss_symbol,
    ifNull(candidates.top_replacement_symbol, '') AS top_replacement_symbol,
    toUInt32(ifNull(wash.near_expiry_wash_count, 0)) AS near_expiry_wash_count
FROM (
    SELECT household_id
    FROM {{CLICKHOUSE_DATABASE}}.state_household_profile_current
    GROUP BY household_id
) AS households
LEFT JOIN (
    SELECT
        household_id,
        argMax(rebalance_id, created_at) AS rebalance_id
    FROM {{CLICKHOUSE_DATABASE}}.raw_rebalance_run_events
    WHERE event_kind = 'preview'
    GROUP BY household_id
) AS latest
    ON latest.household_id = households.household_id
LEFT JOIN (
    SELECT
        household_id,
        rebalance_id,
        count() AS candidate_count,
        countIf(blocked_reason = '') AS harvestable_candidate_count,
        countIf(blocked_reason != '') AS blocked_candidate_count,
        round(sumIf(toFloat64(loss_amount), blocked_reason = ''), 2) AS harvestable_loss_amount,
        argMax(sell_symbol, toFloat64(loss_amount)) AS top_loss_symbol,
        argMax(replacement_symbol, toFloat64(loss_amount)) AS top_replacement_symbol
    FROM {{CLICKHOUSE_DATABASE}}.raw_tlh_candidate_events
    GROUP BY household_id, rebalance_id
) AS candidates
    ON candidates.household_id = latest.household_id
    AND candidates.rebalance_id = latest.rebalance_id
LEFT JOIN (
    SELECT
        household_id,
        count() AS near_expiry_wash_count
    FROM (
        SELECT
            household_id,
            window_id,
            argMax(expires_date, version_ts) AS expires_date
        FROM {{CLICKHOUSE_DATABASE}}.state_wash_sale_window_current
        GROUP BY household_id, window_id
    )
    WHERE expires_date BETWEEN today() AND today() + 7
    GROUP BY household_id
) AS wash
    ON wash.household_id = households.household_id;

CREATE TABLE IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.serving_rebalance_priority_current (
    as_of DateTime64(3, 'UTC'),
    household_id String,
    risk_bucket LowCardinality(String),
    total_value Float64,
    latest_rebalance_id String,
    latest_drift_score Float64,
    latest_hold_reason LowCardinality(String),
    harvestable_loss_amount Float64,
    harvestable_candidate_count UInt32,
    near_expiry_wash_count UInt32,
    income_delta_pct Float64,
    spending_delta_pct Float64,
    quote_reliability_score Float64,
    priority_score Float64,
    priority_reason LowCardinality(String)
)
ENGINE = ReplacingMergeTree(as_of)
ORDER BY (household_id);

CREATE MATERIALIZED VIEW IF NOT EXISTS {{CLICKHOUSE_DATABASE}}.mv_serving_rebalance_priority_current
REFRESH EVERY 2 MINUTE
TO {{CLICKHOUSE_DATABASE}}.serving_rebalance_priority_current
AS
SELECT
    now64(3) AS as_of,
    households.household_id AS household_id,
    households.risk_bucket,
    households.total_value,
    ifNull(latest.latest_rebalance_id, '') AS latest_rebalance_id,
    ifNull(latest.latest_drift_score, 0.) AS latest_drift_score,
    ifNull(latest.latest_hold_reason, '') AS latest_hold_reason,
    ifNull(tlh.harvestable_loss_amount, 0.) AS harvestable_loss_amount,
    toUInt32(ifNull(tlh.harvestable_candidate_count, 0)) AS harvestable_candidate_count,
    toUInt32(ifNull(tlh.near_expiry_wash_count, 0)) AS near_expiry_wash_count,
    ifNull(cashflow.income_delta_pct, 0.) AS income_delta_pct,
    ifNull(cashflow.spending_delta_pct, 0.) AS spending_delta_pct,
    ifNull(market.quote_reliability_score, 0.) AS quote_reliability_score,
    round(
        greatest(
            0.,
            least(
                100.,
                (ifNull(latest.latest_drift_score, 0.) * 1000.)
                + least(ifNull(tlh.harvestable_loss_amount, 0.) / 100., 40.)
                + (abs(ifNull(cashflow.spending_delta_pct, 0.)) * 20.)
                + (abs(ifNull(cashflow.income_delta_pct, 0.)) * 15.)
                + if(ifNull(tlh.near_expiry_wash_count, 0) > 0, 10., 0.)
                - ((100. - ifNull(market.quote_reliability_score, 0.)) * 0.5)
            )
        ),
        2
    ) AS priority_score,
    multiIf(
        ifNull(tlh.harvestable_loss_amount, 0.) > 0., 'tax_harvest_opportunity',
        ifNull(latest.latest_drift_score, 0.) >= 0.02, 'portfolio_drift',
        abs(ifNull(cashflow.spending_delta_pct, 0.)) >= 0.2, 'spending_regime_shift',
        abs(ifNull(cashflow.income_delta_pct, 0.)) >= 0.2, 'income_regime_shift',
        ifNull(latest.latest_hold_reason, '') != '', ifNull(latest.latest_hold_reason, ''),
        'monitor'
    ) AS priority_reason
FROM (
    SELECT
        household_id,
        argMax(risk_bucket, as_of) AS risk_bucket,
        toFloat64(argMax(total_value, as_of)) AS total_value
    FROM {{CLICKHOUSE_DATABASE}}.state_household_profile_current
    GROUP BY household_id
) AS households
LEFT JOIN (
    SELECT
        household_id,
        argMax(rebalance_id, created_at) AS latest_rebalance_id,
        argMax(drift_score, created_at) AS latest_drift_score,
        argMax(hold_reason, created_at) AS latest_hold_reason
    FROM {{CLICKHOUSE_DATABASE}}.raw_rebalance_run_events
    WHERE event_kind = 'preview'
    GROUP BY household_id
) AS latest
    ON latest.household_id = households.household_id
LEFT JOIN {{CLICKHOUSE_DATABASE}}.serving_household_tlh_summary_current AS tlh
    ON tlh.household_id = households.household_id
LEFT JOIN {{CLICKHOUSE_DATABASE}}.serving_cashflow_regime_current AS cashflow
    ON cashflow.household_id = households.household_id
CROSS JOIN (
    SELECT ifNull(avg(reliability_score), 0.) AS quote_reliability_score
    FROM {{CLICKHOUSE_DATABASE}}.serving_market_reliability_current
) AS market;
