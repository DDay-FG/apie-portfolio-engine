from __future__ import annotations

from typing import Protocol

from app.domain.models import ProviderConnection


class BankProviderError(RuntimeError):
    pass


class BankProviderNotConfiguredError(BankProviderError):
    pass


class BankProvider(Protocol):
    provider_name: str

    def list_options(self) -> list[dict[str, object]]: ...

    def connect(self, *, persona: str | None = None, **kwargs) -> ProviderConnection: ...
