# APIE Portfolio Engine

APIE (Adaptive Portfolio Intelligence Engine) is a deterministic portfolio construction and rebalancing engine with a Rust order compiler, a FastAPI backend, a ClickHouse analytics sidecar schema, and a Next.js workspace. It turns household cash-flow profiles and goal mandates into audited, tax-aware rebalance previews and paper executions without requiring external API keys in default mode.

## Problem Solved

Automated portfolio tools often hide risk scoring, order rounding, spread guards, and wash-sale checks behind opaque background jobs. APIE keeps every stage inspectable from intake through trade execution. Each rebalance preview records quote freshness, bid-ask spread checks, optimizer lane metadata, tax-loss harvest candidates, blocking reasons, and an append-only audit trail before any holdings change.

## Architecture

```mermaid
flowchart LR
    Web["Next.js UI (apps/web)"] -->|"Same-origin /api/* proxy"| API["FastAPI Service (apps/api)"]
    API --> Risk["Cash-Flow Risk Profiler"]
    API --> Opt["Level-0 Risk-Parity Compiler (Rust + Python Parity)"]
    API --> Tax["Tax-Lot & Wash-Sale Engine"]
    API --> Comp["Compliance & Market-Clock Guards"]
    Opt --> RustBin["crates/optimizer (apie_order_compiler)"]
    API --> Repo["Repository (In-Memory or PostgreSQL)"]
    API -.->|"Fail-open HTTP sink"| CH["ClickHouse Sidecar (001_sidecar.sql)"]
    CH --> Views["Refreshing Materialized Views (Reliability, Cashflow, TLH, Priority)"]
```

## Key Engineering Tradeoffs

Rust Level-0 order compiler with deterministic Python fallback: order compilation lives in `crates/optimizer` (`apie_order_compiler`, reading JSON on stdin and writing JSON on stdout) with an exact Python mirror (`PythonLevel0Optimizer`). Cross-runtime parity tests in `apps/api/tests/test_optimizer_service.py` assert identical orders, share rounding, drift scores, and residual cash across both implementations. Higher optimizer levels (`level1_black_litterman`, `level2_hrp`, `level3_cvar`) are accepted in configuration, preserved in response metadata, and transparently pinned to `level0_risk_parity` with `deterministic_level0_fallback` recorded on every preview.

Liquidity-aware drift widening and spread holds: each ETF starts with a 1.5% drift tolerance band. When live or scenario bid-ask spread reaches at least 2x the security's baseline spread (`ETF_QUOTE_METADATA`), the compiler automatically widens the drift band to 3.0% to suppress noisy turnover. Spreads above 1.0% append `illiquid_market` to blocked reasons and hold execution.

Residual cash sweep into `SHV`: fractional-share rounding can leave positive cash residue after sell and buy legs settle. Whenever residual cash reaches at least $1.00 and an `SHV` quote is available, the compiler sweeps the remainder into `SHV` floored to four decimal places to limit idle cash drag.

Tax-lot harvesting and 30-day wash-sale tracking: `evaluate_tax_harvest_candidates` inspects open lots against current quotes using a $250 minimum loss and 5% minimum drawdown threshold. Eligible lots map across seven primary-to-proxy ETF pairs (`VTI -> ITOT`, `QQQ -> VUG`, `VXUS -> IXUS`, `BND -> AGG`, `TIP -> SCHP`, `SHV -> SGOV`, `VNQ -> SCHH`). Candidates are explicitly blocked with recorded reasons when the account is non-taxable, a 30-day wash-sale window is active, the symbol appears in held-away accounts, or the symbol is already rebalancing. Executing an approved harvest marks the lot harvested, opens a replacement lot, and opens a 30-day wash-sale window.

Quote-integrity, market-clock, and fail-open analytics boundaries: `apply_quote_integrity_guard` compares each incoming quote batch against the household's prior persisted batch and holds execution on single-batch moves of 7.5% or more. Under `MARKET_CLOCK_POLICY=strict`, stale quotes and after-hours live sessions block execution; `presentation` mode permits explicit paper overrides while keeping stale telemetry intact. ClickHouse analytics ingestion (`apps/api/app/analytics/clickhouse/ddl/001_sidecar.sql`) runs fail-open so analytics downtime never blocks core portfolio reads or rebalances.

## Repository Layout

