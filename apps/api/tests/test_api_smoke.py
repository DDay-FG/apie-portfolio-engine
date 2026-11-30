from __future__ import annotations

import os
import unittest
from unittest.mock import patch

import httpx

os.environ.setdefault("MARKET_PROVIDER", "demo")
os.environ.setdefault("DATABASE_BACKEND", "memory")

from app import main as main_module
from app.domain.models import CashFlowSummary, ProviderConnection
from app.main import app
from app.providers.base import MarketProviderAuthError, MarketProviderUpstreamError
from app.providers.demo_market import DemoMarketProvider
from app.services.repository import InMemoryRepository


class StaleOnExecutionMarketProvider(DemoMarketProvider):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def get_quotes(self, quote_state: str = "fresh"):
        self.calls += 1
        quotes = super().get_quotes(quote_state=quote_state)
        if self.calls >= 3:
            for quote in quotes.values():
                quote.is_stale = True
                quote.quality_flag = "stale"
                quote.source_latency_ms = 9_500
        return quotes


class AuthFailureMarketProvider(DemoMarketProvider):
    def get_quotes(self, quote_state: str = "fresh"):
        raise MarketProviderAuthError("FMP credentials rejected")


class UpstreamFailureMarketProvider(DemoMarketProvider):
    def get_quotes(self, quote_state: str = "fresh"):
        raise MarketProviderUpstreamError("FMP upstream unavailable")


class RecordingBankProvider:
    provider_name = "recording"

    def list_options(self):
        return [
            {
                "key": "recording_path",
                "label": "Recording provider",
                "description": "Synthetic provider used to verify provider routing.",
            }
        ]

    def connect(self, *, persona: str | None = None, **kwargs):
        del kwargs
        return ProviderConnection(
            connection_id="recording-connection",
            provider_name=self.provider_name,
            status="connected",
            external_item_id="recording-item",
            metadata={"persona": persona or "none"},
            cash_flow_summary=CashFlowSummary(
                monthly_income=9_000,
                monthly_income_volatility=0.05,
                monthly_spending=4_500,
                monthly_spending_volatility=0.07,
                savings_rate=0.2,
                cash_buffer_months=4.0,
                narrative="Synthetic provider summary",
            ),
            created_at=main_module.datetime.now(main_module.UTC),
            updated_at=main_module.datetime.now(main_module.UTC),
        )


class RecordingPlaidProvider(RecordingBankProvider):
    provider_name = "plaid"

    def list_options(self):
        return [
            {
                "key": "plaid_sandbox",
                "label": "Plaid Sandbox",
                "description": "Synthetic Plaid path used for API smoke coverage.",
                "institution_id": "ins_109508",
            }
        ]


class RecordingRepository(InMemoryRepository):
    def __init__(self) -> None:
        super().__init__()
        self.household_bank_providers: dict[str, str] = {}

    def upsert_household(self, snapshot, *, bank_provider: str = "demo"):
        self.household_bank_providers[snapshot.household_id] = bank_provider
        return super().upsert_household(snapshot, bank_provider=bank_provider)


