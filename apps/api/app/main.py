from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime
import atexit
import logging
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from app.config import get_settings
from app.domain.models import (
    AuditEvent,
    ComplianceDecision,
    Goal,
    OnboardingSession,
    QuoteBatch,
    RebalancePreview,
    RebalanceRun,
    ScenarioActivation,
)
from app.providers.base import MarketProviderAuthError, MarketProviderError
from app.providers.bank_base import BankProviderNotConfiguredError
from app.providers.factory import create_market_provider
from app.providers.plaid_sandbox import PlaidSandboxProvider
from app.runtime import (
    create_analytics_query_service,
    create_analytics_sink,
    create_optimizer,
    create_repository,
)
from app.services.compliance import ComplianceService
from app.services.market_session import is_live_execution_window_open
from app.services.portfolio import PortfolioService
from app.services.repository import Repository
from app.services.scheduler import SchedulerService
from app.services.scenarios import list_scenarios


logger = logging.getLogger(__name__)
QUOTE_INTEGRITY_MAX_BATCH_MOVE = 0.075
settings = get_settings()
portfolio_service = PortfolioService(
    market_provider=create_market_provider(),
    optimizer=create_optimizer(settings),
)
compliance_service = ComplianceService()
repository: Repository = create_repository(settings)
analytics_sink = create_analytics_sink(settings)
analytics_queries = create_analytics_query_service(settings)
atexit.register(analytics_queries.close)
atexit.register(analytics_sink.close)
scheduler_service = SchedulerService(
    repository=repository,
    portfolio_service=portfolio_service,
    provider_name=settings.market_provider,
)
bank_providers = {
    portfolio_service.bank_provider.provider_name: portfolio_service.bank_provider,
}
if settings.plaid_client_id and settings.plaid_secret:
    plaid_provider = PlaidSandboxProvider(
        client_id=settings.plaid_client_id,
        secret=settings.plaid_secret,
        base_url=settings.plaid_base_url,
        institution_id=settings.plaid_institution_id,
        days_requested=settings.plaid_days_requested,
    )
    bank_providers[plaid_provider.provider_name] = plaid_provider


def apply_quote_integrity_guard(
    *,
    household_id: str,
    decision: ComplianceDecision,
    current_quotes,
) -> tuple[ComplianceDecision, list[str]]:
    previous_batches = repository.list_quote_batches(household_id)
    if not previous_batches:
        decision.checks["quote_integrity_ok"] = True
        return decision, []

    previous_quotes = previous_batches[0].quotes
    violating_symbols: list[str] = []
    for symbol, quote in current_quotes.items():
        previous_quote = previous_quotes.get(symbol)
        if previous_quote is None or previous_quote.price <= 0:
            continue
        price_change = abs(quote.price - previous_quote.price) / previous_quote.price
        if price_change >= QUOTE_INTEGRITY_MAX_BATCH_MOVE:
            violating_symbols.append(symbol)

    if not violating_symbols:
        decision.checks["quote_integrity_ok"] = True
        return decision, []

    checks = dict(decision.checks)
    checks["quote_integrity_ok"] = False
    return (
        ComplianceDecision(
            approved=False,
            hold_reason="quote_integrity_violation",
            checks=checks,
        ),
        violating_symbols,
    )


def emit_analytics_safely(event_name: str, callback, *args, **kwargs) -> None:
    try:
        callback(*args, **kwargs)
    except Exception as exc:  # pragma: no cover - fail-open analytics sidecar
        logger.warning("Analytics sink %s failed: %s", event_name, exc)


def read_analytics_or_503(callback, *args, **kwargs):
    try:
        return callback(*args, **kwargs)
    except Exception as exc:
        logger.warning("Analytics query failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Analytics query service is unavailable.",
        ) from exc


@asynccontextmanager
async def lifespan(_: FastAPI):
    analytics_sink.ensure_schema()
    analytics_sink.seed_reference_data()
    if not repository.list_households():
        snapshot = portfolio_service.create_household(persona="stable_saver")
        repository.save(snapshot)
        emit_analytics_safely(
            "seed_household_snapshot",
            analytics_sink.emit_household_snapshot,
            snapshot,
        )
    try:
        yield
    finally:
        analytics_queries.close()
        analytics_sink.close()


