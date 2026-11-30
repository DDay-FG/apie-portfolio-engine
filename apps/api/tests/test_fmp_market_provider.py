from __future__ import annotations

import unittest
from datetime import UTC, datetime

import httpx

from app.providers.base import (
    MarketProviderAuthError,
    MarketProviderDataError,
)
from app.providers.fmp_market import FMPMarketProvider
from app.providers.market_catalog import SUPPORTED_ETF_SYMBOLS


class FMPMarketProviderTests(unittest.TestCase):
    def _build_payload(self, timestamp: int) -> list[dict[str, object]]:
        prices = {
            "VTI": 301.12,
            "QQQ": 510.34,
            "VXUS": 64.45,
            "BND": 73.11,
            "TIP": 109.04,
            "SHV": 110.51,
            "VNQ": 85.73,
            "ITOT": 133.22,
            "VUG": 389.14,
            "IXUS": 71.02,
            "AGG": 98.88,
            "SCHP": 52.74,
            "SGOV": 100.41,
            "SCHH": 22.16,
        }
        return [
            {
                "symbol": symbol,
                "price": prices[symbol],
                "timestamp": timestamp,
                "changePercentage": 0.25,
            }
            for symbol in SUPPORTED_ETF_SYMBOLS
        ]

    def test_get_quotes_maps_batch_quote_response_into_domain_quotes(self) -> None:
        seen: dict[str, object] = {}
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        payload = self._build_payload(timestamp)

        def handler(request: httpx.Request) -> httpx.Response:
            seen["path"] = request.url.path
            seen["params"] = dict(request.url.params)
            return httpx.Response(200, json=payload)

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes()

        self.assertEqual(seen["path"], "/stable/batch-quote")
        self.assertEqual(
            seen["params"],
            {
                "symbols": ",".join(SUPPORTED_ETF_SYMBOLS),
                "apikey": "test-key",
            },
        )
        self.assertEqual(sorted(quotes.keys()), sorted(SUPPORTED_ETF_SYMBOLS))
        self.assertEqual(quotes["VTI"].price, 301.12)
        self.assertEqual(quotes["VTI"].sector, "US Equity")
        self.assertEqual(quotes["VTI"].quality_flag, "fresh")
        self.assertFalse(quotes["VTI"].is_stale)

    def test_get_quotes_marks_quotes_delayed_before_they_turn_stale(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 11, 56, tzinfo=UTC).timestamp())
        payload = self._build_payload(timestamp)

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes()

        self.assertEqual(quotes["VTI"].quality_flag, "delayed")
        self.assertFalse(quotes["VTI"].is_stale)

    def test_get_quotes_can_force_stale_override(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        payload = self._build_payload(timestamp)

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes("stale")

        self.assertTrue(all(quote.is_stale for quote in quotes.values()))
        self.assertTrue(all(quote.quality_flag == "stale" for quote in quotes.values()))
        self.assertTrue(all(quote.source_latency_ms == 9_500 for quote in quotes.values()))

    def test_get_quotes_can_force_shock_override(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        payload = self._build_payload(timestamp)

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes("shock")

        self.assertEqual(quotes["VTI"].price, 256.3)
        self.assertEqual(quotes["QQQ"].price, 451.1)
        self.assertEqual(quotes["VXUS"].price, 58.4)
        self.assertEqual(quotes["VTI"].quality_flag, "volatile")
        self.assertEqual(quotes["QQQ"].quality_flag, "volatile")

    def test_get_quotes_ignores_unknown_symbols_from_fmp_payload(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        payload = self._build_payload(timestamp) + [
            {"symbol": "SNPV", "price": 18.42, "timestamp": timestamp}
        ]

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes()

        self.assertNotIn("SNPV", quotes)
        self.assertEqual(sorted(quotes.keys()), sorted(SUPPORTED_ETF_SYMBOLS))

    def test_get_quotes_raises_data_error_when_required_symbol_missing(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        payload = [item for item in self._build_payload(timestamp) if item["symbol"] != "TIP"]

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        with self.assertRaisesRegex(MarketProviderDataError, "TIP"):
            provider.get_quotes()

    def test_get_quotes_uses_request_latency_when_timestamp_missing(self) -> None:
        payload = [
            {"symbol": "VTI", "price": 301.12},
            {"symbol": "QQQ", "price": 510.34},
            {"symbol": "VXUS", "price": 64.45},
            {"symbol": "BND", "price": 73.11},
            {"symbol": "TIP", "price": 109.04},
            {"symbol": "SHV", "price": 110.51},
            {"symbol": "VNQ", "price": 85.73},
            {"symbol": "ITOT", "price": 133.22},
            {"symbol": "VUG", "price": 389.14},
            {"symbol": "IXUS", "price": 71.02},
            {"symbol": "AGG", "price": 98.88},
            {"symbol": "SCHP", "price": 52.74},
            {"symbol": "SGOV", "price": 100.41},
            {"symbol": "SCHH", "price": 22.16},
        ]

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        quotes = provider.get_quotes()

        self.assertFalse(quotes["VTI"].is_stale)
        self.assertEqual(quotes["VTI"].quality_flag, "fresh")
        self.assertGreaterEqual(quotes["VTI"].source_latency_ms, 0)

    def test_get_quotes_returns_cached_stale_quotes_on_retryable_upstream_error(self) -> None:
        timestamp = int(datetime(2026, 3, 18, 12, 0, tzinfo=UTC).timestamp())
        calls = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(200, json=self._build_payload(timestamp))
            return httpx.Response(429, json={"Error Message": "rate limited"})

        provider = FMPMarketProvider(
            api_key="test-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
            now_fn=lambda: datetime(2026, 3, 18, 12, 10, tzinfo=UTC),
            max_retries=1,
        )

        provider.get_quotes()
        quotes = provider.get_quotes()

        self.assertEqual(calls["count"], 3)
        self.assertTrue(all(quote.is_stale for quote in quotes.values()))
        self.assertTrue(all(quote.quality_flag == "cached" for quote in quotes.values()))

    def test_get_quotes_raises_auth_error_on_403_without_cache(self) -> None:
        provider = FMPMarketProvider(
            api_key="bad-key",
            base_url="https://financialmodelingprep.com/stable",
            client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(403, json={"Error Message": "bad key"})
                )
            ),
            now_fn=lambda: datetime(2026, 3, 18, 12, 0, tzinfo=UTC),
        )

        with self.assertRaisesRegex(MarketProviderAuthError, "FMP"):
            provider.get_quotes()


if __name__ == "__main__":
    unittest.main()