class ApiSmokeTests(unittest.IsolatedAsyncioTestCase):
    async def test_onboarding_to_execution_flow(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            health = await client.get("/health")
            personas = await client.get("/api/demo/personas")
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )

            household_id = started.json()["snapshot"]["household_id"]
            preview = await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "fresh"},
            )
            execute = await client.post(
                f"/api/rebalances/{household_id}/execute",
                json={"quote_state": "fresh"},
            )

            self.assertEqual(health.status_code, 200)
            self.assertEqual(len(personas.json()["personas"]), 3)
            self.assertEqual(preview.status_code, 200)
            self.assertIn("snapshot", preview.json())
            self.assertIn("quotes", preview.json()["snapshot"])
            self.assertEqual(
                preview.json()["preview"]["optimizer_level"],
                "level0_risk_parity",
            )
            self.assertIn("leftover_cash", preview.json()["preview"])
            self.assertEqual(execute.status_code, 200)
            self.assertTrue(execute.json()["report"]["executed"])

    async def test_evaluate_route_returns_updated_snapshot_for_stale_preview(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )

            household_id = started.json()["snapshot"]["household_id"]
            evaluate = await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "stale"},
            )

            payload = evaluate.json()
            self.assertEqual(evaluate.status_code, 200)
            self.assertEqual(payload["decision"]["hold_reason"], "stale_market_data")
            self.assertTrue(
                all(
                    quote["quality_flag"] == "stale"
                    for quote in payload["snapshot"]["quotes"].values()
                )
            )

    async def test_multi_step_onboarding_flow_creates_household(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            created = await client.post(
                "/api/onboarding/sessions",
                json={
                    "goal_name": "Retirement",
                    "goal_target_amount": 1_800_000,
                    "goal_target_date": "2055-06-01",
                    "provider_name": "demo",
                    "persona": "stable_saver",
                },
            )

            self.assertEqual(created.status_code, 200)
            session_id = created.json()["session"]["session_id"]

            connected = await client.post(
                f"/api/onboarding/sessions/{session_id}/connect-bank",
                json={"provider_name": "demo", "persona": "stable_saver"},
            )
            confirmed = await client.post(
                f"/api/onboarding/sessions/{session_id}/confirm"
            )

            self.assertEqual(connected.status_code, 200)
            self.assertEqual(confirmed.status_code, 200)
            self.assertIn("snapshot", confirmed.json())

    async def test_bank_provider_listing_returns_ui_ready_metadata(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            response = await client.get("/api/banks/providers")

        self.assertEqual(response.status_code, 200)
        providers = response.json()["providers"]
        demo_provider = next(
            provider
            for provider in providers
            if provider["provider_name"] == "demo"
        )
        self.assertIn("label", demo_provider)
        self.assertIn("description", demo_provider)
        self.assertIn("mode", demo_provider)
        self.assertTrue(demo_provider["label"])
        self.assertTrue(demo_provider["description"])
        self.assertEqual(demo_provider["mode"], "deterministic")

    async def test_connect_bank_defaults_to_session_provider_when_request_omits_provider_name(
        self,
    ) -> None:
        recording_provider = RecordingBankProvider()
        previous_provider = main_module.bank_providers.get(recording_provider.provider_name)
        main_module.bank_providers[recording_provider.provider_name] = recording_provider
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                created = await client.post(
                    "/api/onboarding/sessions",
                    json={
                        "goal_name": "Cash reserve",
                        "goal_target_amount": 250_000,
                        "goal_target_date": "2030-01-01",
                        "provider_name": recording_provider.provider_name,
                    },
                )
                self.assertEqual(created.status_code, 200)
                session_id = created.json()["session"]["session_id"]

                connected = await client.post(
                    f"/api/onboarding/sessions/{session_id}/connect-bank",
                    json={},
                )

            self.assertEqual(connected.status_code, 200)
            payload = connected.json()["session"]
            self.assertEqual(payload["provider_name"], recording_provider.provider_name)
            self.assertEqual(
                payload["connection"]["provider_name"],
                recording_provider.provider_name,
            )
        finally:
            if previous_provider is None:
                del main_module.bank_providers[recording_provider.provider_name]
            else:
                main_module.bank_providers[recording_provider.provider_name] = previous_provider

    async def test_plaid_session_confirmation_persists_household_with_session_provider(
        self,
    ) -> None:
        plaid_provider = RecordingPlaidProvider()
        previous_provider = main_module.bank_providers.get(plaid_provider.provider_name)
        original_repository = main_module.repository
        recording_repository = RecordingRepository()
        main_module.bank_providers[plaid_provider.provider_name] = plaid_provider
        main_module.repository = recording_repository
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                created = await client.post(
                    "/api/onboarding/sessions",
                    json={
                        "goal_name": "Tax-aware wealth plan",
                        "goal_target_amount": 900_000,
                        "goal_target_date": "2040-12-31",
                        "provider_name": plaid_provider.provider_name,
                    },
                )
                self.assertEqual(created.status_code, 200)
                session_id = created.json()["session"]["session_id"]

                connected = await client.post(
                    f"/api/onboarding/sessions/{session_id}/connect-bank",
                    json={},
                )
                confirmed = await client.post(
                    f"/api/onboarding/sessions/{session_id}/confirm"
                )

            self.assertEqual(connected.status_code, 200)
            self.assertEqual(confirmed.status_code, 200)
            household_id = confirmed.json()["snapshot"]["household_id"]
            self.assertEqual(
                recording_repository.household_bank_providers[household_id],
                plaid_provider.provider_name,
            )
        finally:
            main_module.repository = original_repository
            if previous_provider is None:
                del main_module.bank_providers[plaid_provider.provider_name]
            else:
                main_module.bank_providers[plaid_provider.provider_name] = previous_provider

    async def test_plaid_backed_household_keeps_provider_after_preview_save(self) -> None:
        plaid_provider = RecordingPlaidProvider()
        previous_provider = main_module.bank_providers.get(plaid_provider.provider_name)
        original_repository = main_module.repository
        recording_repository = RecordingRepository()
        main_module.bank_providers[plaid_provider.provider_name] = plaid_provider
        main_module.repository = recording_repository
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                created = await client.post(
                    "/api/onboarding/sessions",
                    json={
                        "goal_name": "Plaid preview household",
                        "goal_target_amount": 650_000,
                        "goal_target_date": "2038-06-30",
                        "provider_name": plaid_provider.provider_name,
                    },
                )
                session_id = created.json()["session"]["session_id"]
                await client.post(
                    f"/api/onboarding/sessions/{session_id}/connect-bank",
                    json={},
                )
                confirmed = await client.post(
                    f"/api/onboarding/sessions/{session_id}/confirm"
                )
                household_id = confirmed.json()["snapshot"]["household_id"]

                preview = await client.post(
                    f"/api/rebalances/{household_id}/evaluate",
                    json={"quote_state": "fresh"},
                )

            self.assertEqual(preview.status_code, 200)
            self.assertEqual(
                recording_repository.household_bank_providers[household_id],
                plaid_provider.provider_name,
            )
        finally:
            main_module.repository = original_repository
            if previous_provider is None:
                del main_module.bank_providers[plaid_provider.provider_name]
            else:
                main_module.bank_providers[plaid_provider.provider_name] = previous_provider

    async def test_rebalance_history_and_audit_routes_return_persisted_records(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]

            await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "fresh"},
            )
            await client.post(
                f"/api/rebalances/{household_id}/execute",
                json={"quote_state": "fresh"},
            )

            history = await client.get(f"/api/rebalances/{household_id}/history")
            audit = await client.get(f"/api/audit/{household_id}")

            self.assertEqual(history.status_code, 200)
            self.assertGreaterEqual(len(history.json()["runs"]), 2)
            self.assertEqual(audit.status_code, 200)
            self.assertGreaterEqual(len(audit.json()["events"]), 2)

    async def test_latest_quote_batch_route_returns_null_before_any_preview(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]

            quotes = await client.get(f"/api/portfolio/{household_id}/quotes/latest")

            self.assertEqual(quotes.status_code, 200)
            self.assertIsNone(quotes.json()["batch"])

    async def test_execute_route_allows_presentation_override_for_stale_quotes(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]

            execute = await client.post(
                f"/api/rebalances/{household_id}/execute",
                json={
                    "quote_state": "stale",
                    "market_clock_policy": "presentation",
                    "presentation_override": True,
                },
            )

            payload = execute.json()
            self.assertEqual(execute.status_code, 200)
            self.assertTrue(payload["report"]["executed"])
            self.assertEqual(payload["decision"]["hold_reason"], "presentation_override")
            self.assertTrue(
                all(
                    quote["quality_flag"] == "stale"
                    for quote in payload["report"]["after"]["quotes"].values()
                )
            )

    async def test_quote_integrity_circuit_breaker_holds_large_cross_batch_move(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]

            first_preview = await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "fresh"},
            )
            self.assertEqual(first_preview.status_code, 200)

            shocked_preview = await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "shock"},
            )
            payload = shocked_preview.json()

            self.assertEqual(shocked_preview.status_code, 200)
            self.assertFalse(payload["decision"]["approved"])
            self.assertEqual(payload["decision"]["hold_reason"], "quote_integrity_violation")

    async def test_named_scenarios_are_listed_and_can_block_rebalance(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            scenarios = await client.get("/api/scenarios")
            self.assertEqual(scenarios.status_code, 200)
            self.assertIn(
                "illiquid_spread_hold",
                [scenario["name"] for scenario in scenarios.json()["scenarios"]],
            )

            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]
            evaluate = await client.post(
                f"/api/rebalances/{household_id}/evaluate",
                json={"quote_state": "fresh", "scenario_name": "illiquid_spread_hold"},
            )

            self.assertEqual(evaluate.status_code, 200)
            self.assertEqual(evaluate.json()["decision"]["hold_reason"], "illiquid_market")

    async def test_scheduler_job_run_endpoint_persists_runs(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            run = await client.post("/api/admin/jobs/market_sync/run")
            runs = await client.get("/api/admin/jobs/runs")

            self.assertEqual(run.status_code, 200)
            self.assertEqual(run.json()["run"]["job_name"], "market_sync")
            self.assertEqual(runs.status_code, 200)
            self.assertGreaterEqual(len(runs.json()["runs"]), 1)

    async def test_demo_reset_job_clears_state_and_reseeds_single_household(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            run = await client.post("/api/admin/jobs/demo_reset/run")
            households = await client.get("/api/households")

            self.assertEqual(run.status_code, 200)
            self.assertEqual(run.json()["run"]["job_name"], "demo_reset")
            self.assertEqual(run.json()["run"]["payload"]["households_after_reset"], 1)
            self.assertEqual(households.status_code, 200)
            self.assertEqual(len(households.json()["households"]), 1)
            self.assertEqual(
                households.json()["households"][0]["household_id"],
                run.json()["run"]["payload"]["seeded_household_id"],
            )

    async def test_execute_route_is_idempotent_when_key_is_reused(self) -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            started = await client.post(
                "/api/onboarding/start",
                json={"persona": "stable_saver"},
            )
            household_id = started.json()["snapshot"]["household_id"]
            payload = {"quote_state": "fresh", "idempotency_key": "exec-1"}

            first = await client.post(
                f"/api/rebalances/{household_id}/execute",
                json=payload,
            )
            second = await client.post(
                f"/api/rebalances/{household_id}/execute",
                json=payload,
            )
            history = await client.get(f"/api/rebalances/{household_id}/history")

            execute_runs = [
                run for run in history.json()["runs"] if run["mode"] == "execute"
            ]

            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 200)
            self.assertEqual(
                first.json()["report"]["after"]["updated_at"],
                second.json()["report"]["after"]["updated_at"],
            )
            self.assertEqual(len(execute_runs), 1)

    async def test_live_fmp_mode_blocks_non_local_requests_without_operator_token(self) -> None:
        original_market_provider = main_module.settings.market_provider
        original_operator_token = main_module.settings.operator_token
        main_module.settings.market_provider = "fmp"
        main_module.settings.operator_token = None
        try:
            transport = httpx.ASGITransport(app=app, client=("203.0.113.10", 4100))
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                response = await client.get("/api/households")

            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["detail"], "Live mode is restricted to local or authenticated access.")
        finally:
            main_module.settings.market_provider = original_market_provider
            main_module.settings.operator_token = original_operator_token

    async def test_live_fmp_execute_holds_when_market_session_is_closed(self) -> None:
        original_market_provider = main_module.settings.market_provider
        main_module.settings.market_provider = "fmp"
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                started = await client.post(
                    "/api/onboarding/start",
                    json={"persona": "stable_saver"},
                )
                household_id = started.json()["snapshot"]["household_id"]

                with patch.object(main_module, "is_live_execution_window_open", return_value=False):
                    execute = await client.post(
                        f"/api/rebalances/{household_id}/execute",
                        json={"quote_state": "fresh"},
                    )

                payload = execute.json()
                self.assertEqual(execute.status_code, 200)
                self.assertFalse(payload["report"]["executed"])
                self.assertEqual(payload["decision"]["hold_reason"], "market_session_closed")
        finally:
            main_module.settings.market_provider = original_market_provider

    async def test_execute_route_returns_hold_when_execution_quotes_turn_stale(self) -> None:
        original_provider = main_module.portfolio_service.market_provider
        main_module.portfolio_service.market_provider = StaleOnExecutionMarketProvider()
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                started = await client.post(
                    "/api/onboarding/start",
                    json={"persona": "stable_saver"},
                )

                household_id = started.json()["snapshot"]["household_id"]
                execute = await client.post(
                    f"/api/rebalances/{household_id}/execute",
                    json={"quote_state": "fresh"},
                )

                self.assertEqual(execute.status_code, 200)
                self.assertFalse(execute.json()["report"]["executed"])
                self.assertFalse(execute.json()["decision"]["approved"])
                self.assertEqual(
                    execute.json()["decision"]["hold_reason"],
                    "stale_market_data",
                )
        finally:
            main_module.portfolio_service.market_provider = original_provider

    async def test_evaluate_route_returns_503_for_auth_provider_failures(self) -> None:
        original_provider = main_module.portfolio_service.market_provider
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                started = await client.post(
                    "/api/onboarding/start",
                    json={"persona": "stable_saver"},
                )

                household_id = started.json()["snapshot"]["household_id"]
                main_module.portfolio_service.market_provider = AuthFailureMarketProvider()
                evaluate = await client.post(
                    f"/api/rebalances/{household_id}/evaluate",
                    json={"quote_state": "fresh"},
                )

                self.assertEqual(evaluate.status_code, 503)
                self.assertEqual(
                    evaluate.json()["detail"],
                    "Live market data is unavailable.",
                )
        finally:
            main_module.portfolio_service.market_provider = original_provider

    async def test_evaluate_route_returns_503_for_upstream_provider_failures(self) -> None:
        original_provider = main_module.portfolio_service.market_provider
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
            ) as client:
                started = await client.post(
                    "/api/onboarding/start",
                    json={"persona": "stable_saver"},
                )

                household_id = started.json()["snapshot"]["household_id"]
                main_module.portfolio_service.market_provider = UpstreamFailureMarketProvider()
                evaluate = await client.post(
                    f"/api/rebalances/{household_id}/evaluate",
                    json={"quote_state": "fresh"},
                )

                self.assertEqual(evaluate.status_code, 503)
                self.assertEqual(
                    evaluate.json()["detail"],
                    "Market data is temporarily unavailable.",
                )
        finally:
            main_module.portfolio_service.market_provider = original_provider


if __name__ == "__main__":
    unittest.main()