app = FastAPI(title="APIE Portfolio Engine API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_allowed_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def enforce_live_mode_access_policy(request: Request, call_next):
    if settings.market_provider != "fmp":
        return await call_next(request)

    client_host = request.client.host if request.client else None
    is_local_request = client_host in {"127.0.0.1", "::1", "localhost", "testclient"}
    provided_token = request.headers.get("x-operator-token")
    has_valid_token = bool(settings.operator_token) and provided_token == settings.operator_token

    if is_local_request or has_valid_token:
        return await call_next(request)

    return JSONResponse(
        status_code=403,
        content={
            "detail": "Live mode is restricted to local or authenticated access.",
        },
    )


@app.exception_handler(MarketProviderAuthError)
async def handle_market_provider_auth_error(
    _: Request, exc: MarketProviderAuthError
) -> JSONResponse:
    logger.warning("Live market provider auth error: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Live market data is unavailable."},
    )


@app.exception_handler(MarketProviderError)
async def handle_market_provider_error(
    _: Request, exc: MarketProviderError
) -> JSONResponse:
    logger.warning("Live market provider request failed: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Market data is temporarily unavailable."},
    )


@app.exception_handler(BankProviderNotConfiguredError)
async def handle_bank_provider_not_configured(
    _: Request, exc: BankProviderNotConfiguredError
) -> JSONResponse:
    logger.warning("Bank provider configuration missing: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Bank connection is unavailable."},
    )


class OnboardingRequest(BaseModel):
    persona: str = Field(default="stable_saver")
    goal_name: str | None = None
    goal_target_amount: float | None = None
    goal_target_date: str | None = None


class RebalanceRequest(BaseModel):
    quote_state: str = Field(default="fresh")
    market_clock_policy: str | None = None
    presentation_override: bool = False
    scenario_name: str | None = None
    idempotency_key: str | None = None


class OnboardingSessionCreateRequest(BaseModel):
    goal_name: str
    goal_target_amount: float
    goal_target_date: str
    provider_name: str = Field(default="demo")
    persona: str | None = None


class OnboardingSessionConnectRequest(BaseModel):
    provider_name: str | None = None
    persona: str | None = None


def describe_bank_provider(provider_name: str, options: list[dict[str, object]]) -> dict[str, str]:
    if provider_name == "demo":
        return {
            "label": "Deterministic demo",
            "description": (
                "Repeatable household archetypes and seeded cash-flow behavior for local "
                "rehearsals."
            ),
            "mode": "deterministic",
        }

    if provider_name == "plaid":
        option = options[0] if options else {}
        institution_id = option.get("institution_id")
        description = (
            "Sandbox bank connection with transaction-derived funding inputs and persisted "
            "cash-flow evidence."
        )
        if institution_id:
            description = f"{description} Institution {institution_id}."
        return {
            "label": str(option.get("label", "Plaid Sandbox")),
            "description": description,
            "mode": "sandbox",
        }

    label = str(options[0].get("label")) if options else provider_name.replace("_", " ").title()
    return {
        "label": label,
        "description": "Configurable funding path.",
        "mode": "external",
    }


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/demo/personas")
async def list_personas() -> dict[str, object]:
    return {"personas": portfolio_service.bank_provider.list_personas()}


@app.get("/api/banks/providers")
async def list_bank_providers() -> dict[str, object]:
    return {
        "providers": [
            {
                "provider_name": name,
                **describe_bank_provider(name, provider.list_options()),
                "options": provider.list_options(),
            }
            for name, provider in bank_providers.items()
        ]
    }


@app.get("/api/scenarios")
async def get_scenarios() -> dict[str, object]:
    return {"scenarios": list_scenarios()}


@app.get("/api/households")
async def list_households() -> dict[str, object]:
    return {
        "households": [
            {
                "household_id": snapshot.household_id,
                "persona": snapshot.persona,
                "bank_provider": snapshot.bank_provider,
                "goal": snapshot.goal.name,
                "total_value": snapshot.total_value,
            }
            for snapshot in repository.list_households()
        ]
    }


@app.post("/api/onboarding/start")
async def start_onboarding(payload: OnboardingRequest) -> dict[str, object]:
    snapshot = portfolio_service.create_household(
        persona=payload.persona,
        goal_name=payload.goal_name,
        goal_target_amount=payload.goal_target_amount,
        goal_target_date=payload.goal_target_date,
    )
    repository.save(snapshot)
    emit_analytics_safely(
        "onboarding_household_snapshot",
        analytics_sink.emit_household_snapshot,
        snapshot,
    )
    return {"snapshot": snapshot.to_dict()}


