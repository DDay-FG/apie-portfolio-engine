from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

import httpx

from app.domain.models import PortfolioSnapshot, ProviderConnection, QuoteBatch, RebalanceRun
from app.providers.market_catalog import ETF_QUOTE_METADATA, TLH_REPLACEMENT_MAP


class AnalyticsSink(Protocol):
    def ensure_schema(self) -> None: ...

    def seed_reference_data(self) -> None: ...

    def close(self) -> None: ...

    def emit_household_snapshot(self, snapshot: PortfolioSnapshot) -> None: ...

    def emit_provider_connection(
        self, *, household_id: str, connection: ProviderConnection
    ) -> None: ...

    def emit_quote_batch(self, batch: QuoteBatch) -> None: ...

    def emit_rebalance_run(
        self,
        *,
        run: RebalanceRun,
        market_provider: str,
        bank_provider: str,
    ) -> None: ...


class NoopAnalyticsSink:
    def ensure_schema(self) -> None:
        return

    def seed_reference_data(self) -> None:
        return

    def emit_household_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        del snapshot

    def emit_provider_connection(
        self, *, household_id: str, connection: ProviderConnection
    ) -> None:
        del household_id
        del connection

    def emit_quote_batch(self, batch: QuoteBatch) -> None:
        del batch

    def emit_rebalance_run(
        self,
        *,
        run: RebalanceRun,
        market_provider: str,
        bank_provider: str,
    ) -> None:
        del run
        del market_provider
        del bank_provider

    def close(self) -> None:
        return


