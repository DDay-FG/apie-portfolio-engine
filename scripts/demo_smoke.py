from __future__ import annotations

import asyncio
import os

import httpx

os.environ.setdefault("MARKET_PROVIDER", "demo")
os.environ.setdefault("DATABASE_BACKEND", "memory")

from app.main import app  # noqa: E402


async def main() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://demo-smoke",
    ) as client:
        created = await client.post(
            "/api/onboarding/start",
            json={"persona": "stable_saver"},
        )
        created.raise_for_status()
        household_id = created.json()["snapshot"]["household_id"]

        scenarios = await client.get("/api/scenarios")
        scenarios.raise_for_status()

        preview = await client.post(
            f"/api/rebalances/{household_id}/evaluate",
            json={"quote_state": "fresh"},
        )
        preview.raise_for_status()

        blocked = await client.post(
            f"/api/rebalances/{household_id}/evaluate",
            json={
                "quote_state": "fresh",
                "scenario_name": "illiquid_spread_hold",
            },
        )
        blocked.raise_for_status()

        execute = await client.post(
            f"/api/rebalances/{household_id}/execute",
            json={
                "quote_state": "fresh",
                "idempotency_key": "demo-smoke-exec-1",
            },
        )
        execute.raise_for_status()

        history = await client.get(f"/api/rebalances/{household_id}/history")
        history.raise_for_status()

        audit = await client.get(f"/api/audit/{household_id}")
        audit.raise_for_status()

        jobs = await client.post("/api/admin/jobs/market_sync/run")
        jobs.raise_for_status()

        quote_batch = await client.get(f"/api/portfolio/{household_id}/quotes/latest")
        quote_batch.raise_for_status()

        scenario_names = [item["name"] for item in scenarios.json()["scenarios"]]
        preview_payload = preview.json()
        blocked_payload = blocked.json()
        execute_payload = execute.json()
        history_payload = history.json()
        audit_payload = audit.json()
        quote_batch_payload = quote_batch.json()

        assert "illiquid_spread_hold" in scenario_names
        assert preview_payload["preview"]["optimizer_level"] == "level0_risk_parity"
        assert blocked_payload["decision"]["hold_reason"] == "illiquid_market"
        assert len(history_payload["runs"]) >= 2
        assert len(audit_payload["events"]) >= 2
        provider_name = quote_batch_payload["batch"]["provider_name"]
        assert provider_name in {"demo", "fmp"}

        if provider_name == "demo":
            assert preview_payload["decision"]["approved"] is True
            assert execute_payload["report"]["executed"] is True
        else:
            assert preview_payload["decision"]["hold_reason"] in {
                None,
                "stale_market_data",
            }
            assert execute_payload["report"]["executed"] or execute_payload["decision"][
                "hold_reason"
            ] in {
                "market_session_closed",
                "stale_market_data",
            }

        print("demo_smoke: ok")
        print(
            {
                "household_id": household_id,
                "market_provider": provider_name,
                "scenarios": len(scenario_names),
                "history_runs": len(history_payload["runs"]),
                "audit_events": len(audit_payload["events"]),
                "latest_quote_batch": quote_batch_payload["batch"]["batch_id"],
            }
        )


if __name__ == "__main__":
    asyncio.run(main())