@app.post("/api/onboarding/sessions")
async def create_onboarding_session(
    payload: OnboardingSessionCreateRequest,
) -> dict[str, object]:
    provider = bank_providers.get(payload.provider_name)
    if provider is None:
        raise HTTPException(status_code=400, detail="Unknown bank provider")

    now = datetime.now(UTC)
    session = OnboardingSession(
        session_id=f"session-{uuid4().hex[:10]}",
        persona=payload.persona,
        provider_name=provider.provider_name,
        status="goal_captured",
        goal=Goal(
            name=payload.goal_name,
            target_amount=payload.goal_target_amount,
            target_date=datetime.fromisoformat(payload.goal_target_date).date(),
        ),
        connection=None,
        connected_profile=None,
        created_at=now,
        updated_at=now,
    )
    repository.save_onboarding_session(session)
    return {"session": session.to_response_dict()}


@app.post("/api/onboarding/sessions/{session_id}/connect-bank")
async def connect_onboarding_session_bank(
    session_id: str,
    payload: OnboardingSessionConnectRequest,
) -> dict[str, object]:
    try:
        session = repository.get_onboarding_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown onboarding session") from exc

    provider = bank_providers.get(payload.provider_name or session.provider_name)
    if provider is None:
        raise HTTPException(status_code=400, detail="Unknown bank provider")

    connection = provider.connect(persona=payload.persona or session.persona)
    session.provider_name = provider.provider_name
    session.persona = payload.persona or session.persona
    session.connection = connection
    session.connected_profile = connection.cash_flow_summary
    session.status = "bank_connected"
    session.updated_at = datetime.now(UTC)
    repository.save_onboarding_session(session)
    return {"session": session.to_response_dict()}


@app.post("/api/onboarding/sessions/{session_id}/confirm")
async def confirm_onboarding_session(session_id: str) -> dict[str, object]:
    try:
        session = repository.get_onboarding_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown onboarding session") from exc

    if session.connected_profile is None:
        raise HTTPException(
            status_code=400,
            detail="Onboarding session has no connected bank profile.",
        )

    snapshot = portfolio_service.create_household_from_summary(
        persona=session.persona,
        goal=session.goal,
        summary=session.connected_profile,
        bank_provider=session.provider_name,
    )
    repository.save(snapshot)
    session.status = "confirmed"
    session.updated_at = datetime.now(UTC)
    repository.save_onboarding_session(session)
    emit_analytics_safely(
        "confirmed_household_snapshot",
        analytics_sink.emit_household_snapshot,
        snapshot,
    )
    if session.connection is not None:
        emit_analytics_safely(
            "provider_connection",
            analytics_sink.emit_provider_connection,
            household_id=snapshot.household_id,
            connection=session.connection,
        )
    return {"session": session.to_response_dict(), "snapshot": snapshot.to_dict()}


