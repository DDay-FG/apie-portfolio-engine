from __future__ import annotations

import json
import unittest
from datetime import UTC, date, datetime

import httpx

from app.providers.plaid_sandbox import PlaidSandboxProvider


class PlaidSandboxProviderTests(unittest.TestCase):
    def test_connect_exchanges_public_token_and_summarizes_transactions(self) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.url.path)
            if request.url.path == "/sandbox/public_token/create":
                return httpx.Response(200, json={"public_token": "public-sandbox-123"})
            if request.url.path == "/item/public_token/exchange":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "access-sandbox-123",
                        "item_id": "item-sandbox-123",
                    },
                )
            if request.url.path == "/transactions/get":
                return httpx.Response(
                    200,
                    json={
                        "accounts": [
                            {
                                "account_id": "acc-1",
                                "balances": {"current": 12000},
                                "type": "depository",
                                "subtype": "checking",
                            },
                            {
                                "account_id": "acc-2",
                                "balances": {"current": 8000},
                                "type": "depository",
                                "subtype": "savings",
                            },
                        ],
                        "transactions": [
                            {"amount": -5000, "date": "2026-01-15"},
                            {"amount": -5100, "date": "2026-02-15"},
                            {"amount": -5200, "date": "2026-03-15"},
                            {"amount": 3100, "date": "2026-01-10"},
                            {"amount": 3300, "date": "2026-02-10"},
                            {"amount": 3200, "date": "2026-03-10"},
                        ],
                    },
                )
            raise AssertionError(f"Unexpected path: {request.url.path}")

        provider = PlaidSandboxProvider(
            client_id="plaid-client",
            secret="plaid-secret",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            institution_id="ins_109508",
            now_fn=lambda: datetime(2026, 3, 18, tzinfo=UTC),
        )

        connection = provider.connect()

        self.assertEqual(
            calls,
            [
                "/sandbox/public_token/create",
                "/item/public_token/exchange",
                "/transactions/get",
            ],
        )
        self.assertEqual(connection.provider_name, "plaid")
        self.assertEqual(connection.external_item_id, "item-sandbox-123")
        self.assertGreater(connection.cash_flow_summary.monthly_income, 5000)
        self.assertGreater(connection.cash_flow_summary.monthly_spending, 3000)
        self.assertGreater(connection.cash_flow_summary.savings_rate, 0.2)
        self.assertGreater(connection.cash_flow_summary.cash_buffer_months, 4)
        self.assertEqual(len(connection.analytics_payload["accounts"]), 2)
        self.assertEqual(len(connection.analytics_payload["transactions"]), 6)
        self.assertEqual(
            connection.analytics_payload["transactions"][0]["direction"],
            "inflow",
        )

    def test_connect_uses_transactions_window_for_request(self) -> None:
        captured_body: dict[str, object] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/sandbox/public_token/create":
                return httpx.Response(200, json={"public_token": "public-sandbox-123"})
            if request.url.path == "/item/public_token/exchange":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "access-sandbox-123",
                        "item_id": "item-sandbox-123",
                    },
                )
            if request.url.path == "/transactions/get":
                captured_body.update(json.loads(request.content))
                return httpx.Response(200, json={"accounts": [], "transactions": []})
            raise AssertionError(f"Unexpected path: {request.url.path}")

        provider = PlaidSandboxProvider(
            client_id="plaid-client",
            secret="plaid-secret",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            days_requested=120,
            now_fn=lambda: datetime(2026, 3, 18, tzinfo=UTC),
        )

        provider.connect()

        self.assertEqual(captured_body["start_date"], date(2025, 11, 18).isoformat())
        self.assertEqual(captured_body["end_date"], "2026-03-18")

    def test_connect_retries_when_transactions_product_is_not_ready(self) -> None:
        calls: list[str] = []
        sleep_calls: list[float] = []
        transaction_attempts = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal transaction_attempts
            calls.append(request.url.path)
            if request.url.path == "/sandbox/public_token/create":
                return httpx.Response(200, json={"public_token": "public-sandbox-123"})
            if request.url.path == "/item/public_token/exchange":
                return httpx.Response(
                    200,
                    json={
                        "access_token": "access-sandbox-123",
                        "item_id": "item-sandbox-123",
                    },
                )
            if request.url.path == "/transactions/get":
                transaction_attempts += 1
                if transaction_attempts == 1:
                    return httpx.Response(
                        400,
                        json={
                            "error_code": "PRODUCT_NOT_READY",
                            "error_type": "ITEM_ERROR",
                        },
                    )
                return httpx.Response(200, json={"accounts": [], "transactions": []})
            raise AssertionError(f"Unexpected path: {request.url.path}")

        provider = PlaidSandboxProvider(
            client_id="plaid-client",
            secret="plaid-secret",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            now_fn=lambda: datetime(2026, 3, 18, tzinfo=UTC),
            sleep_fn=sleep_calls.append,
        )

        provider.connect()

        self.assertEqual(calls.count("/transactions/get"), 2)
        self.assertEqual(sleep_calls, [1.0])


if __name__ == "__main__":
    unittest.main()
