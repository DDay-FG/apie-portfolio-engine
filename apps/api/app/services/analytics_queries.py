from __future__ import annotations

from typing import Protocol

import httpx


class AnalyticsQueryService(Protocol):
    def market_reliability(self, *, limit: int = 20) -> list[dict[str, object]]: ...

    def cashflow_regimes(self, *, limit: int = 20) -> list[dict[str, object]]: ...

    def tlh_summary(self, *, limit: int = 20) -> list[dict[str, object]]: ...

    def rebalance_priority(self, *, limit: int = 20) -> list[dict[str, object]]: ...

    def close(self) -> None: ...


class NoopAnalyticsQueryService:
    def _raise(self) -> None:
        raise RuntimeError("Analytics query service is not enabled.")

    def market_reliability(self, *, limit: int = 20) -> list[dict[str, object]]:
        del limit
        self._raise()

    def cashflow_regimes(self, *, limit: int = 20) -> list[dict[str, object]]:
        del limit
        self._raise()

    def tlh_summary(self, *, limit: int = 20) -> list[dict[str, object]]:
        del limit
        self._raise()

    def rebalance_priority(self, *, limit: int = 20) -> list[dict[str, object]]:
        del limit
        self._raise()

    def close(self) -> None:
        return


class ClickHouseAnalyticsQueryService:
    def __init__(
        self,
        *,
        base_url: str,
        database: str,
        user: str = "default",
        password: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.database = database
        self.user = user
        self.password = password or ""
        self._client = client or httpx.Client(timeout=10.0)

    def market_reliability(self, *, limit: int = 20) -> list[dict[str, object]]:
        query = f"""
        SELECT
            provider_name,
            symbol,
            sample_count,
            stale_rate,
            delayed_rate,
            cached_rate,
            avg_latency_ms,
            reliability_score
        FROM {self.database}.serving_market_reliability_current
        ORDER BY stale_rate DESC, avg_latency_ms DESC, symbol ASC
        LIMIT {self._bounded_limit(limit)}
        """
        return self._query_rows(query)

    def cashflow_regimes(self, *, limit: int = 20) -> list[dict[str, object]]:
        query = f"""
        SELECT
            household_id,
            inflow_30d,
            outflow_30d,
            inflow_baseline_30d,
            outflow_baseline_30d,
            income_delta_pct,
            spending_delta_pct,
            linked_transaction_count,
            last_transaction_date
        FROM {self.database}.serving_cashflow_regime_current
        ORDER BY abs(spending_delta_pct) DESC, abs(income_delta_pct) DESC, household_id ASC
        LIMIT {self._bounded_limit(limit)}
        """
        return self._query_rows(query)

    def tlh_summary(self, *, limit: int = 20) -> list[dict[str, object]]:
        query = f"""
        SELECT
            household_id,
            latest_rebalance_id,
            candidate_count,
            harvestable_candidate_count,
            blocked_candidate_count,
            harvestable_loss_amount,
            top_loss_symbol,
            top_replacement_symbol,
            near_expiry_wash_count
        FROM {self.database}.serving_household_tlh_summary_current
        ORDER BY harvestable_loss_amount DESC, candidate_count DESC, household_id ASC
        LIMIT {self._bounded_limit(limit)}
        """
        return self._query_rows(query)

    def rebalance_priority(self, *, limit: int = 20) -> list[dict[str, object]]:
        query = f"""
        SELECT
            household_id,
            risk_bucket,
            total_value,
            latest_rebalance_id,
            latest_drift_score,
            latest_hold_reason,
            harvestable_loss_amount,
            harvestable_candidate_count,
            near_expiry_wash_count,
            income_delta_pct,
            spending_delta_pct,
            quote_reliability_score,
            priority_score,
            priority_reason
        FROM {self.database}.serving_rebalance_priority_current
        ORDER BY priority_score DESC, harvestable_loss_amount DESC, household_id ASC
        LIMIT {self._bounded_limit(limit)}
        """
        return self._query_rows(query)

    def close(self) -> None:
        self._client.close()

    def _query_rows(self, sql: str) -> list[dict[str, object]]:
        response = self._client.post(
            f"{self.base_url}/",
            params={"wait_end_of_query": "1"},
            content=(sql.strip() + "\nFORMAT JSON").encode("utf-8"),
            auth=(self.user, self.password),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
        response.raise_for_status()
        payload = response.json()
        return list(payload.get("data", []))

    @staticmethod
    def _bounded_limit(value: int) -> int:
        return max(1, min(int(value), 100))
