from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


DEFAULT_BRANCH_ENV_PATH = Path(__file__).resolve().parents[3] / ".secrets" / ".env"


@dataclass(slots=True)
class AppSettings:
    database_backend: str = "memory"
    database_url: str | None = None
    analytics_backend: str = "noop"
    clickhouse_url: str | None = None
    clickhouse_database: str = "apie"
    clickhouse_user: str = "default"
    clickhouse_password: str | None = None
    optimizer_backend: str = "python"
    optimizer_target_level: str = "level0_risk_parity"
    market_provider: str = "demo"
    market_clock_policy: str = "strict"
    cors_allowed_origins: tuple[str, ...] = (
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    )
    operator_token: str | None = None
    plaid_client_id: str | None = None
    plaid_secret: str | None = None
    plaid_base_url: str = "https://sandbox.plaid.com"
    plaid_institution_id: str = "ins_109508"
    plaid_days_requested: int = 180


def load_branch_env(*, env_path: Path | None = None) -> None:
    target_path = env_path or DEFAULT_BRANCH_ENV_PATH
    if not target_path.exists():
        return

    for raw_line in target_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("export "):
            line = line.removeprefix("export ").strip()

        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key:
            os.environ.setdefault(key, value)


def get_env_int(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        return int(raw_value)
    except ValueError:
        return default


def get_env_float(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        return float(raw_value)
    except ValueError:
        return default


def get_env_bool(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw_value: str | None) -> tuple[str, ...]:
    if not raw_value:
        return (
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        )
    values = tuple(origin.strip() for origin in raw_value.split(",") if origin.strip())
    return values or (
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    )


def get_settings() -> AppSettings:
    load_branch_env()
    return AppSettings(
        database_backend=os.getenv("DATABASE_BACKEND", "memory").strip().lower(),
        database_url=os.getenv("DATABASE_URL"),
        analytics_backend=os.getenv("ANALYTICS_BACKEND", "noop").strip().lower(),
        clickhouse_url=os.getenv("CLICKHOUSE_URL"),
        clickhouse_database=os.getenv("CLICKHOUSE_DATABASE", "apie").strip(),
        clickhouse_user=os.getenv("CLICKHOUSE_USER", "default").strip(),
        clickhouse_password=os.getenv("CLICKHOUSE_PASSWORD"),
        optimizer_backend=os.getenv("OPTIMIZER_BACKEND", "python").strip().lower(),
        optimizer_target_level=os.getenv(
            "OPTIMIZER_TARGET_LEVEL",
            "level0_risk_parity",
        ).strip().lower(),
        market_provider=os.getenv("MARKET_PROVIDER", "demo").strip().lower(),
        market_clock_policy=os.getenv("MARKET_CLOCK_POLICY", "strict").strip().lower(),
        cors_allowed_origins=_parse_origins(os.getenv("CORS_ALLOWED_ORIGINS")),
        operator_token=os.getenv("APIE_OPERATOR_TOKEN"),
        plaid_client_id=os.getenv("PLAID_CLIENT_ID"),
        plaid_secret=os.getenv("PLAID_SECRET"),
        plaid_base_url=os.getenv("PLAID_BASE_URL", "https://sandbox.plaid.com"),
        plaid_institution_id=os.getenv("PLAID_INSTITUTION_ID", "ins_109508"),
        plaid_days_requested=get_env_int("PLAID_DAYS_REQUESTED", 180),
    )
