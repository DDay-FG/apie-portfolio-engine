from __future__ import annotations

from app.config import AppSettings
from app.services.optimizer import PythonLevel0Optimizer, RustLevel0Optimizer
from app.services.analytics_sink import (
    ClickHouseAnalyticsSink,
    NoopAnalyticsSink,
)
from app.services.analytics_queries import (
    ClickHouseAnalyticsQueryService,
    NoopAnalyticsQueryService,
)
from app.services.repository import InMemoryRepository, PostgresRepository, Repository


def create_repository(settings: AppSettings) -> Repository:
    if settings.database_backend == "memory":
        return InMemoryRepository()

    if settings.database_backend == "postgres":
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is required when DATABASE_BACKEND=postgres")
        return PostgresRepository(settings.database_url)

    raise RuntimeError(
        f"Unsupported DATABASE_BACKEND: {settings.database_backend}"
    )


def create_analytics_sink(settings: AppSettings):
    if settings.analytics_backend == "noop":
        return NoopAnalyticsSink()

    if settings.analytics_backend == "clickhouse":
        if not settings.clickhouse_url:
            raise RuntimeError(
                "CLICKHOUSE_URL is required when ANALYTICS_BACKEND=clickhouse"
            )
        return ClickHouseAnalyticsSink(
            base_url=settings.clickhouse_url,
            database=settings.clickhouse_database,
            user=settings.clickhouse_user,
            password=settings.clickhouse_password,
        )

    raise RuntimeError(
        f"Unsupported ANALYTICS_BACKEND: {settings.analytics_backend}"
    )


def create_analytics_query_service(settings: AppSettings):
    if settings.analytics_backend == "noop":
        return NoopAnalyticsQueryService()

    if settings.analytics_backend == "clickhouse":
        if not settings.clickhouse_url:
            raise RuntimeError(
                "CLICKHOUSE_URL is required when ANALYTICS_BACKEND=clickhouse"
            )
        return ClickHouseAnalyticsQueryService(
            base_url=settings.clickhouse_url,
            database=settings.clickhouse_database,
            user=settings.clickhouse_user,
            password=settings.clickhouse_password,
        )

    raise RuntimeError(
        f"Unsupported ANALYTICS_BACKEND: {settings.analytics_backend}"
    )


def create_optimizer(settings: AppSettings):
    if settings.optimizer_backend == "python":
        return PythonLevel0Optimizer(target_level=settings.optimizer_target_level)

    if settings.optimizer_backend == "rust":
        return RustLevel0Optimizer(target_level=settings.optimizer_target_level)

    raise RuntimeError(
        f"Unsupported OPTIMIZER_BACKEND: {settings.optimizer_backend}"
    )
