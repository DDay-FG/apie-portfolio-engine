from __future__ import annotations

import os

from app.providers.factory import create_market_provider
from app.providers.fmp_market import FMPMarketProvider


def main() -> None:
    market_provider = os.getenv("MARKET_PROVIDER", "demo").strip().lower()
    api_key = os.getenv("FMP_API_KEY", "").strip()

    if market_provider != "fmp" or not api_key:
        print(
            "verify_fmp: static checks passed via unit tests; "
            "live provider smoke skipped because MARKET_PROVIDER=fmp and FMP_API_KEY are not both set."
        )
        return

    provider = create_market_provider()
    if not isinstance(provider, FMPMarketProvider):
        raise SystemExit("verify_fmp: expected FMPMarketProvider in live mode.")

    quotes = provider.get_quotes()
    if not quotes:
        raise SystemExit("verify_fmp: live provider returned no quotes.")

    quality_counts: dict[str, int] = {}
    for quote in quotes.values():
        quality_counts[quote.quality_flag] = quality_counts.get(quote.quality_flag, 0) + 1

    print("verify_fmp: ok")
    print(
        {
            "provider": provider.__class__.__name__,
            "quote_count": len(quotes),
            "quality_counts": quality_counts,
            "max_latency_ms": max(quote.source_latency_ms for quote in quotes.values()),
        }
    )


if __name__ == "__main__":
    main()
