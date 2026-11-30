from __future__ import annotations

from app.domain.models import Quote


SCENARIO_DEFINITIONS = {
    "baseline_fresh_market": {
        "name": "baseline_fresh_market",
        "label": "Baseline Fresh Market",
        "requested_state": "fresh",
        "description": "Current market prices with no extra overrides.",
    },
    "after_hours_stale_market": {
        "name": "after_hours_stale_market",
        "label": "After Hours Stale Market",
        "requested_state": "stale",
        "description": "All quotes are stale to simulate an after-hours hold state.",
    },
    "market_shock": {
        "name": "market_shock",
        "label": "Market Shock",
        "requested_state": "shock",
        "description": "Risk assets gap lower and volatility is flagged.",
    },
    "illiquid_spread_hold": {
        "name": "illiquid_spread_hold",
        "label": "Illiquid Spread Hold",
        "requested_state": "fresh",
        "description": "Quotes are current, but spreads widen enough to force a hold.",
    },
    "compliance_veto": {
        "name": "compliance_veto",
        "label": "Compliance Veto",
        "requested_state": "fresh",
        "description": "A broad safety veto that forces the plan into hold state.",
    },
}


def list_scenarios() -> list[dict[str, object]]:
    return list(SCENARIO_DEFINITIONS.values())


def resolve_quote_state(requested_state: str, scenario_name: str | None) -> str:
    if not scenario_name:
        return requested_state
    scenario = SCENARIO_DEFINITIONS.get(scenario_name)
    if scenario is None:
        return requested_state
    return str(scenario["requested_state"])


def apply_scenario(quotes: dict[str, Quote], scenario_name: str | None) -> dict[str, Quote]:
    if not scenario_name or scenario_name == "baseline_fresh_market":
        return quotes

    if scenario_name == "illiquid_spread_hold":
        for quote in quotes.values():
            quote.spread_pct = 0.024
            quote.quality_flag = "volatile"
        return quotes

    if scenario_name == "compliance_veto":
        for quote in quotes.values():
            quote.spread_pct = 0.05
            quote.quality_flag = "volatile"
        return quotes

    return quotes
