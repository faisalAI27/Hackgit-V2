from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import Literal


@dataclass(frozen=True)
class StorageConfig:
    backend: Literal["sqlite", "memory"] = "sqlite"
    sqlite_path: str = "aidbridge.db"

    @staticmethod
    def from_env() -> "StorageConfig":
        backend = os.getenv("AIDBRIDGE_STORAGE_BACKEND", "sqlite").strip().lower()
        if backend not in {"sqlite", "memory"}:
            backend = "sqlite"
        return StorageConfig(
            backend=backend,
            sqlite_path=os.getenv("AIDBRIDGE_SQLITE_PATH", "aidbridge.db"),
        )


@dataclass(frozen=True)
class Settings:
    max_allocation: float = 5000.0
    starting_budget: float = 15000.0
    poverty_line_monthly_per_person: float = 1200.0
    storage: StorageConfig = field(default_factory=StorageConfig)

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            max_allocation=float(os.getenv("AIDBRIDGE_MAX_ALLOCATION", "5000")),
            starting_budget=float(os.getenv("AIDBRIDGE_STARTING_BUDGET", "15000")),
            poverty_line_monthly_per_person=float(
                os.getenv("AIDBRIDGE_POVERTY_LINE_MONTHLY_PER_PERSON", "1200")
            ),
            storage=StorageConfig.from_env(),
        )
