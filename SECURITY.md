# Security Policy

## Reporting a Vulnerability

Report security vulnerabilities privately through GitHub Security Advisories on the repository page. Include reproduction steps, affected file paths, and the expected impact. Do not open public issues for undisclosed vulnerabilities.

## Runtime Security Controls

APIE Portfolio Engine defaults to local deterministic mode (`MARKET_PROVIDER=demo`, `DATABASE_BACKEND=memory`, `ANALYTICS_BACKEND=noop`) and requires zero external API keys.

When optional live integrations are enabled, the backend enforces four boundaries:

- Financial Modeling Prep host allowlist: `FMP_BASE_URL` must use `https` and resolve to `financialmodelingprep.com` or one of its subdomains so API keys cannot be redirected to arbitrary hosts.
- Live-mode access control: when `MARKET_PROVIDER=fmp`, non-local HTTP requests require a matching `x-operator-token` header configured via `APIE_OPERATOR_TOKEN`.
- Market-clock and quote-integrity holds: stale quotes, spreads above 1.0%, and single-batch price moves of 7.5% or more trigger compliance holds before paper execution.
- Container isolation: the Docker runtime stage runs as a dedicated non-root user (`apie`, UID 1001).

## Credential Handling

Keep API credentials in environment variables or an untracked `.secrets/.env` file. Never commit `.env` files, API keys, database passwords, or brokerage tokens.
