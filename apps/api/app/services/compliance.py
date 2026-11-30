from __future__ import annotations

from app.domain.models import ComplianceDecision, RebalancePreview


class ComplianceService:
    def evaluate(self, preview: RebalancePreview) -> ComplianceDecision:
        checks = {
            "quotes_fresh": preview.quote_state in {"fresh", "shock"},
            "orders_present": len(preview.orders) > 0,
            "drift_material": preview.drift_score >= 0.02,
            "tax_harvest_ready": any(
                candidate.blocked_reason is None
                for candidate in preview.harvest_candidates
            ),
        }

        if preview.quote_state == "stale":
            return ComplianceDecision(
                approved=False,
                hold_reason="stale_market_data",
                checks=checks,
            )

        if preview.blocked_reasons:
            return ComplianceDecision(
                approved=False,
                hold_reason=preview.blocked_reasons[0],
                checks=checks,
            )

        if not checks["orders_present"]:
            return ComplianceDecision(
                approved=False,
                hold_reason="no_material_drift",
                checks=checks,
            )

        return ComplianceDecision(approved=True, hold_reason=None, checks=checks)
