from __future__ import annotations

import json
import math
import os
import subprocess
from datetime import date
from pathlib import Path
from typing import Protocol

from app.domain.models import (
    Holding,
    Quote,
    TaxHarvestCandidate,
    TaxLot,
    TradeOrder,
    WashSaleWindow,
)
from app.providers.market_catalog import (
    ETF_QUOTE_METADATA,
    TLH_MIN_LOSS_DOLLARS,
    TLH_MIN_LOSS_PCT,
    TLH_REPLACEMENT_MAP,
)


LEVEL_ALIASES = {
    "level0": "level0_risk_parity",
    "level0_risk_parity": "level0_risk_parity",
    "level1": "level1_black_litterman",
    "level1_black_litterman": "level1_black_litterman",
    "level2": "level2_hrp",
    "level2_hrp": "level2_hrp",
    "level3": "level3_cvar",
    "level3_cvar": "level3_cvar",
}


class Optimizer(Protocol):
    def compile_orders(
        self,
        *,
        current_value: float,
        holdings: list[Holding],
        quotes: dict[str, Quote],
    ) -> dict[str, object]: ...


def _round(value: float, digits: int) -> float:
    return round(value, digits)


def normalize_optimizer_level(level: str | None) -> str:
    normalized = (level or "level0_risk_parity").strip().lower().replace("-", "_")
    return LEVEL_ALIASES.get(normalized, "level0_risk_parity")


def _liquidity_aware_drift_band(symbol: str, quote: Quote) -> float:
    baseline_spread = float(ETF_QUOTE_METADATA.get(symbol, {}).get("spread_pct", 0.0))
    if baseline_spread > 0 and quote.spread_pct >= baseline_spread * 2:
        return 0.03
    return 0.015


def _sweep_leftover_cash(
    *,
    orders: list[TradeOrder],
    quotes: dict[str, Quote],
    leftover_cash: float,
) -> float:
    if leftover_cash < 1.0:
        return _round(leftover_cash, 2)

    sweep_quote = quotes.get("SHV")
    if sweep_quote is None or sweep_quote.price <= 0:
        return _round(leftover_cash, 2)

    raw_shares = leftover_cash / sweep_quote.price
    sweep_shares = math.floor(raw_shares * 10_000) / 10_000
    sweep_shares = _round(sweep_shares, 4)
    if sweep_shares <= 0:
        return _round(leftover_cash, 2)

    sweep_notional = _round(sweep_shares * sweep_quote.price, 2)
    if sweep_notional <= 0:
        return _round(leftover_cash, 2)

    orders.append(
        TradeOrder(
            symbol="SHV",
            action="buy",
            shares=sweep_shares,
            price=sweep_quote.price,
            notional=sweep_notional,
            reason="cash_sweep",
        )
    )
    return _round(leftover_cash - sweep_notional, 2)


def mark_tax_lot_prices(
    *,
    tax_lots: list[TaxLot],
    quotes: dict[str, Quote],
) -> None:
    for lot in tax_lots:
        quote = quotes.get(lot.symbol)
        if quote is None:
            continue
        lot.last_mark_price = _round(quote.price, 2)
        if lot.status == "open":
            lot.unrealized_gain_loss = _round(
                (quote.price - lot.cost_basis) * lot.shares,
                2,
            )


def _active_wash_sale_symbols(
    wash_sale_windows: list[WashSaleWindow],
    *,
    as_of: date,
) -> set[str]:
    active_symbols: set[str] = set()
    for window in wash_sale_windows:
        if window.expires_at < as_of:
            continue
        active_symbols.add(window.symbol)
        active_symbols.add(window.replacement_symbol)
    return active_symbols


