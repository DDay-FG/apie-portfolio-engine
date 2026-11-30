from __future__ import annotations

import unittest

from app.services.optimizer import PythonLevel0Optimizer, RustLevel0Optimizer
from app.services.portfolio import PortfolioService


class OptimizerServiceTests(unittest.TestCase):
    def test_python_level0_optimizer_compiles_deterministic_orders(self) -> None:
        snapshot = PortfolioService().seed_portfolio("stable_saver")
        optimizer = PythonLevel0Optimizer()

        result = optimizer.compile_orders(
            current_value=snapshot.total_value,
            holdings=snapshot.holdings,
            quotes=snapshot.quotes,
        )

        self.assertGreater(result["drift_score"], 0)
        self.assertIn("leftover_cash", result)
        self.assertEqual(result["optimizer_level"], "level0_risk_parity")
        self.assertEqual(result["optimizer_requested_level"], "level0_risk_parity")
        self.assertIsNone(result["optimizer_fallback_reason"])
        self.assertGreater(len(result["orders"]), 0)
        self.assertTrue(
            all(order.reason in {"target_weight_gap", "cash_sweep"} for order in result["orders"])
        )

    def test_rust_level0_optimizer_matches_python_fallback(self) -> None:
        snapshot = PortfolioService().seed_portfolio("stable_saver")
        python_optimizer = PythonLevel0Optimizer()
        rust_optimizer = RustLevel0Optimizer()

        python_result = python_optimizer.compile_orders(
            current_value=snapshot.total_value,
            holdings=snapshot.holdings,
            quotes=snapshot.quotes,
        )
        rust_result = rust_optimizer.compile_orders(
            current_value=snapshot.total_value,
            holdings=snapshot.holdings,
            quotes=snapshot.quotes,
        )

        self.assertEqual(
            [
                (order.symbol, order.action, round(order.shares, 4), round(order.notional, 2))
                for order in python_result["orders"]
            ],
            [
                (order.symbol, order.action, round(order.shares, 4), round(order.notional, 2))
                for order in rust_result["orders"]
            ],
        )
        self.assertAlmostEqual(
            python_result["drift_score"],
            rust_result["drift_score"],
            places=6,
        )
        self.assertEqual(python_result["leftover_cash"], rust_result["leftover_cash"])
        self.assertEqual(python_result["optimizer_level"], rust_result["optimizer_level"])
        self.assertEqual(
            python_result["optimizer_requested_level"],
            rust_result["optimizer_requested_level"],
        )
        self.assertEqual(
            python_result["optimizer_fallback_reason"],
            rust_result["optimizer_fallback_reason"],
        )


if __name__ == "__main__":
    unittest.main()
