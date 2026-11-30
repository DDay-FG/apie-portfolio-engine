from __future__ import annotations

from app.domain.models import ComplianceDecision, ExecutionReport, RebalancePreview


class NarratorService:
    def describe_preview(
        self, preview: RebalancePreview, decision: ComplianceDecision
    ) -> str:
        approved_harvests = [
            candidate
            for candidate in preview.harvest_candidates
            if candidate.blocked_reason is None
        ]
        optimizer_clause = (
            " Advanced optimizer request stayed pinned to deterministic Level 0."
            if preview.optimizer_fallback_reason
            else f" Optimizer lane: {preview.optimizer_level.replace('_', ' ')}."
        )
        harvest_clause = ""
        if approved_harvests:
            lead_candidate = approved_harvests[0]
            harvest_clause = (
                f" TLH overlay queued {len(approved_harvests)} harvest candidate(s), "
                f"including {lead_candidate.sell_symbol} into {lead_candidate.replacement_symbol}."
            )
        if not decision.approved:
            cash_clause = (
                f" Residual cash queued for sweep: ${preview.leftover_cash:,.2f}."
                if preview.leftover_cash > 0
                else ""
            )
            return (
                "Hold state engaged. We paused trading because market data did not meet "
                f"our safety checks: {decision.hold_reason.replace('_', ' ')}."
                f"{optimizer_clause}{cash_clause}{harvest_clause}"
            )
        cash_clause = (
            f" Residual cash after rounding is ${preview.leftover_cash:,.2f}."
            if abs(preview.leftover_cash) >= 0.01
            else ""
        )
        return (
            f"Drift reached {round(preview.drift_score * 100, 1)}%. "
            f"We prepared {len(preview.orders)} trades to bring the portfolio back in line."
            f"{optimizer_clause}{cash_clause}{harvest_clause}"
        )

    def describe_execution(self, report: ExecutionReport) -> str:
        if not report.executed:
            return "No trades were sent. Your portfolio stayed in protective hold state."
        sweep_orders = [order for order in report.orders if order.reason == "cash_sweep"]
        harvest_orders = [
            order
            for order in report.orders
            if order.reason in {"tax_loss_harvest_sell", "tax_loss_harvest_buy"}
        ]
        sweep_clause = ""
        if sweep_orders:
            sweep_total = sum(order.notional for order in sweep_orders)
            sweep_clause = (
                f" Residual cash was swept into SHV (${sweep_total:,.2f}) to avoid idle drag."
            )
        harvest_clause = ""
        if harvest_orders:
            harvest_clause = (
                f" Tax-loss harvesting completed across {len(harvest_orders) // 2} candidate set(s)."
            )
        return (
            f"Your portfolio was rebalanced across {len(report.orders)} trades. "
            "We tightened the mix back to your target and kept cash in reserve for near-term flexibility."
            f"{sweep_clause}{harvest_clause}"
        )
