from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import uuid4

from app.domain.models import CashFlowSummary, ProviderConnection
from app.providers.bank_base import BankProvider


@dataclass(slots=True)
class BankPersona:
    key: str
    label: str
    monthly_income: float
    monthly_income_volatility: float
    monthly_spending: float
    monthly_spending_volatility: float
    savings_rate: float
    cash_buffer_months: float
    default_goal_name: str
    default_goal_target_amount: float
    default_goal_target_date: date


class DemoBankProvider(BankProvider):
    provider_name = "demo"

    def __init__(self) -> None:
        self._personas = {
            "stable_saver": BankPersona(
                key="stable_saver",
                label="Stable Saver",
                monthly_income=12_500,
                monthly_income_volatility=0.04,
                monthly_spending=5_200,
                monthly_spending_volatility=0.08,
                savings_rate=0.31,
                cash_buffer_months=7.2,
                default_goal_name="Retirement",
                default_goal_target_amount=1_800_000,
                default_goal_target_date=date(2055, 6, 1),
            ),
            "volatile_freelancer": BankPersona(
                key="volatile_freelancer",
                label="Volatile Freelancer",
                monthly_income=8_400,
                monthly_income_volatility=0.28,
                monthly_spending=4_900,
                monthly_spending_volatility=0.22,
                savings_rate=0.14,
                cash_buffer_months=2.3,
                default_goal_name="House",
                default_goal_target_amount=240_000,
                default_goal_target_date=date(2032, 9, 1),
            ),
            "high_earner": BankPersona(
                key="high_earner",
                label="High Earner",
                monthly_income=19_000,
                monthly_income_volatility=0.09,
                monthly_spending=8_400,
                monthly_spending_volatility=0.11,
                savings_rate=0.34,
                cash_buffer_months=5.1,
                default_goal_name="Financial Independence",
                default_goal_target_amount=2_400_000,
                default_goal_target_date=date(2048, 1, 1),
            ),
        }

    def list_personas(self) -> list[dict[str, object]]:
        return [
            {
                "key": persona.key,
                "label": persona.label,
                "goal_name": persona.default_goal_name,
                "goal_target_amount": persona.default_goal_target_amount,
                "goal_target_date": persona.default_goal_target_date.isoformat(),
            }
            for persona in self._personas.values()
        ]

    def list_options(self) -> list[dict[str, object]]:
        return self.list_personas()

    def get_persona(self, key: str) -> BankPersona:
        return self._personas[key]

    def connect(self, *, persona: str | None = None, **kwargs) -> ProviderConnection:
        del kwargs
        persona_key = persona or "stable_saver"
        bank_persona = self.get_persona(persona_key)
        now = datetime.now(UTC)
        summary = CashFlowSummary(
            monthly_income=bank_persona.monthly_income,
            monthly_income_volatility=bank_persona.monthly_income_volatility,
            monthly_spending=bank_persona.monthly_spending,
            monthly_spending_volatility=bank_persona.monthly_spending_volatility,
            savings_rate=bank_persona.savings_rate,
            cash_buffer_months=bank_persona.cash_buffer_months,
            narrative=(
                f"Demo cash-flow profile for {bank_persona.label} with "
                f"{round(bank_persona.savings_rate * 100)}% savings rate."
            ),
        )
        return ProviderConnection(
            connection_id=f"demo-{uuid4().hex[:10]}",
            provider_name=self.provider_name,
            status="connected",
            external_item_id=None,
            metadata={
                "persona": bank_persona.key,
                "label": bank_persona.label,
            },
            cash_flow_summary=summary,
            created_at=now,
            updated_at=now,
        )
