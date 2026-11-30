from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.providers.demo_market import DemoMarketProvider
from app.providers.fmp_market import FMPMarketProvider


class MarketProviderFactoryTests(unittest.TestCase):
    def test_defaults_to_demo_market_provider(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(os.environ, {}, clear=True), patch(
            "app.providers.factory.load_branch_env"
        ):
            provider = create_market_provider()

        self.assertIsInstance(provider, DemoMarketProvider)

    def test_requires_fmp_api_key_when_fmp_provider_selected(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(os.environ, {"MARKET_PROVIDER": "fmp"}, clear=True), patch(
            "app.providers.factory.load_branch_env"
        ):
            with self.assertRaisesRegex(RuntimeError, "FMP_API_KEY"):
                create_market_provider()

    def test_returns_fmp_provider_when_key_is_present(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(
            os.environ,
            {"MARKET_PROVIDER": "fmp", "FMP_API_KEY": "test-key"},
            clear=True,
        ), patch("app.providers.factory.load_branch_env"):
            provider = create_market_provider()

        self.assertIsInstance(provider, FMPMarketProvider)

    def test_passes_runtime_tuning_env_into_fmp_provider(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(
            os.environ,
            {
                "MARKET_PROVIDER": "fmp",
                "FMP_API_KEY": "test-key",
                "FMP_REQUEST_TIMEOUT_SECONDS": "9.5",
                "FMP_MAX_RETRIES": "4",
                "FMP_RETRY_BACKOFF_SECONDS": "0.75",
            },
            clear=True,
        ), patch("app.providers.factory.load_branch_env"):
            provider = create_market_provider()

        self.assertEqual(provider._request_timeout_seconds, 9.5)
        self.assertEqual(provider._max_retries, 4)
        self.assertEqual(provider._retry_backoff_seconds, 0.75)

    def test_rejects_non_https_fmp_base_url(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(
            os.environ,
            {
                "MARKET_PROVIDER": "fmp",
                "FMP_API_KEY": "test-key",
                "FMP_BASE_URL": "http://financialmodelingprep.com/stable",
            },
            clear=True,
        ), patch("app.providers.factory.load_branch_env"):
            with self.assertRaisesRegex(RuntimeError, "https"):
                create_market_provider()

    def test_rejects_non_fmp_host_override(self) -> None:
        from app.providers.factory import create_market_provider

        with patch.dict(
            os.environ,
            {
                "MARKET_PROVIDER": "fmp",
                "FMP_API_KEY": "test-key",
                "FMP_BASE_URL": "https://example.com/stable",
            },
            clear=True,
        ), patch("app.providers.factory.load_branch_env"):
            with self.assertRaisesRegex(RuntimeError, "approved Financial Modeling Prep"):
                create_market_provider()


if __name__ == "__main__":
    unittest.main()
