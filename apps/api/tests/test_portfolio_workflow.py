from __future__ import annotations

import unittest
from datetime import date

from app.domain.models import PortfolioSnapshot
from app.providers.demo_market import DemoMarketProvider
from app.services.compliance import ComplianceService
from app.services.portfolio import PortfolioService
from app.services.risk import RiskProfiler


class RecordingMarketProvider(DemoMarketProvider):
    def __init__(self) -> None:
        super().__init__()
        self.quote_states: list[str] = []

    def get_quotes(self, quote_state: str = "fresh"):
        self.quote_states.append(quote_state)
        return super().get_quotes(quote_state=quote_state)


class StaleMarketProvider(DemoMarketProvider):
    def get_quotes(self, quote_state: str = "fresh"):
        quotes = super().get_quotes(quote_state="fresh")
        for quote in quotes.values():
            quote.is_stale = True
            quote.quality_flag = "stale"
            quote.source_latency_ms = 9_500
        return quotes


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


class PortfolioWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.risk_profiler = RiskProfiler()
        self.portfolio_service = PortfolioService()
        self.compliance_service = ComplianceService()

    def test_infers_high_risk_profile_for_stable_saver(self) -> None:
        profile = self.risk_profiler.infer_profile(
            monthly_income=12500,
            monthly_income_volatility=0.04,
            monthly_spending=5200,
            monthly_spending_volatility=0.08,
            savings_rate=0.31,
            cash_buffer_months=7.2,
            goal_name="Retirement",
            goal_target_amount=1800000,
            goal_target_date=date(2055, 6, 1),
        )

        self.assertGreaterEqual(profile.score, 75)
        self.assertEqual(profile.bucket, "growth")
        self.assertIn("stable", profile.narrative.lower())

    def test_blocks_rebalance_when_quotes_are_stale(self) -> None:
        snapshot = self.portfolio_service.seed_portfolio("stable_saver")

        preview = self.portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="stale",
        )

        decision = self.compliance_service.evaluate(preview)

        self.assertFalse(decision.approved)
        self.assertEqual(decision.hold_reason, "stale_market_data")

    def test_blocks_rebalance_when_provider_reports_stale_quotes(self) -> None:
        portfolio_service = PortfolioService(market_provider=StaleMarketProvider())
        snapshot = portfolio_service.seed_portfolio("stable_saver")

        preview = portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="fresh",
        )
        decision = self.compliance_service.evaluate(preview)

        self.assertEqual(preview.quote_state, "stale")
        self.assertFalse(decision.approved)
        self.assertEqual(decision.hold_reason, "stale_market_data")

    def test_executes_rebalance_and_updates_holdings(self) -> None:
        snapshot = self.portfolio_service.seed_portfolio("stable_saver")

        preview = self.portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="fresh",
        )
        decision = self.compliance_service.evaluate(preview)

        execution = self.portfolio_service.execute_rebalance(
            portfolio_snapshot=snapshot,
            preview=preview,
            decision=decision,
        )

        self.assertTrue(execution.executed)
        self.assertGreater(len(execution.orders), 0)
        self.assertNotEqual(execution.before.total_value, execution.after.total_value)
        self.assertIn("rebalanced", execution.narrative.lower())

    def test_does_not_execute_when_fresh_execution_quotes_turn_stale(self) -> None:
        portfolio_service = PortfolioService(market_provider=StaleOnExecutionMarketProvider())
        snapshot = portfolio_service.seed_portfolio("stable_saver")

        preview = portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="fresh",
        )
        decision = self.compliance_service.evaluate(preview)
        execution = portfolio_service.execute_rebalance(
            portfolio_snapshot=snapshot,
            preview=preview,
            decision=decision,
        )

        self.assertTrue(decision.approved)
        self.assertFalse(execution.executed)
        self.assertEqual(execution.before.total_value, execution.after.total_value)
        self.assertIn("stale", execution.narrative.lower())

    def test_uses_injected_market_provider_for_seed_and_preview(self) -> None:
        market_provider = RecordingMarketProvider()
        portfolio_service = PortfolioService(market_provider=market_provider)

        snapshot = portfolio_service.seed_portfolio("stable_saver")
        preview = portfolio_service.preview_rebalance(
            portfolio_snapshot=snapshot,
            quote_state="shock",
        )

        self.assertEqual(preview.quote_state, "shock")
        self.assertEqual(market_provider.quote_states, ["fresh", "shock"])

    def test_preview_adds_tax_loss_harvest_candidate_and_proxy_swap_orders(self) -> None:
        snapshot = self.portfolio_service.seed_portfolio("stable_saver")
        payload = snapshot.to_dict()
        vti_notional = snapshot.holdings[0].shares * snapshot.quotes["VTI"].price
        payload["holdings"][0]["target_weight"] = round(vti_notional / snapshot.total_value, 4)
        payload["tax_lots"] = [
            {
                "lot_id": "lot-vti-loss",
                "symbol": "VTI",
                "shares": 12.0,
                "cost_basis": 320.0,
                "opened_at": "2025-10-01",
                "account_id": "taxable-brokerage",
                "account_tax_status": "taxable",
                "status": "open",
                "realized_gain_loss": 0.0,
                "unrealized_gain_loss": 0.0,
                "last_mark_price": 0.0,
            }
        ]
        payload["wash_sale_windows"] = []
        payload["held_away_symbols"] = []
        tax_snapshot = PortfolioSnapshot.from_dict(payload)

        preview = self.portfolio_service.preview_rebalance(
            portfolio_snapshot=tax_snapshot,
            quote_state="fresh",
        )

        self.assertTrue(
            any(candidate.sell_symbol == "VTI" for candidate in preview.harvest_candidates)
        )
        self.assertTrue(
            any(order.reason == "tax_loss_harvest_sell" for order in preview.orders)
        )
        self.assertTrue(
            any(order.reason == "tax_loss_harvest_buy" for order in preview.orders)
        )

    def test_blocked_tax_harvest_surfaces_held_away_conflict(self) -> None:
        snapshot = self.portfolio_service.seed_portfolio("stable_saver")
        payload = snapshot.to_dict()
        for holding in payload["holdings"]:
            quote = snapshot.quotes[holding["symbol"]]
            notional = holding["shares"] * quote.price
            holding["target_weight"] = round(notional / snapshot.total_value, 4)
        payload["tax_lots"] = [
            {
                "lot_id": "lot-vti-loss",
                "symbol": "VTI",
                "shares": 12.0,
                "cost_basis": 320.0,
                "opened_at": "2025-10-01",
                "account_id": "taxable-brokerage",
                "account_tax_status": "taxable",
                "status": "open",
                "realized_gain_loss": 0.0,
                "unrealized_gain_loss": 0.0,
                "last_mark_price": 0.0,
            }
        ]
        payload["wash_sale_windows"] = []
        payload["held_away_symbols"] = ["ITOT"]
        tax_snapshot = PortfolioSnapshot.from_dict(payload)

        preview = self.portfolio_service.preview_rebalance(
            portfolio_snapshot=tax_snapshot,
            quote_state="fresh",
        )
        decision = self.compliance_service.evaluate(preview)

        self.assertEqual(
            preview.harvest_candidates[0].blocked_reason,
            "held_away_account_conflict",
        )
        self.assertEqual(decision.hold_reason, "held_away_account_conflict")

    def test_execute_rebalance_rolls_tax_harvest_forward_into_replacement_lot(self) -> None:
        snapshot = self.portfolio_service.seed_portfolio("stable_saver")
        payload = snapshot.to_dict()
        for holding in payload["holdings"]:
            quote = snapshot.quotes[holding["symbol"]]
            notional = holding["shares"] * quote.price
            holding["target_weight"] = round(notional / snapshot.total_value, 4)
        payload["tax_lots"] = [
            {
                "lot_id": "lot-vti-loss",
                "symbol": "VTI",
                "shares": 12.0,
                "cost_basis": 320.0,
                "opened_at": "2025-10-01",
                "account_id": "taxable-brokerage",
                "account_tax_status": "taxable",
                "status": "open",
                "realized_gain_loss": 0.0,
                "unrealized_gain_loss": 0.0,
                "last_mark_price": 0.0,
            }
        ]
        payload["wash_sale_windows"] = []
        payload["held_away_symbols"] = []
        tax_snapshot = PortfolioSnapshot.from_dict(payload)

        preview = self.portfolio_service.preview_rebalance(
            portfolio_snapshot=tax_snapshot,
            quote_state="fresh",
        )
        decision = self.compliance_service.evaluate(preview)
        execution = self.portfolio_service.execute_rebalance(
            portfolio_snapshot=tax_snapshot,
            preview=preview,
            decision=decision,
        )

        self.assertTrue(execution.executed)
        self.assertTrue(
            any(lot.symbol == "ITOT" and lot.status == "open" for lot in execution.after.tax_lots)
        )
        self.assertTrue(
            any(lot.symbol == "VTI" and lot.status == "harvested" for lot in execution.after.tax_lots)
        )
        self.assertTrue(execution.after.wash_sale_windows)


if __name__ == "__main__":
    unittest.main()
