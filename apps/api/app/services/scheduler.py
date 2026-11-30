from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.domain.models import JobRun, QuoteBatch
from app.services.portfolio import PortfolioService
from app.services.repository import Repository


class SchedulerService:
    def __init__(
        self,
        *,
        repository: Repository,
        portfolio_service: PortfolioService,
        provider_name: str,
    ) -> None:
        self.repository = repository
        self.portfolio_service = portfolio_service
        self.provider_name = provider_name

    def run_job(self, job_name: str) -> JobRun:
        started_at = datetime.now(UTC)
        payload: dict[str, object]

        if job_name == "market_sync":
            quotes = self.portfolio_service.market_provider.get_quotes("fresh")
            self.repository.save_quote_batch(
                QuoteBatch(
                    batch_id=f"quote-{uuid4().hex[:12]}",
                    household_id=None,
                    provider_name=self.provider_name,
                    requested_state="fresh",
                    effective_state="fresh",
                    market_clock_policy="strict",
                    scenario_name=None,
                    quotes=quotes,
                    validation={"job_name": job_name},
                    created_at=started_at,
                )
            )
            payload = {"quotes_synced": len(quotes)}
        elif job_name == "household_recompute":
            payload = {"households_seen": len(self.repository.list_households())}
        elif job_name == "demo_reset":
            self.repository.reset_demo_state()
            snapshot = self.portfolio_service.create_household(persona="stable_saver")
            self.repository.save(snapshot)
            payload = {
                "seeded_household_id": snapshot.household_id,
                "households_after_reset": len(self.repository.list_households()),
            }
        else:
            payload = {"message": "no-op"}

        run = JobRun(
            run_id=f"job-{uuid4().hex[:12]}",
            job_name=job_name,
            status="completed",
            payload=payload,
            started_at=started_at,
            finished_at=datetime.now(UTC),
        )
        self.repository.save_job_run(run)
        return run
