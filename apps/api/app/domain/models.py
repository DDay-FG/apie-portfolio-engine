from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass(slots=True)
class Goal:
    name: str
    target_amount: float
    target_date: date

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Goal:
        return cls(
            name=payload["name"],
            target_amount=float(payload["target_amount"]),
            target_date=date.fromisoformat(payload["target_date"]),
        )


@dataclass(slots=True)
class RiskProfile:
    score: int
    bucket: str
    cash_buffer_months: float
    narrative: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> RiskProfile:
        return cls(
            score=int(payload["score"]),
            bucket=payload["bucket"],
            cash_buffer_months=float(payload["cash_buffer_months"]),
            narrative=payload["narrative"],
        )


@dataclass(slots=True)
class CashFlowSummary:
    monthly_income: float
    monthly_income_volatility: float
    monthly_spending: float
    monthly_spending_volatility: float
    savings_rate: float
    cash_buffer_months: float
    held_away_symbols: list[str] = field(default_factory=list)
    narrative: str = ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CashFlowSummary:
        return cls(
            monthly_income=float(payload["monthly_income"]),
            monthly_income_volatility=float(payload["monthly_income_volatility"]),
            monthly_spending=float(payload["monthly_spending"]),
            monthly_spending_volatility=float(payload["monthly_spending_volatility"]),
            savings_rate=float(payload["savings_rate"]),
            cash_buffer_months=float(payload["cash_buffer_months"]),
            held_away_symbols=list(payload.get("held_away_symbols", [])),
            narrative=payload.get("narrative", ""),
        )


@dataclass(slots=True)
class ProviderConnection:
    connection_id: str
    provider_name: str
    status: str
    external_item_id: str | None
    metadata: dict[str, Any]
    cash_flow_summary: CashFlowSummary
    created_at: datetime
    updated_at: datetime
    analytics_payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "provider_name": self.provider_name,
            "status": self.status,
            "external_item_id": self.external_item_id,
            "metadata": self.metadata,
            "cash_flow_summary": asdict(self.cash_flow_summary),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "analytics_payload": self.analytics_payload,
        }

    def to_response_dict(self) -> dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "provider_name": self.provider_name,
            "status": self.status,
            "external_item_id": self.external_item_id,
            "metadata": self.metadata,
            "cash_flow_summary": asdict(self.cash_flow_summary),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ProviderConnection:
        return cls(
            connection_id=payload["connection_id"],
            provider_name=payload["provider_name"],
            status=payload["status"],
            external_item_id=payload.get("external_item_id"),
            metadata=dict(payload.get("metadata", {})),
            cash_flow_summary=CashFlowSummary.from_dict(payload["cash_flow_summary"]),
            created_at=datetime.fromisoformat(payload["created_at"]),
            updated_at=datetime.fromisoformat(payload["updated_at"]),
            analytics_payload=dict(payload.get("analytics_payload", {})),
        )


@dataclass(slots=True)
class OnboardingSession:
    session_id: str
    persona: str | None
    provider_name: str
    status: str
    goal: Goal
    connection: ProviderConnection | None
    connected_profile: CashFlowSummary | None
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "persona": self.persona,
            "provider_name": self.provider_name,
            "status": self.status,
            "goal": {
                "name": self.goal.name,
                "target_amount": self.goal.target_amount,
                "target_date": self.goal.target_date.isoformat(),
            },
            "connection": self.connection.to_dict() if self.connection else None,
            "connected_profile": (
                asdict(self.connected_profile) if self.connected_profile else None
            ),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def to_response_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "persona": self.persona,
            "provider_name": self.provider_name,
            "status": self.status,
            "goal": {
                "name": self.goal.name,
                "target_amount": self.goal.target_amount,
                "target_date": self.goal.target_date.isoformat(),
            },
            "connection": (
                self.connection.to_response_dict() if self.connection else None
            ),
            "connected_profile": (
                asdict(self.connected_profile) if self.connected_profile else None
            ),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> OnboardingSession:
        return cls(
            session_id=payload["session_id"],
            persona=payload.get("persona"),
            provider_name=payload["provider_name"],
            status=payload["status"],
            goal=Goal.from_dict(payload["goal"]),
            connection=(
                ProviderConnection.from_dict(payload["connection"])
                if payload.get("connection")
                else None
            ),
            connected_profile=(
                CashFlowSummary.from_dict(payload["connected_profile"])
                if payload.get("connected_profile")
                else None
            ),
            created_at=datetime.fromisoformat(payload["created_at"]),
            updated_at=datetime.fromisoformat(payload["updated_at"]),
        )


