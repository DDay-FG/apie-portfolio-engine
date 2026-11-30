from __future__ import annotations

from app.config import get_settings
from app.runtime import create_analytics_sink


def main() -> None:
    settings = get_settings()
    if settings.analytics_backend != "clickhouse":
        raise SystemExit(
            "bootstrap_clickhouse: set ANALYTICS_BACKEND=clickhouse before running bootstrap."
        )

    sink = create_analytics_sink(settings)
    sink.ensure_schema()
    sink.seed_reference_data()
    print("bootstrap_clickhouse: ok")
    print(
        {
            "backend": settings.analytics_backend,
            "database": settings.clickhouse_database,
            "url": settings.clickhouse_url,
        }
    )


if __name__ == "__main__":
    main()
