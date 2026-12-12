"""Runtime settings from the environment, plus model prices."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _project_root() -> Path:
    """The repository root when running from a checkout, else the working directory."""
    if os.environ.get("OPSPILOT_HOME"):
        return Path(os.environ["OPSPILOT_HOME"])
    checkout = Path(__file__).resolve().parents[3]
    return checkout if (checkout / "pyproject.toml").exists() else Path.cwd()


ROOT = _project_root()


@dataclass(frozen=True)
class Settings:
    """Runtime settings. Business rules (limits, house rules, owners) are not here: they are
    per-client policies, versioned in each workspace (see core/policy.py)."""

    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("OPSPILOT_DATA", ROOT / "data")))
    model: str = field(default_factory=lambda: os.environ.get("OPSPILOT_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: os.environ.get("OPSPILOT_EFFORT", "medium"))
    max_steps: int = field(default_factory=lambda: int(os.environ.get("OPSPILOT_MAX_STEPS", "12")))
    concurrency: int = field(default_factory=lambda: int(os.environ.get("OPSPILOT_CONCURRENCY", "2")))
    max_attempts: int = 3


# USD per million tokens: (input, output, cache read). Cache writes bill at 1.25x input.
# Keep in sync with the provider's price page.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-fable-5-2": (8.0, 40.0, 0.20),
}


def cost_usd(
    model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0
) -> float:
    price_in, price_out, price_cache = PRICES.get(model, (0.0, 0.0, 0.0))
    return (
        input_tokens * price_in
        + output_tokens * price_out
        + cache_read * price_cache
        + cache_write * price_in * 1.25
    ) / 1_000_000


def get_settings() -> Settings:
    return Settings()
