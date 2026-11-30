from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from time import perf_counter, sleep

import httpx

from app.domain.models import Quote
from app.providers.base import (
    MarketProviderAuthError,
    MarketProviderDataError,
    MarketProviderRateLimitError,
    MarketProviderUpstreamError,
)
from app.providers.market_catalog import (
    ETF_QUOTE_METADATA,
    SUPPORTED_ETF_SYMBOLS,
    TARGET_WEIGHTS,
)

class FMPMarketProvider:
    _quote_metadata = ETF_QUOTE_METADATA
    _symbols = SUPPORTED_ETF_SYMBOLS
    _delayed_threshold_seconds = 120
    _stale_threshold_seconds = 900

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        client: httpx.Client | None = None,
        now_fn=None,
        max_retries: int = 2,
        request_timeout_seconds: float = 5.0,
        retry_backoff_seconds: float = 0.25,
        sleep_fn=None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.Client()
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._max_retries = max_retries
        self._request_timeout_seconds = request_timeout_seconds
        self._retry_backoff_seconds = retry_backoff_seconds
        self._sleep_fn = sleep_fn or sleep
        self._cached_quotes: dict[str, Quote] | None = None
        self._cached_at: datetime | None = None

    def get_quotes(self, quote_state: str = "fresh"):
        quotes = self._fetch_live_quotes()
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

    def target_weights_for(self, bucket: str):
        return deepcopy(TARGET_WEIGHTS[bucket])

    def _fetch_live_quotes(self) -> dict[str, Quote]:
        last_error = None
        for attempt in range(self._max_retries + 1):
            try:
                quotes = self._request_quotes()
                self._cached_quotes = deepcopy(quotes)
                self._cached_at = self._now_fn()
                return quotes
            except MarketProviderAuthError:
                raise
            except MarketProviderRateLimitError as exc:
                last_error = exc
            except MarketProviderDataError as exc:
                last_error = exc
                break
            except MarketProviderUpstreamError as exc:
                last_error = exc

            if attempt < self._max_retries:
                self._sleep_fn(self._retry_backoff_seconds * (attempt + 1))

        if self._cached_quotes is not None and last_error is not None:
            return self._get_cached_quotes()

        if last_error is not None:
            raise last_error

        raise MarketProviderUpstreamError("FMP market data request failed.")

    def _request_quotes(self) -> dict[str, Quote]:
        request_started = perf_counter()
        try:
            response = self._client.get(
                f"{self.base_url}/batch-quote",
                params={
                    "symbols": ",".join(self._symbols),
                    "apikey": self.api_key,
                },
                timeout=self._request_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise MarketProviderUpstreamError("FMP market data request timed out.") from exc
        except httpx.TransportError as exc:
            raise MarketProviderUpstreamError("FMP market data transport error.") from exc

        request_latency_ms = round((perf_counter() - request_started) * 1000)

        if response.status_code == 403:
            raise MarketProviderAuthError("FMP rejected the configured API credentials.")
        if response.status_code == 429:
            raise MarketProviderRateLimitError("FMP rate limit exceeded.")
        if response.status_code >= 500:
            raise MarketProviderUpstreamError("FMP upstream service is unavailable.")
        if response.status_code >= 400:
            raise MarketProviderUpstreamError(
                f"FMP request failed with status {response.status_code}."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise MarketProviderDataError("FMP returned malformed JSON.") from exc

        if isinstance(payload, dict):
            message = payload.get("Error Message") or payload.get("message")
            if message:
                lowered = message.lower()
                if "api key" in lowered or "legacy endpoint" in lowered:
                    raise MarketProviderAuthError(f"FMP rejected credentials: {message}")
                raise MarketProviderUpstreamError(f"FMP returned an error payload: {message}")
            raise MarketProviderDataError("FMP returned an unexpected JSON object payload.")

        if not isinstance(payload, list):
            raise MarketProviderDataError("FMP returned an unexpected payload shape.")

        return self._map_quotes(payload, request_latency_ms=request_latency_ms)

    def _map_quotes(
        self,
        payload: list[dict[str, object]],
        *,
        request_latency_ms: int,
    ) -> dict[str, Quote]:
        quotes: dict[str, Quote] = {}
        now = self._now_fn()

        for item in payload:
            symbol = item.get("symbol")
            if symbol not in self._quote_metadata:
                continue
            price = item.get("price")
            if price is None:
                continue

            metadata = self._quote_metadata[symbol]
            timestamp = item.get("timestamp")
            quality_flag = "fresh"
            is_stale = False
            source_latency_ms = request_latency_ms
            if timestamp is not None:
                quoted_at = datetime.fromtimestamp(timestamp, tz=UTC)
                age_seconds = max(int((now - quoted_at).total_seconds()), 0)
                source_latency_ms = age_seconds * 1000
                if age_seconds > self._stale_threshold_seconds:
                    is_stale = True
                    quality_flag = "stale"
                elif age_seconds > self._delayed_threshold_seconds:
                    quality_flag = "delayed"

            quotes[symbol] = Quote(
                symbol=symbol,
                price=float(price),
                spread_pct=metadata["spread_pct"],
                sector=metadata["sector"],
                is_stale=is_stale,
                quality_flag=quality_flag,
                source_latency_ms=source_latency_ms,
            )

        missing_symbols = sorted(set(self._symbols) - set(quotes))
        if missing_symbols:
            raise MarketProviderDataError(
                f"FMP response missing required symbols: {', '.join(missing_symbols)}"
            )

        return quotes

    def _get_cached_quotes(self) -> dict[str, Quote]:
        quotes = deepcopy(self._cached_quotes or {})
        cache_age_ms = 0
        if self._cached_at is not None:
            cache_age_ms = max(
                int((self._now_fn() - self._cached_at).total_seconds() * 1000),
                0,
            )

        for quote in quotes.values():
            quote.is_stale = True
            quote.quality_flag = "cached"
            quote.source_latency_ms = max(
                quote.source_latency_ms + cache_age_ms,
                cache_age_ms,
            )

        return quotes