@app.get("/api/portfolio/{household_id}/snapshot")
async def get_snapshot(household_id: str) -> dict[str, object]:
    try:
        snapshot = repository.get(household_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown household") from exc
    return {"snapshot": snapshot.to_dict()}


@app.post("/api/rebalances/{household_id}/evaluate")
async def evaluate_rebalance(
    household_id: str, payload: RebalanceRequest
) -> dict[str, object]:
    try:
        snapshot = repository.get(household_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown household") from exc
    preview = portfolio_service.preview_rebalance(
        portfolio_snapshot=snapshot,
        quote_state=payload.quote_state,
        scenario_name=payload.scenario_name,
    )
    decision = compliance_service.evaluate(preview)
    decision, integrity_violations = apply_quote_integrity_guard(
        household_id=household_id,
        decision=decision,
        current_quotes=snapshot.quotes,
    )
    effective_market_clock_policy = payload.market_clock_policy or settings.market_clock_policy
    repository.save(snapshot)
    quote_batch_created_at = datetime.now(UTC)
    quote_batch = QuoteBatch(
        batch_id=f"quote-{uuid4().hex[:12]}",
        household_id=household_id,
        provider_name=settings.market_provider,
        requested_state=payload.quote_state,
        effective_state=preview.quote_state,
        market_clock_policy=effective_market_clock_policy,
        scenario_name=payload.scenario_name,
        quotes=snapshot.quotes,
        validation={
            "approved": decision.approved,
            "hold_reason": decision.hold_reason,
            "integrity_violations": integrity_violations,
        },
        created_at=quote_batch_created_at,
    )
    repository.save_quote_batch(quote_batch)
    if payload.scenario_name:
        repository.save_scenario_activation(
            ScenarioActivation(
                activation_id=f"scenario-{uuid4().hex[:12]}",
                household_id=household_id,
                scenario_name=payload.scenario_name,
                payload={"route": "evaluate"},
                created_at=quote_batch_created_at,
            )
        )
    run = RebalanceRun(
        rebalance_id=f"rebalance-{uuid4().hex[:12]}",
        household_id=household_id,
        mode="preview",
        market_clock_policy=effective_market_clock_policy,
        scenario_name=payload.scenario_name,
        idempotency_key=None,
        preview=preview,
        decision=decision,
        report=None,
        created_at=datetime.now(UTC),
    )
    repository.save_rebalance_run(run)
    repository.save_audit_event(
        AuditEvent(
            event_id=f"audit-{uuid4().hex[:12]}",
            household_id=household_id,
            event_type="rebalance_preview",
            payload={
                "rebalance_id": run.rebalance_id,
                "approved": decision.approved,
                "hold_reason": decision.hold_reason,
                "integrity_violations": integrity_violations,
            },
            created_at=run.created_at,
        )
    )
    emit_analytics_safely(
        "evaluate_household_snapshot",
        analytics_sink.emit_household_snapshot,
        snapshot,
    )
    emit_analytics_safely(
        "evaluate_quote_batch",
        analytics_sink.emit_quote_batch,
        quote_batch,
    )
    emit_analytics_safely(
        "evaluate_rebalance_run",
        analytics_sink.emit_rebalance_run,
        run=run,
        market_provider=settings.market_provider,
        bank_provider=snapshot.bank_provider,
    )
    return {
        "snapshot": snapshot.to_dict(),
        "preview": preview.to_dict(),
        "decision": decision.to_dict(),
    }


@app.post("/api/rebalances/{household_id}/execute")
async def execute_rebalance(
    household_id: str, payload: RebalanceRequest
) -> dict[str, object]:
    try:
        snapshot = repository.get(household_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown household") from exc
    if payload.idempotency_key:
        existing_run = next(
            (
                run
                for run in repository.list_rebalance_runs(household_id)
                if run.mode == "execute"
                and run.idempotency_key == payload.idempotency_key
                and run.report is not None
            ),
            None,
        )
        if existing_run is not None:
            return {
                "report": existing_run.report.to_dict(),
                "decision": existing_run.decision.to_dict(),
            }
    preview = portfolio_service.preview_rebalance(
        portfolio_snapshot=snapshot,
        quote_state=payload.quote_state,
        scenario_name=payload.scenario_name,
    )
    decision = compliance_service.evaluate(preview)
    decision, integrity_violations = apply_quote_integrity_guard(
        household_id=household_id,
        decision=decision,
        current_quotes=snapshot.quotes,
    )
    effective_market_clock_policy = payload.market_clock_policy or settings.market_clock_policy
    if settings.market_provider == "fmp":
        decision.checks["market_session_open"] = True
    allow_presentation_override = (
        effective_market_clock_policy == "presentation"
        and payload.presentation_override
        and decision.hold_reason == "stale_market_data"
    )
    if (
        settings.market_provider == "fmp"
        and effective_market_clock_policy == "strict"
        and not is_live_execution_window_open()
    ):
        checks = dict(decision.checks)
        checks["market_session_open"] = False
        decision = ComplianceDecision(
            approved=False,
            hold_reason="market_session_closed",
            checks=checks,
        )
        allow_presentation_override = False
    if allow_presentation_override:
        decision = ComplianceDecision(
            approved=True,
            hold_reason="presentation_override",
            checks={
                "quotes_fresh": False,
                "orders_present": len(preview.orders) > 0,
                "drift_material": preview.drift_score >= 0.02,
                "presentation_override": True,
            },
        )
    report = portfolio_service.execute_rebalance(
        portfolio_snapshot=snapshot,
        preview=preview,
        decision=decision,
        allow_stale_execution=allow_presentation_override,
        execution_quote_state=(
            preview.quote_state if allow_presentation_override else "fresh"
        ),
        scenario_name=payload.scenario_name,
    )
    if not report.executed and any(
        quote.is_stale for quote in report.after.quotes.values()
    ):
        decision = compliance_service.evaluate(
            RebalancePreview(
                household_id=preview.household_id,
                quote_state="stale",
                current_value=preview.current_value,
                target_value=preview.target_value,
                drift_score=preview.drift_score,
                risk_bucket=preview.risk_bucket,
                orders=preview.orders,
                blocked_reasons=["stale_market_data"],
            )
        )
    repository.save(report.after)
    run = RebalanceRun(
        rebalance_id=f"rebalance-{uuid4().hex[:12]}",
        household_id=household_id,
        mode="execute",
        market_clock_policy=effective_market_clock_policy,
        scenario_name=payload.scenario_name,
        idempotency_key=payload.idempotency_key,
        preview=preview,
        decision=decision,
        report=report,
        created_at=datetime.now(UTC),
    )
    quote_batch = QuoteBatch(
        batch_id=f"quote-{uuid4().hex[:12]}",
        household_id=household_id,
        provider_name=settings.market_provider,
        requested_state=payload.quote_state,
        effective_state=preview.quote_state,
        market_clock_policy=effective_market_clock_policy,
        scenario_name=payload.scenario_name,
        quotes=report.after.quotes,
        validation={
            "executed": report.executed,
            "hold_reason": decision.hold_reason,
            "integrity_violations": integrity_violations,
        },
        created_at=run.created_at,
    )
    repository.save_quote_batch(quote_batch)
    if payload.scenario_name:
        repository.save_scenario_activation(
            ScenarioActivation(
                activation_id=f"scenario-{uuid4().hex[:12]}",
                household_id=household_id,
                scenario_name=payload.scenario_name,
                payload={"route": "execute"},
                created_at=run.created_at,
            )
        )
    repository.save_rebalance_run(run)
    repository.save_audit_event(
        AuditEvent(
            event_id=f"audit-{uuid4().hex[:12]}",
            household_id=household_id,
            event_type="rebalance_execute",
            payload={
                "rebalance_id": run.rebalance_id,
                "executed": report.executed,
                "hold_reason": decision.hold_reason,
                "integrity_violations": integrity_violations,
            },
            created_at=run.created_at,
        )
    )
    emit_analytics_safely(
        "execute_household_snapshot",
        analytics_sink.emit_household_snapshot,
        report.after,
    )
    emit_analytics_safely(
        "execute_quote_batch",
        analytics_sink.emit_quote_batch,
        quote_batch,
    )
    emit_analytics_safely(
        "execute_rebalance_run",
        analytics_sink.emit_rebalance_run,
        run=run,
        market_provider=settings.market_provider,
        bank_provider=report.after.bank_provider,
    )
    return {"report": report.to_dict(), "decision": decision.to_dict()}


@app.get("/api/activity/{household_id}")
async def get_activity(household_id: str) -> dict[str, object]:
    try:
        snapshot = repository.get(household_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown household") from exc
    return {"feed": snapshot.feed, "updated_at": snapshot.updated_at.isoformat()}


@app.get("/api/rebalances/{household_id}/history")
async def get_rebalance_history(household_id: str) -> dict[str, object]:
    return {
        "runs": [run.to_dict() for run in repository.list_rebalance_runs(household_id)]
    }


@app.get("/api/audit/{household_id}")
async def get_audit_history(household_id: str) -> dict[str, object]:
    return {
        "events": [
            event.to_dict() for event in repository.list_audit_events(household_id)
        ]
    }


@app.get("/api/portfolio/{household_id}/quotes/latest")
async def get_latest_quote_batch(household_id: str) -> dict[str, object]:
    batches = repository.list_quote_batches(household_id)
    return {"batch": batches[0].to_dict() if batches else None}


@app.post("/api/admin/jobs/{job_name}/run")
async def run_scheduler_job(job_name: str) -> dict[str, object]:
    run = scheduler_service.run_job(job_name)
    return {"run": run.to_dict()}


@app.get("/api/admin/jobs/runs")
async def list_scheduler_job_runs() -> dict[str, object]:
    return {"runs": [run.to_dict() for run in repository.list_job_runs()]}


@app.get("/api/scenarios/{household_id}/history")
async def list_scenario_activation_history(household_id: str) -> dict[str, object]:
    return {
        "activations": [
            activation.to_dict()
            for activation in repository.list_scenario_activations(household_id)
        ]
    }


@app.get("/api/analytics/market-reliability")
async def get_market_reliability(limit: int = 20) -> dict[str, object]:
    return {
        "rows": read_analytics_or_503(
            analytics_queries.market_reliability,
            limit=limit,
        )
    }


@app.get("/api/analytics/cashflow-regimes")
async def get_cashflow_regimes(limit: int = 20) -> dict[str, object]:
    return {
        "rows": read_analytics_or_503(
            analytics_queries.cashflow_regimes,
            limit=limit,
        )
    }


@app.get("/api/analytics/tlh-summary")
async def get_tlh_summary(limit: int = 20) -> dict[str, object]:
    return {
        "rows": read_analytics_or_503(
            analytics_queries.tlh_summary,
            limit=limit,
        )
    }


@app.get("/api/analytics/rebalance-priority")
async def get_rebalance_priority(limit: int = 20) -> dict[str, object]:
    return {
        "rows": read_analytics_or_503(
            analytics_queries.rebalance_priority,
            limit=limit,
        )
    }
