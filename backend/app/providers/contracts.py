
"""Read-only normalized market-data contract with explicit provenance and freshness."""

from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from typing import Any


@dataclass(frozen=True)
class MarketTick:
    symbol: str
    last_price: float
    exchange_timestamp: datetime
    received_timestamp: datetime
    source: str
    delayed: bool = False

    @property
    def age_seconds(self) -> float:
        return (
            self.received_timestamp - self.exchange_timestamp
        ).total_seconds()

    @property
    def freshness(self) -> str:
        if self.delayed:
            return "DELAYED"

        age = self.age_seconds

        if age < -60:
            return "CLOCK_SKEW"

        return "FRESH" if age <= 15 else "STALE"

    @property
    def data_classification(self) -> str:
        source = self.source.upper()

        if source.startswith(("SIMULATED_", "SYNTHETIC_")):
            return "SYNTHETIC_NOT_MARKET_DATA"

        if source.startswith(("HISTORICAL_", "USER_SUPPLIED_")):
            return "HISTORICAL_NOT_LIVE"

        if source.startswith("ANGEL_ONE_"):
            return "PROVIDER_LABEL_UNVERIFIED"

        if source.startswith(("AUTHORIZED_", "NSE_")):
            return "EXTERNAL_SOURCE_REQUIRES_VERIFICATION"

        return "UNKNOWN_SOURCE"


def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if isinstance(value, str):
        try:
            timestamp = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"invalid {field_name}"
            ) from exc

    elif isinstance(value, datetime):
        timestamp = value

    else:
        raise ValueError(f"{field_name} is required")

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError(
            f"{field_name} must include timezone"
        )

    return timestamp.astimezone(timezone.utc)


def parse_tick(
    payload: dict[str, Any],
    source: str,
    received_at=None,
) -> MarketTick:

    if not isinstance(payload, dict):
        raise ValueError("tick must be an object")

    symbol = str(payload.get("symbol", "")).strip().upper()

    if (
        not symbol
        or len(symbol) > 40
        or not symbol.replace("_", "").replace("-", "").isalnum()
    ):
        raise ValueError("invalid symbol")

    try:
        price = float(payload["last_price"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("last_price must be numeric") from exc

    if not isfinite(price) or price <= 0:
        raise ValueError(
            "last_price must be a finite positive number"
        )

    exchange_ts = _parse_timestamp(
        payload.get("exchange_timestamp"),
        "exchange_timestamp",
    )

    received_value = (
        received_at
        if received_at is not None
        else datetime.now(timezone.utc)
    )

    received = _parse_timestamp(
        received_value,
        "received_timestamp",
    )

    now = datetime.now(timezone.utc)

    if (received - now).total_seconds() > 60:
        raise ValueError(
            "received_timestamp is more than 60 seconds in the future"
        )

    delayed_value = payload.get("delayed", False)

    if not isinstance(delayed_value, bool):
        raise ValueError("delayed must be a boolean")

    source_name = str(source or "").strip().upper()

    if not source_name or len(source_name) > 80:
        raise ValueError(
            "source must be a non-empty label of at most 80 characters"
        )

    tick = MarketTick(
        symbol=symbol,
        last_price=price,
        exchange_timestamp=exchange_ts,
        received_timestamp=received,
        source=source_name,
        delayed=delayed_value,
    )

    if tick.freshness == "CLOCK_SKEW":
        raise ValueError(
            "exchange_timestamp is more than 60 seconds in the future"
        )

    return tick
