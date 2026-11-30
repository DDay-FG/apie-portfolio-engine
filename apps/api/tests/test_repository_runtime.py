from __future__ import annotations

import unittest
from datetime import UTC, datetime
from datetime import date

from app.services.compliance import ComplianceService
from app.services.portfolio import PortfolioService


class RepositoryRuntimeTests(unittest.TestCase):
    def test_create_repository_defaults_to_in_memory(self) -> None:
        from app.runtime import AppSettings, create_repository
        from app.services.repository import InMemoryRepository

        repository = create_repository(AppSettings())

        self.assertIsInstance(repository, InMemoryRepository)

    def test_create_repository_requires_database_url_for_postgres(self) -> None:
        from app.runtime import AppSettings, create_repository

        with self.assertRaisesRegex(RuntimeError, "DATABASE_URL"):
            create_repository(AppSettings(database_backend="postgres", database_url=None))

    def test_create_repository_returns_postgres_repository_when_configured(self) -> None:
        from app.runtime import AppSettings, create_repository
        from app.services.repository import PostgresRepository

        repository = create_repository(
            AppSettings(
                database_backend="postgres",
                database_url="postgresql://demo:demo@localhost:5432/apie",
            )
        )

        self.assertIsInstance(repository, PostgresRepository)

    def test_create_analytics_sink_defaults_to_noop(self) -> None:
        from app.runtime import AppSettings, create_analytics_sink
        from app.services.analytics_sink import NoopAnalyticsSink

        sink = create_analytics_sink(AppSettings())

        self.assertIsInstance(sink, NoopAnalyticsSink)

    def test_create_analytics_sink_requires_clickhouse_url_when_enabled(self) -> None:
        from app.runtime import AppSettings, create_analytics_sink

        with self.assertRaisesRegex(RuntimeError, "CLICKHOUSE_URL"):
            create_analytics_sink(AppSettings(analytics_backend="clickhouse"))

    def test_create_analytics_sink_returns_clickhouse_sink_when_configured(self) -> None:
        from app.runtime import AppSettings, create_analytics_sink
        from app.services.analytics_sink import ClickHouseAnalyticsSink

        sink = create_analytics_sink(
            AppSettings(
                analytics_backend="clickhouse",
                clickhouse_url="http://clickhouse:8123",
                clickhouse_database="apie",
                clickhouse_user="demo",
                clickhouse_password="secret",
            )
        )

        self.assertIsInstance(sink, ClickHouseAnalyticsSink)

    def test_create_analytics_query_service_defaults_to_noop(self) -> None:
        from app.runtime import AppSettings, create_analytics_query_service
        from app.services.analytics_queries import NoopAnalyticsQueryService

        query_service = create_analytics_query_service(AppSettings())

        self.assertIsInstance(query_service, NoopAnalyticsQueryService)

    def test_create_analytics_query_service_requires_clickhouse_url_when_enabled(
        self,
    ) -> None:
        from app.runtime import AppSettings, create_analytics_query_service

        with self.assertRaisesRegex(RuntimeError, "CLICKHOUSE_URL"):
            create_analytics_query_service(AppSettings(analytics_backend="clickhouse"))

    def test_create_analytics_query_service_returns_clickhouse_reader_when_configured(
        self,
    ) -> None:
        from app.runtime import AppSettings, create_analytics_query_service
        from app.services.analytics_queries import ClickHouseAnalyticsQueryService

        query_service = create_analytics_query_service(
            AppSettings(
                analytics_backend="clickhouse",
                clickhouse_url="http://clickhouse:8123",
                clickhouse_database="apie",
                clickhouse_user="demo",
                clickhouse_password="secret",
            )
        )

        self.assertIsInstance(query_service, ClickHouseAnalyticsQueryService)

    def test_create_optimizer_defaults_to_python(self) -> None:
        from app.runtime import AppSettings, create_optimizer
        from app.services.optimizer import PythonLevel0Optimizer

        optimizer = create_optimizer(AppSettings())

        self.assertIsInstance(optimizer, PythonLevel0Optimizer)

    def test_create_optimizer_returns_rust_when_configured(self) -> None:
        from app.runtime import AppSettings, create_optimizer
        from app.services.optimizer import RustLevel0Optimizer

        optimizer = create_optimizer(AppSettings(optimizer_backend="rust"))

        self.assertIsInstance(optimizer, RustLevel0Optimizer)

    def test_create_optimizer_preserves_requested_higher_level_with_level0_fallback(self) -> None:
        from app.runtime import AppSettings, create_optimizer

        optimizer = create_optimizer(AppSettings(optimizer_target_level="level2_hrp"))
        snapshot = PortfolioService().seed_portfolio("stable_saver")
        result = optimizer.compile_orders(
            current_value=snapshot.total_value,
            holdings=snapshot.holdings,
            quotes=snapshot.quotes,
        )

        self.assertEqual(result["optimizer_requested_level"], "level2_hrp")
        self.assertEqual(result["optimizer_level"], "level0_risk_parity")
        self.assertEqual(
            result["optimizer_fallback_reason"],
            "deterministic_level0_fallback",
        )

    def test_in_memory_repository_tracks_household_rebalances_and_audit(self) -> None:
        from app.domain.models import AuditEvent, RebalanceRun
        from app.services.repository import InMemoryRepository

        portfolio_service = PortfolioService()
        compliance_service = ComplianceService()
        snapshot = portfolio_service.seed_portfolio("stable_saver")
        preview = portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="fresh",
        )
        decision = compliance_service.evaluate(preview)

        repository = InMemoryRepository()
        repository.upsert_household(snapshot, bank_provider="demo")
        repository.save_rebalance_run(
            RebalanceRun(
                rebalance_id="rebalance-1",
                household_id=snapshot.household_id,
                mode="preview",
                market_clock_policy="strict",
                scenario_name=None,
                idempotency_key=None,
                preview=preview,
                decision=decision,
                report=None,
                created_at=datetime.now(UTC),
            )
        )
        repository.save_audit_event(
            AuditEvent(
                event_id="audit-1",
                household_id=snapshot.household_id,
                event_type="preview_evaluated",
                payload={"approved": decision.approved},
                created_at=datetime.now(UTC),
            )
        )

        loaded = repository.get_household(snapshot.household_id)

        self.assertEqual(loaded.household_id, snapshot.household_id)
        self.assertEqual(
            repository.list_rebalance_runs(snapshot.household_id)[0].rebalance_id,
            "rebalance-1",
        )
        self.assertEqual(
            repository.list_audit_events(snapshot.household_id)[0].event_id,
            "audit-1",
        )

    def test_in_memory_repository_tracks_onboarding_sessions(self) -> None:
        from app.domain.models import Goal, OnboardingSession
        from app.services.repository import InMemoryRepository

        repository = InMemoryRepository()
        session = OnboardingSession(
            session_id="session-1",
            persona="stable_saver",
            provider_name="demo",
            status="goal_captured",
            goal=Goal(
                name="Retirement",
                target_amount=1_800_000,
                target_date=date(2055, 6, 1),
            ),
            connection=None,
            connected_profile=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

        repository.save_onboarding_session(session)
        loaded = repository.get_onboarding_session("session-1")

        self.assertEqual(loaded.session_id, "session-1")
        self.assertEqual(loaded.goal.name, "Retirement")

    def test_in_memory_repository_tracks_quote_batches(self) -> None:
        from app.domain.models import QuoteBatch
        from app.services.repository import InMemoryRepository

        snapshot = PortfolioService().seed_portfolio("stable_saver")
        repository = InMemoryRepository()
        repository.save_quote_batch(
            QuoteBatch(
                batch_id="quote-1",
                household_id=snapshot.household_id,
                provider_name="demo",
                requested_state="stale",
                effective_state="stale",
                market_clock_policy="strict",
                scenario_name=None,
                quotes=snapshot.quotes,
                validation={"source": "unit-test"},
                created_at=datetime.now(UTC),
            )
        )

        self.assertEqual(
            repository.list_quote_batches(snapshot.household_id)[0].batch_id,
            "quote-1",
        )

    def test_in_memory_repository_tracks_job_runs_and_scenario_activations(self) -> None:
        from app.domain.models import JobRun, ScenarioActivation
        from app.services.repository import InMemoryRepository

        repository = InMemoryRepository()
        repository.save_job_run(
            JobRun(
                run_id="job-1",
                job_name="market_sync",
                status="completed",
                payload={"households_seen": 1},
                started_at=datetime.now(UTC),
                finished_at=datetime.now(UTC),
            )
        )
        repository.save_scenario_activation(
            ScenarioActivation(
                activation_id="scenario-1",
                household_id="household-1",
                scenario_name="market_shock",
                payload={"source": "unit-test"},
                created_at=datetime.now(UTC),
            )
        )

        self.assertEqual(repository.list_job_runs()[0].run_id, "job-1")
        self.assertEqual(
            repository.list_scenario_activations("household-1")[0].activation_id,
            "scenario-1",
        )

    def test_in_memory_repository_demo_reset_clears_persisted_state(self) -> None:
        from app.domain.models import JobRun
        from app.services.repository import InMemoryRepository

        snapshot = PortfolioService().seed_portfolio("stable_saver")
        repository = InMemoryRepository()
        repository.save(snapshot)
        repository.save_job_run(
            JobRun(
                run_id="job-1",
                job_name="demo_reset",
                status="completed",
                payload={"seeded_household_id": snapshot.household_id},
                started_at=datetime.now(UTC),
                finished_at=datetime.now(UTC),
            )
        )

        repository.reset_demo_state()

        self.assertEqual(repository.list_households(), [])
        self.assertEqual(repository.list_job_runs(), [])


if __name__ == "__main__":
    unittest.main()