def evaluate_tax_harvest_candidates(
    *,
    tax_lots: list[TaxLot],
    held_away_symbols: list[str],
    wash_sale_windows: list[WashSaleWindow],
    quotes: dict[str, Quote],
    rebalancing_symbols: set[str] | None = None,
    as_of: date | None = None,
) -> list[TaxHarvestCandidate]:
    evaluation_date = as_of or date.today()
    held_away = set(held_away_symbols)
    blocked_symbols = rebalancing_symbols or set()
    active_wash_sale_symbols = _active_wash_sale_symbols(
        wash_sale_windows,
        as_of=evaluation_date,
    )

    candidates: list[TaxHarvestCandidate] = []
    for lot in tax_lots:
        if lot.status != "open" or lot.shares <= 0:
            continue

        quote = quotes.get(lot.symbol)
        if quote is None or lot.cost_basis <= 0:
            continue

        loss_amount = _round((quote.price - lot.cost_basis) * lot.shares, 2)
        if loss_amount >= -TLH_MIN_LOSS_DOLLARS:
            continue

        loss_pct = _round(abs((quote.price - lot.cost_basis) / lot.cost_basis), 4)
        if loss_pct < TLH_MIN_LOSS_PCT:
            continue

        replacement_symbol = TLH_REPLACEMENT_MAP.get(lot.symbol)
        blocked_reason = None

        replacement_quote = quotes.get(replacement_symbol) if replacement_symbol else None
        replacement_notional = _round(lot.shares * quote.price, 2)
        replacement_shares = (
            _round(replacement_notional / replacement_quote.price, 4)
            if replacement_quote and replacement_quote.price > 0
            else 0.0
        )

        if lot.account_tax_status != "taxable":
            blocked_reason = "non_taxable_account"
        elif replacement_symbol is None:
            blocked_reason = "no_replacement_security"
        elif replacement_quote is None or replacement_quote.price <= 0:
            blocked_reason = "replacement_quote_unavailable"
        elif lot.symbol in blocked_symbols or replacement_symbol in blocked_symbols:
            blocked_reason = "symbol_already_rebalancing"
        elif lot.symbol in held_away or replacement_symbol in held_away:
            blocked_reason = "held_away_account_conflict"
        elif (
            lot.symbol in active_wash_sale_symbols
            or replacement_symbol in active_wash_sale_symbols
        ):
            blocked_reason = "wash_sale_window_active"

        narrative = (
            f"Harvest {lot.symbol} into {replacement_symbol}."
            if blocked_reason is None
            else f"Harvest blocked for {lot.symbol}: {blocked_reason.replace('_', ' ')}."
        )
        candidates.append(
            TaxHarvestCandidate(
                lot_id=lot.lot_id,
                sell_symbol=lot.symbol,
                replacement_symbol=replacement_symbol or lot.symbol,
                shares=lot.shares,
                loss_amount=_round(abs(loss_amount), 2),
                loss_pct=loss_pct,
                replacement_shares=replacement_shares,
                replacement_notional=replacement_notional,
                account_id=lot.account_id,
                account_tax_status=lot.account_tax_status,
                blocked_reason=blocked_reason,
                narrative=narrative,
            )
        )

    return candidates


def compile_tax_harvest_orders(
    *,
    candidates: list[TaxHarvestCandidate],
    quotes: dict[str, Quote],
) -> tuple[list[TradeOrder], float]:
    orders: list[TradeOrder] = []
    leftover_cash = 0.0
    for candidate in candidates:
        if candidate.blocked_reason is not None:
            continue

        sell_quote = quotes.get(candidate.sell_symbol)
        replacement_quote = quotes.get(candidate.replacement_symbol)
        if sell_quote is None or replacement_quote is None:
            continue

        sell_notional = _round(candidate.shares * sell_quote.price, 2)
        buy_notional = _round(
            candidate.replacement_shares * replacement_quote.price,
            2,
        )

        orders.append(
            TradeOrder(
                symbol=candidate.sell_symbol,
                action="sell",
                shares=_round(candidate.shares, 4),
                price=sell_quote.price,
                notional=sell_notional,
                reason="tax_loss_harvest_sell",
            )
        )
        orders.append(
            TradeOrder(
                symbol=candidate.replacement_symbol,
                action="buy",
                shares=_round(candidate.replacement_shares, 4),
                price=replacement_quote.price,
                notional=buy_notional,
                reason="tax_loss_harvest_buy",
            )
        )
        leftover_cash += _round(sell_notional - buy_notional, 2)

    return orders, _round(leftover_cash, 2)