@dataclass(slots=True)
class QuoteBatch:
    batch_id: str
    household_id: str | None
    provider_name: str
    requested_state: str
    effective_state: str
    market_clock_policy: str
    scenario_name: str | None
    quotes: dict[str, Quote]
    validation: dict[str, Any]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "household_id": self.household_id,
            "provider_name": self.provider_name,
            "requested_state": self.requested_state,
            "effective_state": self.effective_state,
            "market_clock_policy": self.market_clock_policy,
            "scenario_name": self.scenario_name,
            "quotes": {symbol: asdict(quote) for symbol, quote in self.quotes.items()},
            "validation": self.validation,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> QuoteBatch:
        return cls(
            batch_id=payload["batch_id"],
            household_id=payload.get("household_id"),
            provider_name=payload["provider_name"],
            requested_state=payload["requested_state"],
            effective_state=payload["effective_state"],
            market_clock_policy=payload["market_clock_policy"],
            scenario_name=payload.get("scenario_name"),
            quotes={
                symbol: Quote.from_dict(quote)
                for symbol, quote in payload["quotes"].items()
            },
            validation=dict(payload.get("validation", {})),
            created_at=datetime.fromisoformat(payload["created_at"]),
        )


@dataclass(slots=True)
class Quote:
    symbol: str
    price: float
    spread_pct: float
    sector: str
    is_stale: bool = False
    quality_flag: str = "fresh"
    source_latency_ms: int = 120

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Quote:
        return cls(
            symbol=payload["symbol"],
            price=float(payload["price"]),
            spread_pct=float(payload["spread_pct"]),
            sector=payload["sector"],
            is_stale=bool(payload.get("is_stale", False)),
            quality_flag=payload.get("quality_flag", "fresh"),
            source_latency_ms=int(payload.get("source_latency_ms", 120)),
        )


@dataclass(slots=True)
class Holding:
    symbol: str
    shares: float
    avg_cost: float
    target_weight: float
    sector: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Holding:
        return cls(
            symbol=payload["symbol"],
            shares=float(payload["shares"]),
            avg_cost=float(payload["avg_cost"]),
            target_weight=float(payload["target_weight"]),
            sector=payload["sector"],
        )


@dataclass(slots=True)
class TaxLot:
    lot_id: str
    symbol: str
    shares: float
    cost_basis: float
    opened_at: date
    account_id: str
    account_tax_status: str
    status: str = "open"
    realized_gain_loss: float = 0.0
    unrealized_gain_loss: float = 0.0
    last_mark_price: float = 0.0

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TaxLot:
        return cls(
            lot_id=payload["lot_id"],
            symbol=payload["symbol"],
            shares=float(payload["shares"]),
            cost_basis=float(payload["cost_basis"]),
            opened_at=date.fromisoformat(payload["opened_at"]),
            account_id=payload["account_id"],
            account_tax_status=payload["account_tax_status"],
            status=payload.get("status", "open"),
            realized_gain_loss=float(payload.get("realized_gain_loss", 0.0)),
            unrealized_gain_loss=float(payload.get("unrealized_gain_loss", 0.0)),
            last_mark_price=float(payload.get("last_mark_price", 0.0)),
        )


@dataclass(slots=True)
class WashSaleWindow:
    window_id: str
    symbol: str
    replacement_symbol: str
    opened_at: date
    expires_at: date
    reason: str = "tax_loss_harvest"

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> WashSaleWindow:
        return cls(
            window_id=payload["window_id"],
            symbol=payload["symbol"],
            replacement_symbol=payload["replacement_symbol"],
            opened_at=date.fromisoformat(payload["opened_at"]),
            expires_at=date.fromisoformat(payload["expires_at"]),
            reason=payload.get("reason", "tax_loss_harvest"),
        )


