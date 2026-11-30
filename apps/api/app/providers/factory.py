from __future__ import annotations

import os
from urllib.parse import urlparse

from app.config import get_env_float, get_env_int, load_branch_env
from app.providers.base import MarketProvider
from app.providers.demo_market import DemoMarketProvider


def validate_fmp_base_url(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    host = parsed.hostname or ""
    is_official_fmp_host = host == "financialmodelingprep.com" or host.endswith(
        ".financialmodelingprep.com"
    )

    if parsed.scheme != "https":
        raise RuntimeError("FMP_BASE_URL must use https.")
    if not is_official_fmp_host:
        raise RuntimeError(
            "FMP_BASE_URL must point to an approved Financial Modeling Prep host."
        )

    return base_url


def create_market_provider() -> MarketProvider:
    load_branch_env()
    provider_name = os.getenv("MARKET_PROVIDER", "demo").strip().lower()

    if provider_name in {"", "demo"}:
        return DemoMarketProvider()

    if provider_name == "fmp":
        api_key = os.getenv("FMP_API_KEY")
        if not api_key:
            raise RuntimeError("FMP_API_KEY is required when MARKET_PROVIDER=fmp")
        base_url = validate_fmp_base_url(
            os.getenv(
                "FMP_BASE_URL",
                "https://financialmodelingprep.com/stable",
            )
        )

        from app.providers.fmp_market import FMPMarketProvider

        return FMPMarketProvider(
            api_key=api_key,
            base_url=base_url,
            request_timeout_seconds=get_env_float(
                "FMP_REQUEST_TIMEOUT_SECONDS",
                5.0,
            ),
            max_retries=get_env_int("FMP_MAX_RETRIES", 2),
            retry_backoff_seconds=get_env_float(
                "FMP_RETRY_BACKOFF_SECONDS",
                0.25,
            ),
        )

    raise RuntimeError(f"Unknown MARKET_PROVIDER: {provider_name}")
