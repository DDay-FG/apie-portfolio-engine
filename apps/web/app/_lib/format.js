export const currency = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

export const compactNumber = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 1,
  notation: "compact",
});

export const dateTime = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

export function formatDateTime(value) {
  if (!value) {
    return "Pending";
  }

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return "Pending";
  }

  return dateTime.format(parsed);
}

export function formatLatency(latencyMs) {
  if (latencyMs >= 1000) {
    return `${Math.round(latencyMs / 1000)}s`;
  }
  return `${Math.round(latencyMs)}ms`;
}

export function formatWeight(holding, totalValue, quote) {
  return `${(((holding.shares * quote.price) / totalValue) * 100).toFixed(1)}%`;
}

export function getMarketTelemetry(snapshot) {
  if (!snapshot?.quotes) {
    return null;
  }

  const quotes = Object.values(snapshot.quotes);
  if (quotes.length === 0) {
    return null;
  }

  const hasCachedQuote = quotes.some((quote) => quote.quality_flag === "cached");
  const hasDelayedQuote = quotes.some((quote) => quote.quality_flag === "delayed");
  const hasStaleQuote = quotes.some((quote) => quote.is_stale);
  const hasVolatileQuote = quotes.some((quote) => quote.quality_flag === "volatile");
  const maxLatencyMs = Math.max(...quotes.map((quote) => quote.source_latency_ms ?? 0));

  if (hasCachedQuote) {
    return {
      tone: "hold",
      label: "Cached market data",
      detail: `Live refresh failed. Latest cached quote age ${formatLatency(maxLatencyMs)}.`,
    };
  }

  if (hasStaleQuote) {
    return {
      tone: "hold",
      label: "Stale market data",
      detail: `Execution should stay in protective hold. Max quote age ${formatLatency(maxLatencyMs)}.`,
    };
  }

  if (hasVolatileQuote) {
    return {
      tone: "warn",
      label: "Volatility detected",
      detail: "Quotes are live, but at least one instrument is flagged volatile.",
    };
  }

  if (hasDelayedQuote) {
    return {
      tone: "warn",
      label: "Delayed market data",
      detail: `Quotes are live but lagged. Max observed age ${formatLatency(maxLatencyMs)}.`,
    };
  }

  return {
    tone: "ok",
    label: "Fresh market data",
    detail: `Quotes are current. Max observed latency ${formatLatency(maxLatencyMs)}.`,
  };
}