@dataclass(slots=True)
class PortfolioSnapshot:
    household_id: str
    persona: str
    bank_provider: str
    goal: Goal
    risk_profile: RiskProfile
    holdings: list[Holding]
    quotes: dict[str, Quote]
    cash: float
    updated_at: datetime
    tax_lots: list[TaxLot] = field(default_factory=list)
    wash_sale_windows: list[WashSaleWindow] = field(default_factory=list)
    held_away_symbols: list[str] = field(default_factory=list)
    feed: list[str] = field(default_factory=list)

    @property
    def total_value(self) -> float:
        invested = sum(
            holding.shares * self.quotes[holding.symbol].price for holding in self.holdings
        )
        return round(invested + self.cash, 2)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["updated_at"] = self.updated_at.isoformat()
        payload["goal"]["target_date"] = self.goal.target_date.isoformat()
        for lot in payload["tax_lots"]:
            lot["opened_at"] = lot["opened_at"].isoformat()
        for window in payload["wash_sale_windows"]:
            window["opened_at"] = window["opened_at"].isoformat()
            window["expires_at"] = window["expires_at"].isoformat()
        return {
            **payload,
            "total_value": self.total_value,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> PortfolioSnapshot:
        return cls(
            household_id=payload["household_id"],
            persona=payload["persona"],
            bank_provider=payload.get("bank_provider", "demo"),
            goal=Goal.from_dict(payload["goal"]),
            risk_profile=RiskProfile.from_dict(payload["risk_profile"]),
            holdings=[Holding.from_dict(item) for item in payload["holdings"]],
            quotes={
                symbol: Quote.from_dict(quote)
                for symbol, quote in payload["quotes"].items()
            },
            cash=float(payload["cash"]),
            updated_at=datetime.fromisoformat(payload["updated_at"]),
            tax_lots=[
                TaxLot.from_dict(item) for item in payload.get("tax_lots", [])
            ],
            wash_sale_windows=[
                WashSaleWindow.from_dict(item)
                for item in payload.get("wash_sale_windows", [])
            ],
            held_away_symbols=list(payload.get("held_away_symbols", [])),
            feed=list(payload.get("feed", [])),
        )


@dataclass(slots=True)
class TradeOrder:
    symbol: str
    action: str
    shares: float
    price: float
    notional: float
    reason: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TradeOrder:
        return cls(
            symbol=payload["symbol"],
            action=payload["action"],
            shares=float(payload["shares"]),
            price=float(payload["price"]),
            notional=float(payload["notional"]),
            reason=payload["reason"],
        )


@dataclass(slots=True)
class TaxHarvestCandidate:
    lot_id: str
    sell_symbol: str
    replacement_symbol: str
    shares: float
    loss_amount: float
    loss_pct: float
    replacement_shares: float
    replacement_notional: float
    account_id: str
    account_tax_status: str
    blocked_reason: str | None = None
    narrative: str = ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> TaxHarvestCandidate:
        return cls(
            lot_id=payload["lot_id"],
            sell_symbol=payload["sell_symbol"],
            replacement_symbol=payload["replacement_symbol"],
            shares=float(payload["shares"]),
            loss_amount=float(payload["loss_amount"]),
            loss_pct=float(payload["loss_pct"]),
            replacement_shares=float(payload["replacement_shares"]),
            replacement_notional=float(payload["replacement_notional"]),
            account_id=payload["account_id"],
            account_tax_status=payload["account_tax_status"],
            blocked_reason=payload.get("blocked_reason"),
            narrative=payload.get("narrative", ""),
        )


@dataclass(slots=True)
class RebalancePreview:
    household_id: str
    quote_state: str
    current_value: float
    target_value: float
    drift_score: float
    risk_bucket: str
    orders: list[TradeOrder]
    blocked_reasons: list[str]
    harvest_candidates: list[TaxHarvestCandidate] = field(default_factory=list)
    optimizer_level: str = "level0_risk_parity"
    optimizer_requested_level: str = "level0_risk_parity"
    optimizer_fallback_reason: str | None = None
    leftover_cash: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> RebalancePreview:
        return cls(
            household_id=payload["household_id"],
            quote_state=payload["quote_state"],
            current_value=float(payload["current_value"]),
            target_value=float(payload["target_value"]),
            drift_score=float(payload["drift_score"]),
            risk_bucket=payload["risk_bucket"],
            orders=[TradeOrder.from_dict(item) for item in payload["orders"]],
            blocked_reasons=list(payload.get("blocked_reasons", [])),
            harvest_candidates=[
                TaxHarvestCandidate.from_dict(item)
                for item in payload.get("harvest_candidates", [])
            ],
            optimizer_level=payload.get("optimizer_level", "level0_risk_parity"),
            optimizer_requested_level=payload.get(
                "optimizer_requested_level",
                payload.get("optimizer_level", "level0_risk_parity"),
            ),
            optimizer_fallback_reason=payload.get("optimizer_fallback_reason"),
            leftover_cash=float(payload.get("leftover_cash", 0.0)),
        )


@dataclass(slots=True)
class ComplianceDecision:
    approved: bool
    hold_reason: str | None
    checks: dict[str, bool]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ComplianceDecision:
        return cls(
            approved=bool(payload["approved"]),
            hold_reason=payload.get("hold_reason"),
            checks=dict(payload.get("checks", {})),
        )


@dataclass(slots=True)
class ExecutionReport:
    executed: bool
    before: PortfolioSnapshot
    after: PortfolioSnapshot
    orders: list[TradeOrder]
    narrative: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "executed": self.executed,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "orders": [asdict(order) for order in self.orders],
            "narrative": self.narrative,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ExecutionReport:
        return cls(
            executed=bool(payload["executed"]),
            before=PortfolioSnapshot.from_dict(payload["before"]),
            after=PortfolioSnapshot.from_dict(payload["after"]),
            orders=[TradeOrder.from_dict(item) for item in payload["orders"]],
            narrative=payload["narrative"],
        )


@dataclass(slots=True)
class RebalanceRun:
    rebalance_id: str
    household_id: str
    mode: str
    market_clock_policy: str
    scenario_name: str | None
    idempotency_key: str | None
    preview: RebalancePreview
    decision: ComplianceDecision
    report: ExecutionReport | None
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "rebalance_id": self.rebalance_id,
            "household_id": self.household_id,
            "mode": self.mode,
            "market_clock_policy": self.market_clock_policy,
            "scenario_name": self.scenario_name,
            "idempotency_key": self.idempotency_key,
            "preview": self.preview.to_dict(),
            "decision": self.decision.to_dict(),
            "report": self.report.to_dict() if self.report else None,
            "created_at": self.created_at.isoformat(),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> RebalanceRun:
        return cls(
            rebalance_id=payload["rebalance_id"],
            household_id=payload["household_id"],
            mode=payload["mode"],
            market_clock_policy=payload["market_clock_policy"],
            scenario_name=payload.get("scenario_name"),
            idempotency_key=payload.get("idempotency_key"),
            preview=RebalancePreview.from_dict(payload["preview"]),
            decision=ComplianceDecision.from_dict(payload["decision"]),
            report=(
                ExecutionReport.from_dict(payload["report"])
                if payload.get("report")
                else None
            ),
            created_at=datetime.fromisoformat(payload["created_at"]),
        )


@dataclass(slots=True)
class AuditEvent:
    event_id: str
    household_id: str | None
    event_type: str
    payload: dict[str, Any]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "household_id": self.household_id,
            "event_type": self.event_type,
            "payload": self.payload,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> AuditEvent:
        return cls(
            event_id=payload["event_id"],
            household_id=payload.get("household_id"),
            event_type=payload["event_type"],
            payload=dict(payload.get("payload", {})),
            created_at=datetime.fromisoformat(payload["created_at"]),
        )


@dataclass(slots=True)
class JobRun:
    run_id: str
    job_name: str
    status: str
    payload: dict[str, Any]
    started_at: datetime
    finished_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "job_name": self.job_name,
            "status": self.status,
            "payload": self.payload,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> JobRun:
        return cls(
            run_id=payload["run_id"],
            job_name=payload["job_name"],
            status=payload["status"],
            payload=dict(payload.get("payload", {})),
            started_at=datetime.fromisoformat(payload["started_at"]),
            finished_at=(
                datetime.fromisoformat(payload["finished_at"])
                if payload.get("finished_at")
                else None
            ),
        )


@dataclass(slots=True)
class ScenarioActivation:
    activation_id: str
    household_id: str | None
    scenario_name: str
    payload: dict[str, Any]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "activation_id": self.activation_id,
            "household_id": self.household_id,
            "scenario_name": self.scenario_name,
            "payload": self.payload,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ScenarioActivation:
        return cls(
            activation_id=payload["activation_id"],
            household_id=payload.get("household_id"),
            scenario_name=payload["scenario_name"],
            payload=dict(payload.get("payload", {})),
            created_at=datetime.fromisoformat(payload["created_at"]),
        )