class PythonLevel0Optimizer:
    def __init__(self, *, target_level: str = "level0_risk_parity") -> None:
        self.target_level = normalize_optimizer_level(target_level)

    def compile_orders(
        self,
        *,
        current_value: float,
        holdings: list[Holding],
        quotes: dict[str, Quote],
    ) -> dict[str, object]:
        optimizer_level = "level0_risk_parity"
        optimizer_requested_level = self.target_level
        optimizer_fallback_reason = (
            None
            if optimizer_requested_level == optimizer_level
            else "deterministic_level0_fallback"
        )
        if current_value <= 0:
            return {
                "orders": [],
                "drift_score": 0.0,
                "blocked_reasons": [],
                "leftover_cash": 0.0,
                "optimizer_level": optimizer_level,
                "optimizer_requested_level": optimizer_requested_level,
                "optimizer_fallback_reason": optimizer_fallback_reason,
            }

        orders: list[TradeOrder] = []
        blocked_reasons: list[str] = []
        drift_score = 0.0
        leftover_cash = 0.0

        for holding in holdings:
            quote = quotes.get(holding.symbol)
            if quote is None:
                continue

            current_weight = (holding.shares * quote.price) / current_value
            drift = holding.target_weight - current_weight
            drift_score += abs(drift)

            if abs(drift) < _liquidity_aware_drift_band(holding.symbol, quote):
                continue

            target_notional = current_value * holding.target_weight
            current_notional = holding.shares * quote.price
            notional_delta = _round(target_notional - current_notional, 2)
            if abs(notional_delta) < 0.01:
                continue

            shares = _round(abs(notional_delta / quote.price), 4)
            if shares <= 0:
                continue

            action = "buy" if notional_delta > 0 else "sell"
            leftover_cash += -abs(notional_delta) if action == "buy" else abs(notional_delta)
            orders.append(
                TradeOrder(
                    symbol=holding.symbol,
                    action=action,
                    shares=shares,
                    price=quote.price,
                    notional=abs(notional_delta),
                    reason="target_weight_gap",
                )
            )
            if quote.spread_pct > 0.01 and "illiquid_market" not in blocked_reasons:
                blocked_reasons.append("illiquid_market")

        leftover_cash = _sweep_leftover_cash(
            orders=orders,
            quotes=quotes,
            leftover_cash=leftover_cash,
        )

        return {
            "orders": orders,
            "drift_score": _round(drift_score / 2.0, 4),
            "blocked_reasons": blocked_reasons,
            "leftover_cash": _round(leftover_cash, 2),
            "optimizer_level": optimizer_level,
            "optimizer_requested_level": optimizer_requested_level,
            "optimizer_fallback_reason": optimizer_fallback_reason,
        }


class RustLevel0Optimizer:
    def __init__(
        self,
        *,
        cargo_binary: str | None = None,
        manifest_path: str | None = None,
        target_level: str = "level0_risk_parity",
    ) -> None:
        repo_root = Path(__file__).resolve().parents[4]
        self.cargo_binary = cargo_binary or os.getenv(
            "RUST_CARGO",
            "cargo",
        )
        self.manifest_path = Path(manifest_path or repo_root / "crates/optimizer/Cargo.toml")
        self.binary_path = self.manifest_path.parent / "target/debug/apie_order_compiler"
        self.target_level = normalize_optimizer_level(target_level)

    def compile_orders(
        self,
        *,
        current_value: float,
        holdings: list[Holding],
        quotes: dict[str, Quote],
    ) -> dict[str, object]:
        payload = {
            "current_value": current_value,
            "target_level": self.target_level,
            "holdings": [
                {
                    "symbol": holding.symbol,
                    "shares": holding.shares,
                    "target_weight": holding.target_weight,
                }
                for holding in holdings
            ],
            "quotes": {
                symbol: {
                    "symbol": quote.symbol,
                    "price": quote.price,
                    "spread_pct": quote.spread_pct,
                    "is_stale": quote.is_stale,
                }
                for symbol, quote in quotes.items()
            },
        }
        output = self._run_compiler(payload)
        return {
            "orders": [
                TradeOrder(
                    symbol=item["symbol"],
                    action=item["action"],
                    shares=float(item["shares"]),
                    price=float(item["price"]),
                    notional=float(item["notional"]),
                    reason=item["reason"],
                )
                for item in output["orders"]
            ],
            "drift_score": float(output["drift_score"]),
            "blocked_reasons": list(output["blocked_reasons"]),
            "leftover_cash": float(output["leftover_cash"]),
            "optimizer_level": output["optimizer_level"],
            "optimizer_requested_level": output["optimizer_requested_level"],
            "optimizer_fallback_reason": output["optimizer_fallback_reason"],
        }

    def _run_compiler(self, payload: dict[str, object]) -> dict[str, object]:
        input_json = json.dumps(payload)
        command: list[str]
        if self._can_use_compiled_binary():
            command = [str(self.binary_path)]
        else:
            command = [
                self.cargo_binary,
                "run",
                "--quiet",
                "--manifest-path",
                str(self.manifest_path),
                "--bin",
                "apie_order_compiler",
            ]
        completed = subprocess.run(
            command,
            input=input_json,
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(completed.stdout)

    def _can_use_compiled_binary(self) -> bool:
        if not self.binary_path.exists():
            return False

        binary_mtime = self.binary_path.stat().st_mtime
        source_paths = (
            self.manifest_path,
            self.manifest_path.parent / "src/lib.rs",
            self.manifest_path.parent / "src/main.rs",
        )
        return all(
            not source_path.exists() or source_path.stat().st_mtime <= binary_mtime
            for source_path in source_paths
        )
