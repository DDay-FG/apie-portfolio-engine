from __future__ import annotations

import json
from pathlib import Path
from threading import Lock
from typing import Protocol
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from app.domain.models import (
    AuditEvent,
    JobRun,
    OnboardingSession,
    PortfolioSnapshot,
    QuoteBatch,
    RebalanceRun,
    ScenarioActivation,
)


class Repository(Protocol):
    def upsert_household(
        self, snapshot: PortfolioSnapshot, *, bank_provider: str = "demo"
    ) -> PortfolioSnapshot: ...

    def get_household(self, household_id: str) -> PortfolioSnapshot: ...

    def list_households(self) -> list[PortfolioSnapshot]: ...

    def save_rebalance_run(self, run: RebalanceRun) -> RebalanceRun: ...

    def list_rebalance_runs(self, household_id: str) -> list[RebalanceRun]: ...

    def save_audit_event(self, event: AuditEvent) -> AuditEvent: ...

    def list_audit_events(self, household_id: str) -> list[AuditEvent]: ...

    def save_onboarding_session(self, session: OnboardingSession) -> OnboardingSession: ...

    def get_onboarding_session(self, session_id: str) -> OnboardingSession: ...

    def save_quote_batch(self, batch: QuoteBatch) -> QuoteBatch: ...

    def list_quote_batches(self, household_id: str | None) -> list[QuoteBatch]: ...

    def save_job_run(self, run: JobRun) -> JobRun: ...

    def list_job_runs(self) -> list[JobRun]: ...

    def save_scenario_activation(
        self, activation: ScenarioActivation
    ) -> ScenarioActivation: ...

    def list_scenario_activations(
        self, household_id: str | None
    ) -> list[ScenarioActivation]: ...

    def reset_demo_state(self) -> None: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._lock = Lock()
        self._households: dict[str, PortfolioSnapshot] = {}
        self._rebalance_runs: dict[str, list[RebalanceRun]] = {}
        self._audit_events: dict[str, list[AuditEvent]] = {}
        self._onboarding_sessions: dict[str, OnboardingSession] = {}
        self._quote_batches: dict[str, list[QuoteBatch]] = {}
        self._job_runs: list[JobRun] = []
        self._scenario_activations: dict[str, list[ScenarioActivation]] = {}

    def upsert_household(
        self, snapshot: PortfolioSnapshot, *, bank_provider: str = "demo"
    ) -> PortfolioSnapshot:
        del bank_provider
        with self._lock:
            self._households[snapshot.household_id] = snapshot
            return snapshot

    def get_household(self, household_id: str) -> PortfolioSnapshot:
        return self._households[household_id]

    def list_households(self) -> list[PortfolioSnapshot]:
        return list(self._households.values())

    def save_rebalance_run(self, run: RebalanceRun) -> RebalanceRun:
        with self._lock:
            self._rebalance_runs.setdefault(run.household_id, []).append(run)
            return run

    def list_rebalance_runs(self, household_id: str) -> list[RebalanceRun]:
        return list(reversed(self._rebalance_runs.get(household_id, [])))

    def save_audit_event(self, event: AuditEvent) -> AuditEvent:
        key = event.household_id or "__system__"
        with self._lock:
            self._audit_events.setdefault(key, []).append(event)
            return event

    def list_audit_events(self, household_id: str) -> list[AuditEvent]:
        return list(reversed(self._audit_events.get(household_id, [])))

    def save_onboarding_session(self, session: OnboardingSession) -> OnboardingSession:
        with self._lock:
            self._onboarding_sessions[session.session_id] = session
            return session

    def get_onboarding_session(self, session_id: str) -> OnboardingSession:
        return self._onboarding_sessions[session_id]

    def save_quote_batch(self, batch: QuoteBatch) -> QuoteBatch:
        key = batch.household_id or "__system__"
        with self._lock:
            self._quote_batches.setdefault(key, []).append(batch)
            return batch

    def list_quote_batches(self, household_id: str | None) -> list[QuoteBatch]:
        return list(reversed(self._quote_batches.get(household_id or "__system__", [])))

    def save_job_run(self, run: JobRun) -> JobRun:
        with self._lock:
            self._job_runs.append(run)
            return run

    def list_job_runs(self) -> list[JobRun]:
        return list(reversed(self._job_runs))

    def save_scenario_activation(
        self, activation: ScenarioActivation
    ) -> ScenarioActivation:
        key = activation.household_id or "__system__"
        with self._lock:
            self._scenario_activations.setdefault(key, []).append(activation)
            return activation

    def list_scenario_activations(
        self, household_id: str | None
    ) -> list[ScenarioActivation]:
        return list(reversed(self._scenario_activations.get(household_id or "__system__", [])))

    def reset_demo_state(self) -> None:
        with self._lock:
            self._households.clear()
            self._rebalance_runs.clear()
            self._audit_events.clear()
            self._onboarding_sessions.clear()
            self._quote_batches.clear()
            self._job_runs.clear()
            self._scenario_activations.clear()

    # Backward-compatible aliases for the current API layer.
    def save(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot:
        return self.upsert_household(snapshot, bank_provider=snapshot.bank_provider)

    def get(self, household_id: str) -> PortfolioSnapshot:
        return self.get_household(household_id)


DemoRepository = InMemoryRepository


class PostgresRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.migrations_path = Path(__file__).resolve().parents[1] / "migrations"
        self._schema_lock = Lock()
        self._schema_ready = False

    def upsert_household(
        self, snapshot: PortfolioSnapshot, *, bank_provider: str = "demo"
    ) -> PortfolioSnapshot:
        self._ensure_schema()
        snapshot_payload = snapshot.to_dict()
        quotes_payload = snapshot_payload["quotes"]
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO households (
                    household_id,
                    persona,
                    bank_provider,
                    goal_name,
                    goal_target_amount,
                    goal_target_date,
                    risk_score,
                    risk_bucket,
                    cash_buffer_months,
                    risk_narrative,
                    cash,
                    quotes_json,
                    snapshot_json,
                    created_at,
                    updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s
                )
                ON CONFLICT (household_id) DO UPDATE SET
                    persona = EXCLUDED.persona,
                    bank_provider = EXCLUDED.bank_provider,
                    goal_name = EXCLUDED.goal_name,
                    goal_target_amount = EXCLUDED.goal_target_amount,
                    goal_target_date = EXCLUDED.goal_target_date,
                    risk_score = EXCLUDED.risk_score,
                    risk_bucket = EXCLUDED.risk_bucket,
                    cash_buffer_months = EXCLUDED.cash_buffer_months,
                    risk_narrative = EXCLUDED.risk_narrative,
                    cash = EXCLUDED.cash,
                    quotes_json = EXCLUDED.quotes_json,
                    snapshot_json = EXCLUDED.snapshot_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    snapshot.household_id,
                    snapshot.persona,
                    bank_provider,
                    snapshot.goal.name,
                    snapshot.goal.target_amount,
                    snapshot.goal.target_date,
                    snapshot.risk_profile.score,
                    snapshot.risk_profile.bucket,
                    snapshot.risk_profile.cash_buffer_months,
                    snapshot.risk_profile.narrative,
                    snapshot.cash,
                    json.dumps(quotes_payload),
                    json.dumps(snapshot_payload),
                    snapshot.updated_at,
                    snapshot.updated_at,
                ),
            )
            cur.execute("DELETE FROM positions WHERE household_id = %s", (snapshot.household_id,))
            for holding in snapshot.holdings:
                cur.execute(
                    """
                    INSERT INTO positions (
                        household_id,
                        symbol,
                        shares,
                        avg_cost,
                        target_weight,
                        sector,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        snapshot.household_id,
                        holding.symbol,
                        holding.shares,
                        holding.avg_cost,
                        holding.target_weight,
                        holding.sector,
                        snapshot.updated_at,
                    ),
                )
            cur.execute(
                "DELETE FROM activity_feed_entries WHERE household_id = %s",
                (snapshot.household_id,),
            )
            for index, message in enumerate(snapshot.feed):
                cur.execute(
                    """
                    INSERT INTO activity_feed_entries (
                        entry_id,
                        household_id,
                        sequence_no,
                        message,
                        created_at
                    ) VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        f"{snapshot.household_id}-{index}",
                        snapshot.household_id,
                        index,
                        message,
                        snapshot.updated_at,
                    ),
                )
            conn.commit()
        return snapshot

    def get_household(self, household_id: str) -> PortfolioSnapshot:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT snapshot_json FROM households WHERE household_id = %s",
                (household_id,),
            )
            row = cur.fetchone()
        if row is None:
            raise KeyError(household_id)
        return PortfolioSnapshot.from_dict(self._load_json(row["snapshot_json"]))

    def list_households(self) -> list[PortfolioSnapshot]:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT snapshot_json FROM households ORDER BY updated_at DESC, household_id ASC"
            )
            rows = cur.fetchall()
        return [
            PortfolioSnapshot.from_dict(self._load_json(row["snapshot_json"]))
            for row in rows
        ]

    def save_rebalance_run(self, run: RebalanceRun) -> RebalanceRun:
        self._ensure_schema()
        payload = run.to_dict()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO rebalance_runs (
                    rebalance_id,
                    household_id,
                    mode,
                    market_clock_policy,
                    scenario_name,
                    idempotency_key,
                    preview_json,
                    decision_json,
                    report_json,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (rebalance_id) DO UPDATE SET
                    mode = EXCLUDED.mode,
                    market_clock_policy = EXCLUDED.market_clock_policy,
                    scenario_name = EXCLUDED.scenario_name,
                    idempotency_key = EXCLUDED.idempotency_key,
                    preview_json = EXCLUDED.preview_json,
                    decision_json = EXCLUDED.decision_json,
                    report_json = EXCLUDED.report_json,
                    created_at = EXCLUDED.created_at
                """,
                (
                    run.rebalance_id,
                    run.household_id,
                    run.mode,
                    run.market_clock_policy,
                    run.scenario_name,
                    run.idempotency_key,
                    json.dumps(payload["preview"]),
                    json.dumps(payload["decision"]),
                    json.dumps(payload["report"]) if payload["report"] is not None else None,
                    run.created_at,
                ),
            )
            cur.execute(
                "DELETE FROM rebalance_orders WHERE rebalance_id = %s",
                (run.rebalance_id,),
            )
            for index, order in enumerate(run.preview.orders):
                cur.execute(
                    """
                    INSERT INTO rebalance_orders (
                        rebalance_id,
                        sequence_no,
                        order_json
                    ) VALUES (%s, %s, %s::jsonb)
                    """,
                    (
                        run.rebalance_id,
                        index,
                        json.dumps(
                            {
                                "symbol": order.symbol,
                                "action": order.action,
                                "shares": order.shares,
                                "price": order.price,
                                "notional": order.notional,
                                "reason": order.reason,
                            }
                        ),
                    ),
                )
            conn.commit()
        return run

    def list_rebalance_runs(self, household_id: str) -> list[RebalanceRun]:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    rebalance_id,
                    household_id,
                    mode,
                    market_clock_policy,
                    scenario_name,
                    idempotency_key,
                    preview_json,
                    decision_json,
                    report_json,
                    created_at
                FROM rebalance_runs
                WHERE household_id = %s
                ORDER BY created_at DESC, rebalance_id DESC
                """,
                (household_id,),
            )
            rows = cur.fetchall()
        result: list[RebalanceRun] = []
        for row in rows:
            payload = {
                "rebalance_id": row["rebalance_id"],
                "household_id": row["household_id"],
                "mode": row["mode"],
                "market_clock_policy": row["market_clock_policy"],
                "scenario_name": row["scenario_name"],
                "idempotency_key": row["idempotency_key"],
                "preview": self._load_json(row["preview_json"]),
                "decision": self._load_json(row["decision_json"]),
                "report": self._load_json(row["report_json"]),
                "created_at": row["created_at"].isoformat(),
            }
            result.append(RebalanceRun.from_dict(payload))
        return result

    def save_audit_event(self, event: AuditEvent) -> AuditEvent:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_events (
                    event_id,
                    household_id,
                    event_type,
                    payload_json,
                    created_at
                ) VALUES (%s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (event_id) DO UPDATE SET
                    household_id = EXCLUDED.household_id,
                    event_type = EXCLUDED.event_type,
                    payload_json = EXCLUDED.payload_json,
                    created_at = EXCLUDED.created_at
                """,
                (
                    event.event_id,
                    event.household_id,
                    event.event_type,
                    json.dumps(event.payload),
                    event.created_at,
                ),
            )
            conn.commit()
        return event

    def list_audit_events(self, household_id: str) -> list[AuditEvent]:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT event_id, household_id, event_type, payload_json, created_at
                FROM audit_events
                WHERE household_id = %s
                ORDER BY created_at DESC, event_id DESC
                """,
                (household_id,),
            )
            rows = cur.fetchall()
        return [
            AuditEvent.from_dict(
                {
                    "event_id": row["event_id"],
                    "household_id": row["household_id"],
                    "event_type": row["event_type"],
                    "payload": self._load_json(row["payload_json"]),
                    "created_at": row["created_at"].isoformat(),
                }
            )
            for row in rows
        ]

    def save_onboarding_session(self, session: OnboardingSession) -> OnboardingSession:
        self._ensure_schema()
        payload = session.to_dict()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO onboarding_sessions (
                    session_id,
                    status,
                    provider_name,
                    session_json,
                    created_at,
                    updated_at
                ) VALUES (%s, %s, %s, %s::jsonb, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    provider_name = EXCLUDED.provider_name,
                    session_json = EXCLUDED.session_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    session.session_id,
                    session.status,
                    session.provider_name,
                    json.dumps(payload),
                    session.created_at,
                    session.updated_at,
                ),
            )
            conn.commit()
        return session

    def get_onboarding_session(self, session_id: str) -> OnboardingSession:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT session_json FROM onboarding_sessions WHERE session_id = %s",
                (session_id,),
            )
            row = cur.fetchone()
        if row is None:
            raise KeyError(session_id)
        return OnboardingSession.from_dict(self._load_json(row["session_json"]))

    def save_quote_batch(self, batch: QuoteBatch) -> QuoteBatch:
        self._ensure_schema()
        payload = batch.to_dict()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO market_quote_snapshots (
                    batch_id,
                    household_id,
                    provider_name,
                    requested_state,
                    effective_state,
                    market_clock_policy,
                    scenario_name,
                    quotes_json,
                    validation_json,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
                ON CONFLICT (batch_id) DO UPDATE SET
                    household_id = EXCLUDED.household_id,
                    provider_name = EXCLUDED.provider_name,
                    requested_state = EXCLUDED.requested_state,
                    effective_state = EXCLUDED.effective_state,
                    market_clock_policy = EXCLUDED.market_clock_policy,
                    scenario_name = EXCLUDED.scenario_name,
                    quotes_json = EXCLUDED.quotes_json,
                    validation_json = EXCLUDED.validation_json,
                    created_at = EXCLUDED.created_at
                """,
                (
                    batch.batch_id,
                    batch.household_id,
                    batch.provider_name,
                    batch.requested_state,
                    batch.effective_state,
                    batch.market_clock_policy,
                    batch.scenario_name,
                    json.dumps(payload["quotes"]),
                    json.dumps(payload["validation"]),
                    batch.created_at,
                ),
            )
            conn.commit()
        return batch

    def list_quote_batches(self, household_id: str | None) -> list[QuoteBatch]:
        self._ensure_schema()
        query = """
            SELECT
                batch_id,
                household_id,
                provider_name,
                requested_state,
                effective_state,
                market_clock_policy,
                scenario_name,
                quotes_json,
                validation_json,
                created_at
            FROM market_quote_snapshots
        """
        params: tuple[object, ...]
        if household_id is None:
            query += " WHERE household_id IS NULL"
            params = ()
        else:
            query += " WHERE household_id = %s"
            params = (household_id,)
        query += " ORDER BY created_at DESC, batch_id DESC"
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [
            QuoteBatch.from_dict(
                {
                    "batch_id": row["batch_id"],
                    "household_id": row["household_id"],
                    "provider_name": row["provider_name"],
                    "requested_state": row["requested_state"],
                    "effective_state": row["effective_state"],
                    "market_clock_policy": row["market_clock_policy"],
                    "scenario_name": row["scenario_name"],
                    "quotes": self._load_json(row["quotes_json"]),
                    "validation": self._load_json(row["validation_json"]),
                    "created_at": row["created_at"].isoformat(),
                }
            )
            for row in rows
        ]

    def save_job_run(self, run: JobRun) -> JobRun:
        self._ensure_schema()
        payload = run.to_dict()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scheduler_job_runs (
                    run_id,
                    job_name,
                    status,
                    payload_json,
                    started_at,
                    finished_at
                ) VALUES (%s, %s, %s, %s::jsonb, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    job_name = EXCLUDED.job_name,
                    status = EXCLUDED.status,
                    payload_json = EXCLUDED.payload_json,
                    started_at = EXCLUDED.started_at,
                    finished_at = EXCLUDED.finished_at
                """,
                (
                    run.run_id,
                    run.job_name,
                    run.status,
                    json.dumps(payload["payload"]),
                    run.started_at,
                    run.finished_at,
                ),
            )
            conn.commit()
        return run

    def list_job_runs(self) -> list[JobRun]:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT run_id, job_name, status, payload_json, started_at, finished_at
                FROM scheduler_job_runs
                ORDER BY started_at DESC, run_id DESC
                """
            )
            rows = cur.fetchall()
        return [
            JobRun.from_dict(
                {
                    "run_id": row["run_id"],
                    "job_name": row["job_name"],
                    "status": row["status"],
                    "payload": self._load_json(row["payload_json"]),
                    "started_at": row["started_at"].isoformat(),
                    "finished_at": (
                        row["finished_at"].isoformat()
                        if row["finished_at"] is not None
                        else None
                    ),
                }
            )
            for row in rows
        ]

    def save_scenario_activation(
        self, activation: ScenarioActivation
    ) -> ScenarioActivation:
        self._ensure_schema()
        payload = activation.to_dict()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scenario_activations (
                    activation_id,
                    household_id,
                    scenario_name,
                    payload_json,
                    created_at
                ) VALUES (%s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (activation_id) DO UPDATE SET
                    household_id = EXCLUDED.household_id,
                    scenario_name = EXCLUDED.scenario_name,
                    payload_json = EXCLUDED.payload_json,
                    created_at = EXCLUDED.created_at
                """,
                (
                    activation.activation_id,
                    activation.household_id,
                    activation.scenario_name,
                    json.dumps(payload["payload"]),
                    activation.created_at,
                ),
            )
            conn.commit()
        return activation

    def list_scenario_activations(
        self, household_id: str | None
    ) -> list[ScenarioActivation]:
        self._ensure_schema()
        query = """
            SELECT activation_id, household_id, scenario_name, payload_json, created_at
            FROM scenario_activations
        """
        params: tuple[object, ...]
        if household_id is None:
            query += " WHERE household_id IS NULL"
            params = ()
        else:
            query += " WHERE household_id = %s"
            params = (household_id,)
        query += " ORDER BY created_at DESC, activation_id DESC"
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [
            ScenarioActivation.from_dict(
                {
                    "activation_id": row["activation_id"],
                    "household_id": row["household_id"],
                    "scenario_name": row["scenario_name"],
                    "payload": self._load_json(row["payload_json"]),
                    "created_at": row["created_at"].isoformat(),
                }
            )
            for row in rows
        ]

    def reset_demo_state(self) -> None:
        self._ensure_schema()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                TRUNCATE TABLE
                    activity_feed_entries,
                    positions,
                    rebalance_orders,
                    rebalance_runs,
                    audit_events,
                    scenario_activations,
                    market_quote_snapshots,
                    onboarding_sessions,
                    provider_connections,
                    scheduler_job_runs,
                    households
                RESTART IDENTITY CASCADE
                """
            )
            conn.commit()

    def save(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot:
        return self.upsert_household(snapshot, bank_provider=snapshot.bank_provider)

    def get(self, household_id: str) -> PortfolioSnapshot:
        return self.get_household(household_id)

    def _connect(self):
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                cur.execute("SELECT version FROM schema_migrations")
                applied = {row["version"] for row in cur.fetchall()}
                for path in sorted(self.migrations_path.glob("*.sql")):
                    if path.name in applied:
                        continue
                    cur.execute(path.read_text())
                    cur.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s)",
                        (path.name,),
                    )
                conn.commit()
            self._schema_ready = True

    @staticmethod
    def _load_json(value):
        if value is None:
            return None
        if isinstance(value, str):
            return json.loads(value)
        return value
