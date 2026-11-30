from __future__ import annotations

import unittest
from datetime import UTC, datetime

from app.services.market_session import is_live_execution_window_open


class MarketSessionTests(unittest.TestCase):
    def test_market_session_opens_after_first_thirty_minutes(self) -> None:
        self.assertTrue(
            is_live_execution_window_open(
                datetime(2026, 3, 18, 14, 5, tzinfo=UTC)
            )
        )

    def test_market_session_blocks_opening_half_hour(self) -> None:
        self.assertFalse(
            is_live_execution_window_open(
                datetime(2026, 3, 18, 13, 45, tzinfo=UTC)
            )
        )

    def test_market_session_blocks_last_half_hour(self) -> None:
        self.assertFalse(
            is_live_execution_window_open(
                datetime(2026, 3, 18, 19, 45, tzinfo=UTC)
            )
        )

    def test_market_session_blocks_weekends(self) -> None:
        self.assertFalse(
            is_live_execution_window_open(
                datetime(2026, 3, 21, 15, 0, tzinfo=UTC)
            )
        )
