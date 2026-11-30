from __future__ import annotations

from copy import deepcopy

from app.domain.models import Quote
from app.providers.market_catalog import DEMO_PRICES, ETF_QUOTE_METADATA, TARGET_WEIGHTS


class DemoMarketProvider:
    def __init__(self) -> None:
        self._quotes = {
            symbol: Quote(
                symbol,
                DEMO_PRICES[symbol],
                ETF_QUOTE_METADATA[symbol]["spread_pct"],
                ETF_QUOTE_METADATA[symbol]["sector"],
            )
            for symbol in DEMO_PRICES
        }

    def get_quotes(self, quote_state: str = "fresh") -> dict[str, Quote]:
        quotes = deepcopy(self._quotes)
        if quote_state == "stale":
            for quote in quotes.values():
                quote.is_stale = True
                quote.quality_flag = "stale"
                quote.source_latency_ms = 9_500
        elif quote_state == "shock":
            quotes["VTI"].price = 256.3
            quotes["QQQ"].price = 451.1
            quotes["VXUS"].price = 58.4
            quotes["VTI"].quality_flag = "volatile"
            quotes["QQQ"].quality_flag = "volatile"
        return quotes

    def target_weights_for(self, bucket: str) -> dict[str, float]:
        return deepcopy(TARGET_WEIGHTS[bucket])
