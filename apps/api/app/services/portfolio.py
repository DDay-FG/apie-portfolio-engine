from __future__ import annotations

from copy import deepcopy
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from app.domain.models import (
    CashFlowSummary,
    ExecutionReport,
    Goal,
    Holding,
    PortfolioSnapshot,
    RebalancePreview,
    RiskProfile,
    TaxLot,
    TradeOrder,
    WashSaleWindow,
)
from app.providers.base import MarketProvider
from app.providers.demo_bank import DemoBankProvider
from app.providers.demo_market import DemoMarketProvider
from app.providers.market_catalog import TLH_WASH_SALE_WINDOW_DAYS
from app.services.narrator import NarratorService
from app.services.optimizer import (
    Optimizer,
    PythonLevel0Optimizer,
    compile_tax_harvest_orders,
    evaluate_tax_harvest_candidates,
    mark_tax_lot_prices,
)
from app.services.risk import RiskProfiler
from app.services.scenarios import apply_scenario, resolve_quote_state


class PortfolioService:
    def __init__(
        self,
        *,
        market_provider: MarketProvider | None = None,
        optimizer: Optimizer | None = None,
    ) -> None:
        self.bank_provider = DemoBankProvider()
        self.market_provider = market_provider or DemoMarketProvider()
        self.optimizer = optimizer or PythonLevel0Optimizer()
        self.risk_profiler = RiskProfiler()
        self.narrator = NarratorService()

    def create_household(
        self,
        *,
        persona: str,
        goal_name: str | None = None,
        goal_target_amount: float | None = None,
        goal_target_date: str | None = None,
    ) -> PortfolioSnapshot:
        bank_persona = self.bank_provider.get_persona(persona)
        goal = Goal(
            name=goal_name or bank_persona.default_goal_name,
            target_amount=goal_target_amount or bank_persona.default_goal_target_amount,
            target_date=(
                datetime.fromisoformat(goal_target_date).date()
                if goal_target_date
                else bank_persona.default_goal_target_date
            ),
        )
        risk_profile = self.risk_profiler.infer_profile(
            monthly_income=bank_persona.monthly_income,
            monthly_income_volatility=bank_persona.monthly_income_volatility,
            monthly_spending=bank_persona.monthly_spending,
            monthly_spending_volatility=bank_persona.monthly_spending_volatility,
            savings_rate=bank_persona.savings_rate,
            cash_buffer_months=bank_persona.cash_buffer_months,
            goal_name=goal.name,
            goal_target_amount=goal.target_amount,
            goal_target_date=goal.target_date,
        )
        return self._seed_snapshot(
            persona,
            goal,
            risk_profile,
            bank_provider=self.bank_provider.provider_name,
        )

    def create_household_from_summary(
        self,
        *,
        persona: str | None,
        goal: Goal,
        summary: CashFlowSummary,
        bank_provider: str = "demo",
    ) -> PortfolioSnapshot:
        risk_profile = self.risk_profiler.infer_profile(
            monthly_income=summary.monthly_income,
            monthly_income_volatility=summary.monthly_income_volatility,
            monthly_spending=summary.monthly_spending,
            monthly_spending_volatility=summary.monthly_spending_volatility,
            savings_rate=summary.savings_rate,
            cash_buffer_months=summary.cash_buffer_months,
            goal_name=goal.name,
            goal_target_amount=goal.target_amount,
            goal_target_date=goal.target_date,
        )
        return self._seed_snapshot(
            persona or "connected_bank",
            goal,
            risk_profile,
            bank_provider=bank_provider,
            held_away_symbols=summary.held_away_symbols,
        )

    def seed_portfolio(self, persona: str) -> PortfolioSnapshot:
        return self.create_household(persona=persona)

    def preview_rebalance(
        self,
        *,
        portfolio_snapshot: PortfolioSnapshot,
        quote_state: str = "fresh",
        scenario_name: str | None = None,
    ) -> RebalancePreview:
        requested_quote_state = resolve_quote_state(quote_state, scenario_name)
        quotes = self.market_provider.get_quotes(quote_state=requested_quote_state)
        quotes = apply_scenario(quotes, scenario_name)
        target_weights = self.market_provider.target_weights_for(
            portfolio_snapshot.risk_profile.bucket
        )
        portfolio_snapshot.quotes = quotes
        portfolio_snapshot.updated_at = datetime.now(UTC)
        effective_quote_state = (
            "stale"
            if any(quote.is_stale for quote in quotes.values())
            else requested_quote_state
        )

        current_value = portfolio_snapshot.total_value
        compile_result = self.optimizer.compile_orders(
            current_value=current_value,
            holdings=portfolio_snapshot.holdings,
            quotes=quotes,
        )
        orders: list[TradeOrder] = compile_result["orders"]
        blocked_reasons: list[str] = list(compile_result["blocked_reasons"])
        drift_score = float(compile_result["drift_score"])
        mark_tax_lot_prices(tax_lots=portfolio_snapshot.tax_lots, quotes=quotes)
        harvest_candidates = evaluate_tax_harvest_candidates(
            tax_lots=portfolio_snapshot.tax_lots,
            held_away_symbols=portfolio_snapshot.held_away_symbols,
            wash_sale_windows=portfolio_snapshot.wash_sale_windows,
            quotes=quotes,
            rebalancing_symbols={order.symbol for order in orders},
        )
        harvest_orders, tax_leftover_cash = compile_tax_harvest_orders(
            candidates=harvest_candidates,
            quotes=quotes,
        )
        orders.extend(harvest_orders)
        approved_harvest_candidates = [
            candidate
            for candidate in harvest_candidates
            if candidate.blocked_reason is None
        ]

        if effective_quote_state == "stale":
            blocked_reasons.append("stale_market_data")
        elif (
            not orders
            and not approved_harvest_candidates
            and harvest_candidates
            and harvest_candidates[0].blocked_reason
        ):
            blocked_reasons.append(harvest_candidates[0].blocked_reason)

        return RebalancePreview(
            household_id=portfolio_snapshot.household_id,
            quote_state=effective_quote_state,
            current_value=current_value,
            target_value=current_value,
            drift_score=drift_score,
            risk_bucket=portfolio_snapshot.risk_profile.bucket,
            orders=orders,
            blocked_reasons=blocked_reasons,
            harvest_candidates=harvest_candidates,
            optimizer_level=str(compile_result["optimizer_level"]),
            optimizer_requested_level=str(compile_result["optimizer_requested_level"]),
            optimizer_fallback_reason=(
                str(compile_result["optimizer_fallback_reason"])
                if compile_result["optimizer_fallback_reason"] is not None
                else None
            ),
            leftover_cash=float(compile_result["leftover_cash"] + tax_leftover_cash),
        )

    def execute_rebalance(
        self,
        *,
        portfolio_snapshot: PortfolioSnapshot,
        preview: RebalancePreview,
        decision,
        allow_stale_execution: bool = False,
        execution_quote_state: str = "fresh",
        scenario_name: str | None = None,
    ) -> ExecutionReport:
        before = deepcopy(portfolio_snapshot)
        if not decision.approved:
            narrative = self.narrator.describe_preview(preview, decision)
            portfolio_snapshot.feed.insert(0, narrative)
            return ExecutionReport(
                executed=False,
                before=before,
                after=portfolio_snapshot,
                orders=[],
                narrative=narrative,
            )

        requested_quote_state = resolve_quote_state(execution_quote_state, scenario_name)
        quote_map = self.market_provider.get_quotes(requested_quote_state)
        quote_map = apply_scenario(quote_map, scenario_name)
        if any(quote.is_stale for quote in quote_map.values()) and not allow_stale_execution:
            portfolio_snapshot.quotes = quote_map
            portfolio_snapshot.updated_at = datetime.now(UTC)
            narrative = (
                "Execution blocked because market data turned stale before paper trade placement."
            )
            portfolio_snapshot.feed.insert(0, narrative)
            return ExecutionReport(
                executed=False,
                before=before,
                after=portfolio_snapshot,
                orders=[],
                narrative=narrative,
            )

        holdings_by_symbol = {holding.symbol: holding for holding in portfolio_snapshot.holdings}
        for order in preview.orders:
            holding = holdings_by_symbol.get(order.symbol)
            if holding is None:
                if order.action != "buy":
                    continue
                quote = quote_map.get(order.symbol)
                if quote is None:
                    continue
                holding = Holding(
                    symbol=order.symbol,
                    shares=0.0,
                    avg_cost=quote.price,
                    target_weight=0.0,
                    sector=quote.sector,
                )
                portfolio_snapshot.holdings.append(holding)
                holdings_by_symbol[order.symbol] = holding
            if order.action == "buy":
                holding.shares = round(holding.shares + order.shares, 4)
            else:
                holding.shares = round(max(holding.shares - order.shares, 0), 4)

        trading_friction = round(sum(order.notional for order in preview.orders) * 0.0012, 2)
        portfolio_snapshot.cash = round(portfolio_snapshot.cash - trading_friction, 2)
        portfolio_snapshot.quotes = quote_map
        portfolio_snapshot.updated_at = datetime.now(UTC)
        approved_harvest_candidates = [
            candidate
            for candidate in preview.harvest_candidates
            if candidate.blocked_reason is None
        ]
        if approved_harvest_candidates:
            refreshed_lots: list[TaxLot] = []
            active_date = date.today()
            for lot in portfolio_snapshot.tax_lots:
                matching_candidate = next(
                    (
                        candidate
                        for candidate in approved_harvest_candidates
                        if candidate.lot_id == lot.lot_id
                    ),
                    None,
                )
                if matching_candidate is None:
                    refreshed_lots.append(lot)
                    continue

                lot.status = "harvested"
                lot.shares = 0.0
                lot.realized_gain_loss = round(-matching_candidate.loss_amount, 2)
                lot.unrealized_gain_loss = 0.0
                lot.last_mark_price = quote_map[lot.symbol].price
                refreshed_lots.append(lot)
                portfolio_snapshot.wash_sale_windows.insert(
                    0,
                    WashSaleWindow(
                        window_id=f"wash-{uuid4().hex[:8]}",
                        symbol=matching_candidate.sell_symbol,
                        replacement_symbol=matching_candidate.replacement_symbol,
                        opened_at=active_date,
                        expires_at=active_date + timedelta(days=TLH_WASH_SALE_WINDOW_DAYS),
                    ),
                )
                refreshed_lots.append(
                    TaxLot(
                        lot_id=f"lot-{uuid4().hex[:8]}",
                        symbol=matching_candidate.replacement_symbol,
                        shares=matching_candidate.replacement_shares,
                        cost_basis=quote_map[matching_candidate.replacement_symbol].price,
                        opened_at=active_date,
                        account_id=matching_candidate.account_id,
                        account_tax_status=matching_candidate.account_tax_status,
                        status="open",
                        realized_gain_loss=0.0,
                        unrealized_gain_loss=0.0,
                        last_mark_price=quote_map[
                            matching_candidate.replacement_symbol
                        ].price,
                    )
                )
            portfolio_snapshot.tax_lots = refreshed_lots
        narrative = self.narrator.describe_execution(
            ExecutionReport(
                executed=True,
                before=before,
                after=portfolio_snapshot,
                orders=preview.orders,
                narrative="",
            )
        )
        if allow_stale_execution and any(quote.is_stale for quote in quote_map.values()):
            narrative = (
                f"{narrative} Presentation override applied; paper execution used stale market data."
            )
        portfolio_snapshot.feed.insert(0, narrative)
        return ExecutionReport(
            executed=True,
            before=before,
            after=portfolio_snapshot,
            orders=preview.orders,
            narrative=narrative,
        )

    def _seed_snapshot(
        self,
        persona: str,
        goal: Goal,
        risk_profile: RiskProfile,
        *,
        bank_provider: str,
        held_away_symbols: list[str] | None = None,
    ) -> PortfolioSnapshot:
        quotes = self.market_provider.get_quotes()
        target_weights = self.market_provider.target_weights_for(risk_profile.bucket)
        if persona == "stable_saver":
            total_value = 102_500.0
        elif persona == "high_earner":
            total_value = 142_800.0
        elif persona == "connected_bank":
            total_value = 91_250.0
        else:
            total_value = 76_400.0
        holdings: list[Holding] = []
        tax_lots: list[TaxLot] = []
        drift_overrides = {
            "VTI": -0.04,
            "QQQ": 0.03,
            "VXUS": -0.02,
            "BND": 0.015,
            "TIP": 0.01,
            "VNQ": 0.005,
            "SHV": 0.0,
        }
        loss_basis_overrides = {
            "VTI": 1.15,
            "BND": 1.08,
            "TIP": 1.06,
        }
        opened_at = date.today() - timedelta(days=150)
        for symbol, target_weight in target_weights.items():
            live_weight = max(target_weight + drift_overrides.get(symbol, 0.0), 0.02)
            notional = total_value * live_weight
            quote = quotes[symbol]
            shares = round(notional / quote.price, 4)
            holdings.append(
                Holding(
                    symbol=symbol,
                    shares=shares,
                    avg_cost=round(quote.price * 0.94, 2),
                    target_weight=target_weight,
                    sector=quote.sector,
                )
            )
            cost_basis = round(
                quote.price * loss_basis_overrides.get(symbol, 0.94),
                2,
            )
            tax_lots.append(
                TaxLot(
                    lot_id=f"lot-{symbol.lower()}-{uuid4().hex[:6]}",
                    symbol=symbol,
                    shares=shares,
                    cost_basis=cost_basis,
                    opened_at=opened_at,
                    account_id="taxable-brokerage",
                    account_tax_status="taxable",
                    status="open",
                    realized_gain_loss=0.0,
                    unrealized_gain_loss=round((quote.price - cost_basis) * shares, 2),
                    last_mark_price=quote.price,
                )
            )

        return PortfolioSnapshot(
            household_id=f"household-{uuid4().hex[:8]}",
            persona=persona,
            bank_provider=bank_provider,
            goal=goal,
            risk_profile=risk_profile,
            holdings=holdings,
            quotes=quotes,
            cash=6_500.0,
            updated_at=datetime.now(UTC),
            tax_lots=tax_lots,
            wash_sale_windows=[],
            held_away_symbols=list(held_away_symbols or []),
            feed=[
                "Markets are calm and your plan is on track. The portfolio is watching drift, cash reserve, and goal protection."
            ],
        )
