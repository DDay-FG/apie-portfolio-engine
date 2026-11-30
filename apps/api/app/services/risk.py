from __future__ import annotations

from datetime import date

from app.domain.models import RiskProfile


class RiskProfiler:
    def infer_profile(
        self,
        *,
        monthly_income: float,
        monthly_income_volatility: float,
        monthly_spending: float,
        monthly_spending_volatility: float,
        savings_rate: float,
        cash_buffer_months: float,
        goal_name: str,
        goal_target_amount: float,
        goal_target_date: date,
    ) -> RiskProfile:
        del monthly_income
        del monthly_spending
        del goal_target_amount

        years_to_goal = max((goal_target_date - date.today()).days / 365.25, 1)
        stability_score = max(0.0, 1 - monthly_income_volatility)
        spending_score = max(0.0, 1 - monthly_spending_volatility)
        horizon_score = min(years_to_goal / 20, 1.0)

        raw_score = (
            stability_score * 30
            + spending_score * 20
            + savings_rate * 30
            + min(cash_buffer_months / 6, 1.0) * 10
            + horizon_score * 10
        )
        score = round(min(raw_score * 1.08, 95))

        if score >= 75:
            bucket = "growth"
        elif score >= 50:
            bucket = "balanced"
        else:
            bucket = "defensive"

        goal_label = goal_name.lower()
        narrative = (
            f"Your cash flow looks stable enough to support a {bucket}-tilted plan. "
            f"We saw {cash_buffer_months:.1f} months of buffer and a savings rate of "
            f"{round(savings_rate * 100)}%, so the {goal_label} plan can stay calm even when spending moves around."
        )
        return RiskProfile(
            score=score,
            bucket=bucket,
            cash_buffer_months=round(cash_buffer_months, 1),
            narrative=narrative,
        )