class ClickHouseAnalyticsSink:
    def __init__(
        self,
        *,
        base_url: str,
        database: str,
        user: str = "default",
        password: str | None = None,
        client: httpx.Client | None = None,
        ddl_path: Path | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.database = database
        self.user = user
        self.password = password or ""
        self._client = client or httpx.Client(timeout=10.0)
        self.ddl_path = ddl_path or (
            Path(__file__).resolve().parents[1]
            / "analytics"
            / "clickhouse"
            / "ddl"
            / "001_sidecar.sql"
        )

    def ensure_schema(self) -> None:
        ddl = self.ddl_path.read_text().replace("{{CLICKHOUSE_DATABASE}}", self.database)
        for statement in self._split_statements(ddl):
            self._post_sql(statement)

    def close(self) -> None:
        self._client.close()

    def seed_reference_data(self) -> None:
        now = self._format_datetime(datetime.now(UTC))
        rows = []
        asset_class_map = {
            "US Equity": "Equity",
            "Growth": "Equity",
            "International": "Equity",
            "Bonds": "Fixed Income",
            "Inflation": "Fixed Income",
            "Cash": "Cash",
            "Real Assets": "Real Estate",
        }
        for symbol, metadata in ETF_QUOTE_METADATA.items():
            rows.append(
                {
                    "as_of": now,
                    "symbol": symbol,
                    "asset_class": asset_class_map.get(metadata["sector"], metadata["sector"]),
                    "sector": metadata["sector"],
                    "replacement_symbol": TLH_REPLACEMENT_MAP.get(symbol, ""),
                    "is_primary": symbol not in TLH_REPLACEMENT_MAP.values(),
                }
            )
        self._insert_rows("ref_symbol_catalog", rows)

    def emit_household_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        as_of = self._format_datetime(snapshot.updated_at)
        self._insert_rows(
            "state_household_profile_current",
            [
                {
                    "as_of": as_of,
                    "household_id": snapshot.household_id,
                    "persona": snapshot.persona,
                    "bank_provider": snapshot.bank_provider,
                    "goal_name": snapshot.goal.name,
                    "risk_bucket": snapshot.risk_profile.bucket,
                    "total_value": snapshot.total_value,
                    "cash": snapshot.cash,
                    "cash_buffer_months": snapshot.risk_profile.cash_buffer_months,
                    "held_away_symbols": snapshot.held_away_symbols,
                    "tax_lot_count": len(snapshot.tax_lots),
                    "open_wash_window_count": len(snapshot.wash_sale_windows),
                }
            ],
        )
        self._insert_rows(
            "state_tax_lot_current",
            [
                {
                    "version_ts": as_of,
                    "household_id": snapshot.household_id,
                    "lot_id": lot.lot_id,
                    "account_id": lot.account_id,
                    "account_tax_status": lot.account_tax_status,
                    "symbol": lot.symbol,
                    "shares": lot.shares,
                    "cost_basis": lot.cost_basis,
                    "opened_date": self._format_date(lot.opened_at),
                    "status": lot.status,
                    "realized_gain_loss": lot.realized_gain_loss,
                    "unrealized_gain_loss": lot.unrealized_gain_loss,
                    "last_mark_price": lot.last_mark_price,
                }
                for lot in snapshot.tax_lots
            ],
        )
        self._insert_rows(
            "state_wash_sale_window_current",
            [
                {
                    "version_ts": as_of,
                    "household_id": snapshot.household_id,
                    "window_id": window.window_id,
                    "sell_symbol": window.symbol,
                    "replacement_symbol": window.replacement_symbol,
                    "opened_date": self._format_date(window.opened_at),
                    "expires_date": self._format_date(window.expires_at),
                    "reason": window.reason,
                }
                for window in snapshot.wash_sale_windows
            ],
        )

    def emit_provider_connection(
        self, *, household_id: str, connection: ProviderConnection
    ) -> None:
        payload = connection.analytics_payload
        transactions = payload.get("transactions") or []
        accounts = payload.get("accounts") or []
        if not transactions:
            return

        account_lookup = {
            account.get("account_id", ""): {
                "account_type": account.get("account_type", ""),
                "account_subtype": account.get("account_subtype", ""),
            }
            for account in accounts
        }
        version_ts = self._format_datetime(connection.updated_at)
        rows = []
        for transaction in transactions:
            account_id = str(transaction.get("account_id", ""))
            account_meta = account_lookup.get(account_id, {})
            rows.append(
                {
                    "version_ts": version_ts,
                    "household_id": household_id,
                    "item_id": connection.external_item_id or "",
                    "account_id": account_id,
                    "account_type": account_meta.get("account_type", ""),
                    "account_subtype": account_meta.get("account_subtype", ""),
                    "transaction_id": str(transaction.get("transaction_id", "")),
                    "posted_date": str(transaction.get("posted_date", "1970-01-01")),
                    "authorized_date": str(
                        transaction.get("authorized_date", "1970-01-01")
                    ),
                    "pending": bool(transaction.get("pending", False)),
                    "direction": str(transaction.get("direction", "outflow")),
                    "amount": float(transaction.get("amount", 0.0)),
                    "iso_currency": str(transaction.get("iso_currency", "USD")),
                    "merchant_name": str(transaction.get("merchant_name", "")),
                    "merchant_id": str(transaction.get("merchant_id", "")),
                    "primary_category": str(transaction.get("primary_category", "")),
                    "detailed_category": str(transaction.get("detailed_category", "")),
                    "payment_channel": str(transaction.get("payment_channel", "")),
                    "raw_json": transaction.get("raw_json", {}),
                }
            )
        self._insert_rows("state_bank_transaction_current", rows)

    def emit_quote_batch(self, batch: QuoteBatch) -> None:
        fetched_at = self._format_datetime(batch.created_at)
        rows = []
        for symbol, quote in batch.quotes.items():
            rows.append(
                {
                    "fetched_at": fetched_at,
                    "provider_name": batch.provider_name,
                    "market_clock_policy": batch.market_clock_policy,
                    "quote_state_requested": batch.requested_state,
                    "quote_state_effective": batch.effective_state,
                    "batch_key": batch.batch_id,
                    "household_id": batch.household_id or "",
                    "symbol": symbol,
                    "sector": quote.sector,
                    "price": quote.price,
                    "spread_bps": round(quote.spread_pct * 10_000),
                    "quality_flag": quote.quality_flag,
                    "is_stale": quote.is_stale,
                    "source_latency_ms": quote.source_latency_ms,
                }
            )
        self._insert_rows("raw_market_quote_events", rows)

    def emit_rebalance_run(
        self,
        *,
        run: RebalanceRun,
        market_provider: str,
        bank_provider: str,
    ) -> None:
        created_at = self._format_datetime(run.created_at)
        approved_candidates = [
            candidate
            for candidate in run.preview.harvest_candidates
            if candidate.blocked_reason is None
        ]
        self._insert_rows(
            "raw_rebalance_run_events",
            [
                {
                    "created_at": created_at,
                    "household_id": run.household_id,
                    "rebalance_id": run.rebalance_id,
                    "event_kind": run.mode,
                    "market_provider": market_provider,
                    "bank_provider": bank_provider,
                    "market_clock_policy": run.market_clock_policy,
                    "scenario_name": run.scenario_name or "",
                    "quote_state": run.preview.quote_state,
                    "decision_approved": run.decision.approved,
                    "hold_reason": run.decision.hold_reason or "",
                    "risk_bucket": run.preview.risk_bucket,
                    "optimizer_level": run.preview.optimizer_level,
                    "optimizer_requested_level": run.preview.optimizer_requested_level,
                    "optimizer_fallback_reason": (
                        run.preview.optimizer_fallback_reason or ""
                    ),
                    "drift_score": run.preview.drift_score,
                    "current_value": run.preview.current_value,
                    "target_value": run.preview.target_value,
                    "order_count": len(run.preview.orders),
                    "leftover_cash": run.preview.leftover_cash,
                    "harvest_candidate_count": len(run.preview.harvest_candidates),
                    "harvestable_loss_amount": round(
                        sum(candidate.loss_amount for candidate in approved_candidates),
                        2,
                    ),
                    "payload_json": run.to_dict(),
                }
            ],
        )
        self._insert_rows(
            "raw_rebalance_order_events",
            [
                {
                    "created_at": created_at,
                    "household_id": run.household_id,
                    "rebalance_id": run.rebalance_id,
                    "sequence_no": index,
                    "symbol": order.symbol,
                    "action": order.action,
                    "shares": order.shares,
                    "price": order.price,
                    "notional": order.notional,
                    "reason": order.reason,
                }
                for index, order in enumerate(run.preview.orders)
            ],
        )
        self._insert_rows(
            "raw_tlh_candidate_events",
            [
                {
                    "created_at": created_at,
                    "candidate_date": self._format_date(run.created_at.date()),
                    "household_id": run.household_id,
                    "rebalance_id": run.rebalance_id,
                    "lot_id": candidate.lot_id,
                    "account_id": candidate.account_id,
                    "account_tax_status": candidate.account_tax_status,
                    "sell_symbol": candidate.sell_symbol,
                    "replacement_symbol": candidate.replacement_symbol,
                    "shares": candidate.shares,
                    "loss_amount": candidate.loss_amount,
                    "loss_pct_bps": round(candidate.loss_pct * 10_000),
                    "replacement_shares": candidate.replacement_shares,
                    "replacement_notional": candidate.replacement_notional,
                    "blocked_reason": candidate.blocked_reason or "",
                    "narrative": candidate.narrative,
                }
                for candidate in run.preview.harvest_candidates
            ],
        )

    def _insert_rows(self, table_name: str, rows: list[dict[str, object]]) -> None:
        if not rows:
            return
        payload = "\n".join(json.dumps(row, separators=(",", ":")) for row in rows)
        sql = f"INSERT INTO {self.database}.{table_name} FORMAT JSONEachRow\n{payload}"
        self._post_sql(
            sql,
            query_params={
                "async_insert": "1",
                "wait_for_async_insert": "1",
            },
        )

    def _post_sql(
        self,
        sql: str,
        *,
        query_params: dict[str, str] | None = None,
    ) -> None:
        params = {"wait_end_of_query": "1"}
        if query_params:
            params.update(query_params)
        response = self._client.post(
            f"{self.base_url}/",
            params=params,
            content=sql.encode("utf-8"),
            auth=(self.user, self.password),
            headers={"Content-Type": "text/plain; charset=utf-8"},
        )
        response.raise_for_status()

    @staticmethod
    def _format_datetime(value: datetime) -> str:
        utc_value = value.astimezone(UTC)
        return utc_value.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

    @staticmethod
    def _format_date(value: date) -> str:
        return value.isoformat()

    @staticmethod
    def _split_statements(ddl: str) -> list[str]:
        return [
            statement.strip()
            for statement in ddl.split(";")
            if statement.strip()
        ]
