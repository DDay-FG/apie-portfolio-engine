from __future__ import annotations

from typing import Protocol

from app.domain.models import Quote


class MarketProviderError(RuntimeError):
    pass


class MarketProviderAuthError(MarketProviderError):
    pass


class MarketProviderRateLimitError(MarketProviderError):
    pass


class MarketProviderUpstreamError(MarketProviderError):
    pass


class MarketProviderDataError(MarketProviderError):
    pass


class MarketProvider(Protocol):
    def get_quotes(self, quote_state: str = "fresh") -> dict[str, Quote]: ...

    def target_weights_for(self, bucket: str) -> dict[str, float]: ...
