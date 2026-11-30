from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ConfigTests(unittest.TestCase):
    def test_load_branch_env_reads_secret_file_without_overriding_existing_env(self) -> None:
        from app.config import load_branch_env

        with tempfile.TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".secrets" / ".env"
            env_path.parent.mkdir(parents=True, exist_ok=True)
            env_path.write_text("FMP_API_KEY=from-file\nMARKET_PROVIDER=fmp\n")

            with patch.dict(os.environ, {"FMP_API_KEY": "already-set"}, clear=True):
                load_branch_env(env_path=env_path)

                self.assertEqual(os.environ["FMP_API_KEY"], "already-set")
                self.assertEqual(os.environ["MARKET_PROVIDER"], "fmp")

    def test_get_settings_reads_database_and_market_clock_policy(self) -> None:
        from app.config import get_settings

        with patch.dict(
            os.environ,
            {
                "DATABASE_BACKEND": "postgres",
                "DATABASE_URL": "postgresql://demo:demo@localhost:5432/apie",
                "OPTIMIZER_BACKEND": "rust",
                "MARKET_CLOCK_POLICY": "presentation",
            },
            clear=True,
        ):
            settings = get_settings()

        self.assertEqual(settings.database_backend, "postgres")
        self.assertEqual(settings.database_url, "postgresql://demo:demo@localhost:5432/apie")
        self.assertEqual(settings.optimizer_backend, "rust")
        self.assertEqual(settings.market_clock_policy, "presentation")

    def test_get_settings_reads_clickhouse_sidecar_configuration(self) -> None:
        from app.config import get_settings

        with patch.dict(
            os.environ,
            {
                "ANALYTICS_BACKEND": "clickhouse",
                "CLICKHOUSE_URL": "http://clickhouse:8123",
                "CLICKHOUSE_DATABASE": "apie_demo",
                "CLICKHOUSE_USER": "demo",
                "CLICKHOUSE_PASSWORD": "secret",
            },
            clear=True,
        ):
            settings = get_settings()

        self.assertEqual(settings.analytics_backend, "clickhouse")
        self.assertEqual(settings.clickhouse_url, "http://clickhouse:8123")
        self.assertEqual(settings.clickhouse_database, "apie_demo")
        self.assertEqual(settings.clickhouse_user, "demo")
        self.assertEqual(settings.clickhouse_password, "secret")


if __name__ == "__main__":
    unittest.main()
