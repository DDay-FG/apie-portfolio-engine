from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.domain.models import CashFlowSummary, ProviderConnection, QuoteBatch
from app.services.analytics_sink import ClickHouseAnalyticsSink
from app.services.portfolio import PortfolioService


class ClickHouseAnalyticsSinkTests(unittest.TestCase):
    def test_ensure_schema_bootstraps_template_with_database_name(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(200, text="")

        with tempfile.TemporaryDirectory() as temp_dir:
            ddl_path = Path(temp_dir) / "001_sidecar.sql"
            ddl_path.write_text("CREATE DATABASE IF NOT EXISTS {{CLICKHOUSE_DATABASE}};")
            sink = ClickHouseAnalyticsSink(
                base_url="http://clickhouse:8123",
                database="apie_demo",
                client=httpx.Client(transport=httpx.MockTransport(handler)),
                ddl_path=ddl_path,
            )

            sink.ensure_schema()

        self.assertEqual(len(captured_requests), 1)
        self.assertNotIn("multiquery=1", str(captured_requests[0].url))
        self.assertIn(
            "CREATE DATABASE IF NOT EXISTS apie_demo",
            captured_requests[0].content.decode("utf-8"),
        )

    def test_emit_quote_batch_writes_json_each_row_payload(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(200, text="")

        snapshot = PortfolioService().seed_portfolio("stable_saver")
        batch = QuoteBatch(
            batch_id="quote-1",
            household_id=snapshot.household_id,
            provider_name="demo",
            requested_state="fresh",
            effective_state="fresh",
            market_clock_policy="strict",
            scenario_name=None,
            quotes=snapshot.quotes,
            validation={"approved": True},
            created_at=datetime.now(UTC),
        )
        sink = ClickHouseAnalyticsSink(
            base_url="http://clickhouse:8123",
            database="apie",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            ddl_path=Path(__file__),
        )

        sink.emit_quote_batch(batch)

        body = captured_requests[0].content.decode("utf-8")
        lines = body.splitlines()
        self.assertEqual(
            lines[0],
            "INSERT INTO apie.raw_market_quote_events FORMAT JSONEachRow",
        )
        rows = [json.loads(line) for line in lines[1:]]
        self.assertEqual(len(rows), len(snapshot.quotes))
        self.assertTrue(all(row["provider_name"] == "demo" for row in rows))
        self.assertIn("async_insert=1", str(captured_requests[0].url))

    def test_emit_provider_connection_writes_transaction_rows_when_available(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(200, text="")

        connection = ProviderConnection(
            connection_id="plaid-123",
            provider_name="plaid",
            status="connected",
            external_item_id="item-123",
            metadata={"institution_id": "ins_109508"},
            cash_flow_summary=CashFlowSummary(
                monthly_income=12_000,
                monthly_income_volatility=0.05,
                monthly_spending=6_000,
                monthly_spending_volatility=0.08,
                savings_rate=0.25,
                cash_buffer_months=4.0,
            ),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            analytics_payload={
                "accounts": [
                    {
                        "account_id": "acc-1",
                        "account_type": "depository",
                        "account_subtype": "checking",
                    }
                ],
                "transactions": [
                    {
                        "transaction_id": "txn-1",
                        "account_id": "acc-1",
                        "posted_date": "2026-03-18",
                        "authorized_date": "2026-03-17",
                        "pending": False,
                        "direction": "outflow",
                        "amount": 42.5,
                        "iso_currency": "USD",
                        "merchant_name": "Coffee Shop",
                        "merchant_id": "merchant-1",
                        "primary_category": "FOOD_AND_DRINK",
                        "detailed_category": "COFFEE",
                        "payment_channel": "in store",
                    }
                ],
            },
        )
        sink = ClickHouseAnalyticsSink(
            base_url="http://clickhouse:8123",
            database="apie",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            ddl_path=Path(__file__),
        )

        sink.emit_provider_connection(household_id="household-1", connection=connection)

        body = captured_requests[0].content.decode("utf-8")
        lines = body.splitlines()
        self.assertEqual(
            lines[0],
            "INSERT INTO apie.state_bank_transaction_current FORMAT JSONEachRow",
        )
        row = json.loads(lines[1])
        self.assertEqual(row["household_id"], "household-1")
        self.assertEqual(row["transaction_id"], "txn-1")
        self.assertEqual(row["account_type"], "depository")


if __name__ == "__main__":
    unittest.main()