| Path | Role |
| :--- | :--- |
| `crates/optimizer` | Rust Level-0 risk-parity order compiler library and `apie_order_compiler` CLI binary |
| `apps/api` | FastAPI backend, risk profiler, tax-lot/wash-sale engine, compliance guards, Postgres migrations, ClickHouse DDL, and 12 `unittest` modules |
| `apps/web` | Next.js 16 + React 19 UI with landing narrative, 3-step onboarding intake, operating dashboard, and same-origin `/api/*` proxy |
| `scripts` | Deterministic ASGI smoke (`demo_smoke.py`), live HTTP stack smoke (`http_smoke.py`), ClickHouse bootstrap, and FMP check |
| `docker` / `compose.yaml` | Multi-stage non-root container build and optional PostgreSQL + ClickHouse + app stack |

## Quickstart

Prerequisites: Rust (`cargo`), Python 3.14+ with `uv`, and Node.js 20.9+ with `npm`. Default mode uses in-memory storage and deterministic local quotes with zero external API keys.

### 1. Run all local verification suites

```bash
# Rust optimizer crate tests
cargo test --manifest-path crates/optimizer/Cargo.toml

# Install Python API dependencies and run all 12 test modules (includes Rust/Python parity)
make api-install
make test-api

# Run end-to-end deterministic ASGI smoke (onboarding, preview, hold scenario, execute, audit)
make demo-smoke

# Install web dependencies, lint, and verify production Next.js build
make web-install
make test-web
```

### 2. Run API and Web locally

Start the backend in one terminal:

```bash
make api-dev
```

Start the frontend in a second terminal:

```bash
make web-dev
```

Open `http://127.0.0.1:3000` for the overview, `http://127.0.0.1:3000/onboarding` for multi-step intake, and `http://127.0.0.1:3000/dashboard` for rebalance previews, tax-loss harvest inspection, scenario drills, and audit history. The Next.js route handler at `apps/web/app/api/[...path]/route.js` proxies same-origin `/api/*` calls to `INTERNAL_API_BASE_URL` (`http://127.0.0.1:8000` by default).

### 3. Run the full Docker Compose stack (PostgreSQL + ClickHouse + App)

```bash
make compose-up
make stack-smoke
make compose-down
```

### Optional Live Providers

Copy `.env.example` to `.secrets/.env` or export environment variables directly to enable optional integrations:

- `OPTIMIZER_BACKEND=rust` switches order compilation from the Python mirror to `crates/optimizer`.
- `MARKET_PROVIDER=fmp` with `FMP_API_KEY` enables live Financial Modeling Prep batch quotes over official HTTPS FMP hosts.
- `PLAID_CLIENT_ID` and `PLAID_SECRET` enable the Plaid Sandbox multi-step bank onboarding path.
- `ANALYTICS_BACKEND=clickhouse` with `CLICKHOUSE_URL` enables ClickHouse DDL bootstrap and materialized-view serving routes (`/api/analytics/*`).

## Data Policy

Default mode (`MARKET_PROVIDER=demo`, `DATABASE_BACKEND=memory`) runs offline with zero credentials. It uses real public US-listed ETF ticker symbols (`VTI`, `QQQ`, `VXUS`, `BND`, `TIP`, `SHV`, `VNQ`, and tax-loss proxy symbols `ITOT`, `VUG`, `IXUS`, `AGG`, `SCHP`, `SGOV`, `SCHH`) paired with clearly labeled illustrative reference prices (`DEMO_PRICES`), baseline spreads (`ETF_QUOTE_METADATA`), and illustrative household archetypes (`stable_saver`, `volatile_freelancer`, `high_earner`) calibrated for repeatable engineering tests and local demonstration.

Illustrative prices and household inputs serve as deterministic test calibrations and do not represent live market quotes or real account records. When `MARKET_PROVIDER=fmp` is configured with user-supplied credentials, the backend fetches live quotes from Financial Modeling Prep and enforces strict staleness and market-session checks without relabeling stale prices as fresh. All private client records, brokerage exports, and licensed vendor data dumps stay excluded.

## What Is Intentionally Withheld

The public carve-out contains the core portfolio engine, Rust compiler, tax-lot and wash-sale logic, ClickHouse sidecar schema, and web workspace. Four categories stay private:

- Production orchestration, deployment pipelines, and private environment configuration
- Proprietary brokerage custody, order-routing, and real-money execution integrations
- Higher-order proprietary optimization engines beyond the deterministic Level-0 risk-parity compiler
- Live client state, real household holdings, bank transaction histories, and internal operational logs

## Non-Advisory Notice

APIE Portfolio Engine is an engineering demonstration only. Nothing in the source code, allocation rules, risk scores, tax-loss harvesting heuristics, wash-sale logic, or user interface constitutes investment advice, tax advice, legal advice, or a recommendation to buy or sell any security. Consult qualified financial and tax professionals before making investment or tax decisions.
