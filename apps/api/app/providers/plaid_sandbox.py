from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import mean, pstdev
import time
from uuid import uuid4

import httpx

from app.domain.models import CashFlowSummary, ProviderConnection
from app.providers.bank_base import BankProvider


class PlaidSandboxProvider(BankProvider):
    provider_name = "plaid"

    def __init__(
        self,
        *,
        client_id: str,
        secret: str,
        base_url: str = "https://sandbox.plaid.com",
        institution_id: str = "ins_109508",
        username: str = "user_transactions_dynamic",
        password: str = "pass_good",
        days_requested: int = 180,
        product_ready_retries: int = 5,
        product_ready_retry_seconds: float = 1.0,
        client: httpx.Client | None = None,
        now_fn=None,
        sleep_fn=None,
    ) -> None:
        self.client_id = client_id
        self.secret = secret
        self.base_url = base_url.rstrip("/")
        self.institution_id = institution_id
        self.username = username
        self.password = password
        self.days_requested = days_requested
        self.product_ready_retries = product_ready_retries
        self.product_ready_retry_seconds = product_ready_retry_seconds
        self._client = client or httpx.Client()
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._sleep_fn = sleep_fn or time.sleep

    def list_options(self) -> list[dict[str, object]]:
        return [
            {
                "key": "plaid_sandbox",
                "label": "Plaid Sandbox",
                "institution_id": self.institution_id,
            }
        ]

    def connect(self, *, persona: str | None = None, **kwargs) -> ProviderConnection:
        del persona
        del kwargs
        public_token = self._create_public_token()
        exchange_payload = self._post(
            "/item/public_token/exchange",
            {"public_token": public_token},
        )
        access_token = exchange_payload["access_token"]
        item_id = exchange_payload.get("item_id")
        transactions_payload = self._fetch_transactions(access_token)
        summary = self._summarize_transactions(
            transactions=transactions_payload.get("transactions", []),
            accounts=transactions_payload.get("accounts", []),
        )
        now = self._now_fn()
        return ProviderConnection(
            connection_id=f"plaid-{uuid4().hex[:10]}",
            provider_name=self.provider_name,
            status="connected",
            external_item_id=item_id,
            metadata={
                "institution_id": self.institution_id,
                "transactions_count": len(transactions_payload.get("transactions", [])),
            },
            cash_flow_summary=summary,
            created_at=now,
            updated_at=now,
            analytics_payload=self._build_analytics_payload(
                transactions=transactions_payload.get("transactions", []),
                accounts=transactions_payload.get("accounts", []),
            ),
        )

    def _create_public_token(self) -> str:
        start_date = (self._now_fn().date() - timedelta(days=self.days_requested)).isoformat()
        end_date = self._now_fn().date().isoformat()
        payload = self._post(
            "/sandbox/public_token/create",
            {
                "institution_id": self.institution_id,
                "initial_products": ["transactions"],
                "options": {
                    "override_username": self.username,
                    "override_password": self.password,
                    "transactions": {
                        "start_date": start_date,
                        "end_date": end_date,
                    },
                },
            },
        )
        return payload["public_token"]

    def _fetch_transactions(self, access_token: str) -> dict[str, object]:
        start_date = (self._now_fn().date() - timedelta(days=self.days_requested)).isoformat()
        end_date = self._now_fn().date().isoformat()
        payload = {
            "access_token": access_token,
            "start_date": start_date,
            "end_date": end_date,
        }
        for attempt in range(self.product_ready_retries + 1):
            try:
                return self._post("/transactions/get", payload)
            except httpx.HTTPStatusError as exc:
                if (
                    self._extract_plaid_error_code(exc.response) != "PRODUCT_NOT_READY"
                    or attempt >= self.product_ready_retries
                ):
                    raise
                self._sleep_fn(self.product_ready_retry_seconds)
        raise RuntimeError("Plaid transactions were not ready after retry attempts.")

    def _post(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        response = self._client.post(
            f"{self.base_url}{path}",
            json={
                "client_id": self.client_id,
                "secret": self.secret,
                **payload,
            },
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _extract_plaid_error_code(response: httpx.Response) -> str | None:
        try:
            payload = response.json()
        except ValueError:
            return None
        return payload.get("error_code")

    def _summarize_transactions(
        self,
        *,
        transactions: list[dict[str, object]],
        accounts: list[dict[str, object]],
    ) -> CashFlowSummary:
        monthly_income: dict[str, float] = defaultdict(float)
        monthly_spending: dict[str, float] = defaultdict(float)

        for transaction in transactions:
            amount = float(transaction.get("amount", 0.0))
            transaction_date = str(transaction.get("date"))
            month_key = transaction_date[:7]
            if amount < 0:
                monthly_income[month_key] += abs(amount)
            else:
                monthly_spending[month_key] += amount

        income_values = list(monthly_income.values()) or [0.0]
        spending_values = list(monthly_spending.values()) or [0.0]
        average_income = mean(income_values)
        average_spending = mean(spending_values)
        income_volatility = (
            pstdev(income_values) / average_income
            if len(income_values) > 1 and average_income > 0
            else 0.0
        )
        spending_volatility = (
            pstdev(spending_values) / average_spending
            if len(spending_values) > 1 and average_spending > 0
            else 0.0
        )
        savings_rate = (
            max((average_income - average_spending) / average_income, 0.0)
            if average_income > 0
            else 0.0
        )
        depository_balance = sum(
            max(float((account.get("balances") or {}).get("current") or 0.0), 0.0)
            for account in accounts
            if account.get("type") == "depository"
        )
        cash_buffer_months = (
            depository_balance / average_spending if average_spending > 0 else 12.0
        )

        return CashFlowSummary(
            monthly_income=round(average_income, 2),
            monthly_income_volatility=round(income_volatility, 4),
            monthly_spending=round(average_spending, 2),
            monthly_spending_volatility=round(spending_volatility, 4),
            savings_rate=round(savings_rate, 4),
            cash_buffer_months=round(cash_buffer_months, 2),
            narrative=(
                f"Plaid Sandbox summary based on {len(transactions)} transactions across "
                f"{len(accounts)} linked accounts."
            ),
        )

    def _build_analytics_payload(
        self,
        *,
        transactions: list[dict[str, object]],
        accounts: list[dict[str, object]],
    ) -> dict[str, object]:
        normalized_accounts = [
            {
                "account_id": str(account.get("account_id", "")),
                "account_type": str(account.get("type", "")),
                "account_subtype": str(account.get("subtype", "")),
                "current_balance": float(
                    ((account.get("balances") or {}).get("current") or 0.0)
                ),
            }
            for account in accounts
        ]
        normalized_transactions = []
        for index, transaction in enumerate(transactions):
            amount = float(transaction.get("amount", 0.0))
            personal_finance_category = transaction.get("personal_finance_category") or {}
            categories = list(transaction.get("category") or [])
            normalized_transactions.append(
                {
                    "transaction_id": str(
                        transaction.get("transaction_id")
                        or f"synthetic-{index}-{transaction.get('date', '1970-01-01')}"
                    ),
                    "account_id": str(transaction.get("account_id", "")),
                    "posted_date": str(transaction.get("date", "1970-01-01")),
                    "authorized_date": str(
                        transaction.get("authorized_date") or "1970-01-01"
                    ),
                    "pending": bool(transaction.get("pending", False)),
                    "direction": "inflow" if amount < 0 else "outflow",
                    "amount": round(abs(amount), 2),
                    "iso_currency": str(
                        transaction.get("iso_currency_code") or "USD"
                    ),
                    "merchant_name": str(transaction.get("merchant_name") or ""),
                    "merchant_id": str(transaction.get("merchant_entity_id") or ""),
                    "primary_category": str(
                        personal_finance_category.get("primary")
                        or (categories[0] if categories else "")
                    ),
                    "detailed_category": str(
                        personal_finance_category.get("detailed")
                        or (categories[1] if len(categories) > 1 else "")
                    ),
                    "payment_channel": str(transaction.get("payment_channel") or ""),
                }
            )
        return {
            "accounts": normalized_accounts,
            "transactions": normalized_transactions,
        }
