from __future__ import annotations

import importlib
import os
import sys
import unittest
from unittest.mock import patch


class AppBootstrapTests(unittest.TestCase):
    def test_import_builds_in_memory_repository_by_default(self) -> None:
        sys.modules.pop("app.main", None)

        module = importlib.import_module("app.main")

        self.assertEqual(module.settings.database_backend, "memory")
        self.assertEqual(module.repository.__class__.__name__, "InMemoryRepository")

    def test_import_fails_when_fmp_provider_selected_without_key(self) -> None:
        import app.config as config_module
        import app.providers.factory as factory_module

        with patch.dict(os.environ, {"MARKET_PROVIDER": "fmp"}, clear=True), patch.object(
            config_module,
            "load_branch_env",
        ), patch.object(
            factory_module,
            "load_branch_env",
        ):
            sys.modules.pop("app.main", None)

            with self.assertRaisesRegex(RuntimeError, "FMP_API_KEY"):
                importlib.import_module("app.main")

    def test_import_builds_postgres_repository_when_database_backend_is_postgres(self) -> None:
        import app.config as config_module
        import app.providers.factory as factory_module

        with patch.dict(
            os.environ,
            {
                "DATABASE_BACKEND": "postgres",
                "DATABASE_URL": "postgresql://demo:demo@localhost:5432/apie",
            },
            clear=True,
        ), patch.object(config_module, "load_branch_env"), patch.object(
            factory_module, "load_branch_env"
        ):
            sys.modules.pop("app.main", None)
            module = importlib.import_module("app.main")

        self.assertEqual(module.settings.database_backend, "postgres")
        self.assertEqual(module.repository.__class__.__name__, "PostgresRepository")


if __name__ == "__main__":
    unittest.main()
