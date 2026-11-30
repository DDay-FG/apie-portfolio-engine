use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct QuoteInput {
    pub symbol: String,
    pub price: f64,
    pub spread_pct: f64,
    pub is_stale: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HoldingInput {
    pub symbol: String,
    pub shares: f64,
    pub target_weight: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct OrderOutput {
    pub symbol: String,
    pub action: String,
    pub shares: f64,
    pub price: f64,
    pub notional: f64,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OrderCompilerInput {
    pub current_value: f64,
    pub target_level: Option<String>,
    pub holdings: Vec<HoldingInput>,
    pub quotes: BTreeMap<String, QuoteInput>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct OrderCompilerOutput {
    pub orders: Vec<OrderOutput>,
    pub drift_score: f64,
    pub blocked_reasons: Vec<String>,
    pub leftover_cash: f64,
    pub optimizer_level: String,
    pub optimizer_requested_level: String,
    pub optimizer_fallback_reason: Option<String>,
}

pub fn normalize_inverse_volatility(volatilities: &[f64]) -> Vec<f64> {
    let mut inverse: Vec<f64> = volatilities
        .iter()
        .map(|value| if *value <= 0.0 { 0.0 } else { 1.0 / value })
        .collect();

    let total: f64 = inverse.iter().sum();
    if total == 0.0 {
        let fallback = 1.0 / volatilities.len() as f64;
        return volatilities.iter().map(|_| fallback).collect();
    }

    for value in &mut inverse {
        *value /= total;
    }
    inverse
}

pub fn compile_level0_orders(input: OrderCompilerInput) -> OrderCompilerOutput {
    let requested_level = normalize_optimizer_level(input.target_level.as_deref());
    let optimizer_level = "level0_risk_parity".to_string();
    let optimizer_fallback_reason = if requested_level == optimizer_level {
        None
    } else {
        Some("deterministic_level0_fallback".to_string())
    };
    if input.current_value <= 0.0 {
        return OrderCompilerOutput {
            orders: vec![],
            drift_score: 0.0,
            blocked_reasons: vec![],
            leftover_cash: 0.0,
            optimizer_level,
            optimizer_requested_level: requested_level,
            optimizer_fallback_reason,
        };
    }

    let mut orders: Vec<OrderOutput> = Vec::new();
    let mut blocked_reasons: Vec<String> = Vec::new();
    let mut drift_score = 0.0;
    let mut leftover_cash = 0.0;

    for holding in input.holdings {
        let Some(quote) = input.quotes.get(&holding.symbol) else {
            continue;
        };
        let current_weight = (holding.shares * quote.price) / input.current_value;
        let drift = holding.target_weight - current_weight;
        drift_score += drift.abs();

        if drift.abs() < liquidity_aware_drift_band(&holding.symbol, quote.spread_pct) {
            continue;
        }

        let target_notional = input.current_value * holding.target_weight;
        let current_notional = holding.shares * quote.price;
        let notional_delta = round_to(target_notional - current_notional, 2);
        if notional_delta.abs() < 0.01 {
            continue;
        }
        let share_delta = round_to((notional_delta.abs() / quote.price).abs(), 4);
        if share_delta <= 0.0 {
            continue;
        }

        let action = if notional_delta > 0.0 { "buy" } else { "sell" }.to_string();
        leftover_cash += if action == "buy" {
            -notional_delta.abs()
        } else {
            notional_delta.abs()
        };

        orders.push(OrderOutput {
            symbol: holding.symbol,
            action,
            shares: share_delta,
            price: quote.price,
            notional: notional_delta.abs(),
            reason: "target_weight_gap".to_string(),
        });

        if quote.spread_pct > 0.01
            && !blocked_reasons.iter().any(|item| item == "illiquid_market")
        {
            blocked_reasons.push("illiquid_market".to_string());
        }
    }

    leftover_cash = sweep_leftover_cash(&mut orders, &input.quotes, leftover_cash);

    OrderCompilerOutput {
        orders,
        drift_score: round_to(drift_score / 2.0, 4),
        blocked_reasons,
        leftover_cash: round_to(leftover_cash, 2),
        optimizer_level,
        optimizer_requested_level: requested_level,
        optimizer_fallback_reason,
    }
}

fn normalize_optimizer_level(target_level: Option<&str>) -> String {
    match target_level
        .unwrap_or("level0_risk_parity")
        .trim()
        .to_lowercase()
        .replace('-', "_")
        .as_str()
    {
        "level1" | "level1_black_litterman" => "level1_black_litterman".to_string(),
        "level2" | "level2_hrp" => "level2_hrp".to_string(),
        "level3" | "level3_cvar" => "level3_cvar".to_string(),
        _ => "level0_risk_parity".to_string(),
    }
}

fn liquidity_aware_drift_band(symbol: &str, spread_pct: f64) -> f64 {
    let baseline_spread = match symbol {
        "VTI" => 0.0018,
        "QQQ" => 0.0025,
        "VXUS" => 0.0024,
        "BND" => 0.0011,
        "TIP" => 0.0013,
        "SHV" => 0.0003,
        "VNQ" => 0.0022,
        _ => 0.0,
    };
    if baseline_spread > 0.0 && spread_pct >= baseline_spread * 2.0 {
        0.03
    } else {
        0.015
    }
}

fn sweep_leftover_cash(
    orders: &mut Vec<OrderOutput>,
    quotes: &BTreeMap<String, QuoteInput>,
    leftover_cash: f64,
) -> f64 {
    if leftover_cash < 1.0 {
        return round_to(leftover_cash, 2);
    }

    let Some(quote) = quotes.get("SHV") else {
        return round_to(leftover_cash, 2);
    };

    if quote.price <= 0.0 {
        return round_to(leftover_cash, 2);
    }

    let sweep_shares = floor_to(leftover_cash / quote.price, 4);
    if sweep_shares <= 0.0 {
        return round_to(leftover_cash, 2);
    }

    let sweep_notional = round_to(sweep_shares * quote.price, 2);
    if sweep_notional <= 0.0 {
        return round_to(leftover_cash, 2);
    }

    orders.push(OrderOutput {
        symbol: "SHV".to_string(),
        action: "buy".to_string(),
        shares: sweep_shares,
        price: quote.price,
        notional: sweep_notional,
        reason: "cash_sweep".to_string(),
    });

    round_to(leftover_cash - sweep_notional, 2)
}

fn round_to(value: f64, decimals: u32) -> f64 {
    let factor = 10_f64.powi(decimals as i32);
    (value * factor).round() / factor
}

fn floor_to(value: f64, decimals: u32) -> f64 {
    let factor = 10_f64.powi(decimals as i32);
    (value * factor).floor() / factor
}

#[cfg(test)]
mod tests {
    use super::{
        HoldingInput, OrderCompilerInput, QuoteInput, compile_level0_orders,
        normalize_inverse_volatility,
    };
    use std::collections::BTreeMap;

    #[test]
    fn normalizes_weights_to_one() {
        let weights = normalize_inverse_volatility(&[0.1, 0.2, 0.4]);
        let sum: f64 = weights.iter().sum();
        assert!((sum - 1.0).abs() < 1e-9);
        assert!(weights[0] > weights[1]);
        assert!(weights[1] > weights[2]);
    }

    #[test]
    fn compiles_level0_orders_with_drift_and_illiquid_detection() {
        let mut quotes = BTreeMap::new();
        quotes.insert(
            "VTI".to_string(),
            QuoteInput {
                symbol: "VTI".to_string(),
                price: 300.0,
                spread_pct: 0.005,
                is_stale: false,
            },
        );
        quotes.insert(
            "BND".to_string(),
            QuoteInput {
                symbol: "BND".to_string(),
                price: 75.0,
                spread_pct: 0.025,
                is_stale: false,
            },
        );

        let output = compile_level0_orders(OrderCompilerInput {
            current_value: 100_000.0,
            target_level: None,
            holdings: vec![
                HoldingInput {
                    symbol: "VTI".to_string(),
                    shares: 180.0,
                    target_weight: 0.65,
                },
                HoldingInput {
                    symbol: "BND".to_string(),
                    shares: 520.0,
                    target_weight: 0.35,
                },
            ],
            quotes,
        });

        assert_eq!(output.orders.len(), 2);
        assert!(output.drift_score > 0.0);
        assert_eq!(output.blocked_reasons, vec!["illiquid_market".to_string()]);
        assert_eq!(output.optimizer_level, "level0_risk_parity".to_string());
    }

    #[test]
    fn falls_back_to_level0_when_advanced_level_requested() {
        let mut quotes = BTreeMap::new();
        quotes.insert(
            "SHV".to_string(),
            QuoteInput {
                symbol: "SHV".to_string(),
                price: 110.2,
                spread_pct: 0.0003,
                is_stale: false,
            },
        );
        quotes.insert(
            "VTI".to_string(),
            QuoteInput {
                symbol: "VTI".to_string(),
                price: 300.0,
                spread_pct: 0.0018,
                is_stale: false,
            },
        );

        let output = compile_level0_orders(OrderCompilerInput {
            current_value: 100_000.0,
            target_level: Some("level2_hrp".to_string()),
            holdings: vec![
                HoldingInput {
                    symbol: "VTI".to_string(),
                    shares: 200.0,
                    target_weight: 0.55,
                },
                HoldingInput {
                    symbol: "SHV".to_string(),
                    shares: 20.0,
                    target_weight: 0.10,
                },
            ],
            quotes,
        });

        assert_eq!(output.optimizer_requested_level, "level2_hrp".to_string());
        assert_eq!(output.optimizer_level, "level0_risk_parity".to_string());
        assert_eq!(
            output.optimizer_fallback_reason,
            Some("deterministic_level0_fallback".to_string())
        );
    }
}
