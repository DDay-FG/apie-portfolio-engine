from __future__ import annotations

import unittest

import httpx

from app.services.analytics_queries import ClickHouseAnalyticsQueryService


class ClickHouseAnalyticsQueryServiceTests(unittest.TestCase):
    def test_market_reliability_queries_serving_table_and_parses_rows(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "provider_name": "fmp",
                            "symbol": "VTI",
                            "sample_count": 14,
                            "stale_rate": 1.0,
                            "reliability_score": 0.0,
                        }
                    ]
                },
            )

        query_service = ClickHouseAnalyticsQueryService(
            base_url="http://clickhouse:8123",
            database="apie",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )

        rows = query_service.market_reliability(limit=25)

        self.assertEqual(rows[0]["symbol"], "VTI")
        self.assertIn(
            "FROM apie.serving_market_reliability_current",
            captured_requests[0].content.decode("utf-8"),
        )
        self.assertIn("LIMIT 25", captured_requests[0].content.decode("utf-8"))
        self.assertIn("FORMAT JSON", captured_requests[0].content.decode("utf-8"))

    def test_rebalance_priority_clamps_limit(self) -> None:
        captured_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            return httpx.Response(200, json={"data": []})

        query_service = ClickHouseAnalyticsQueryService(
            base_url="http://clickhouse:8123",
            database="apie",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )

        query_service.rebalance_priority(limit=500)

        self.assertIn("LIMIT 100", captured_requests[0].content.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
