"""V7.6 read-only historical dataset quality diagnostics.

Checks structure, chronology, OHLC geometry, optional volume completeness and
interval gaps. It never authenticates source provenance, exchange origin or licensing.
"""
from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Any

_REQUIRED = ("timestamp", "open", "high", "low", "close")


def _parse_timestamp(value: Any, row_number: int) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"row {row_number}: timestamp must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"row {row_number}: invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"row {row_number}: timestamp must include a timezone")
    return parsed


def assess_dataset_quality(
    rows: list[dict[str, Any]],
    interval_seconds: int | None = None,
    dataset_label: str | None = None,
) -> dict[str, Any]:
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("at least two rows are required")
    if len(rows) > 20000:
        raise ValueError("dataset exceeds 20000 rows")
    if interval_seconds is not None and (
        not isinstance(interval_seconds, int) or isinstance(interval_seconds, bool) or interval_seconds <= 0
    ):
        raise ValueError("interval_seconds must be a positive integer")

    timestamps: list[datetime] = []
    volume_present = 0
    volume_missing = 0
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"row {index}: each row must be an object")
        missing = [field for field in _REQUIRED if field not in row]
        if missing:
            raise ValueError(f"row {index}: missing fields: {', '.join(missing)}")
        timestamps.append(_parse_timestamp(row["timestamp"], index))
        values: dict[str, float] = {}
        for field in ("open", "high", "low", "close"):
            try:
                values[field] = float(row[field])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"row {index}: {field} must be numeric") from exc
            if not isfinite(values[field]) or values[field] <= 0:
                raise ValueError(f"row {index}: {field} must be finite and positive")
        if values["low"] > min(values["open"], values["close"]):
            raise ValueError(f"row {index}: low exceeds open or close")
        if values["high"] < max(values["open"], values["close"]):
            raise ValueError(f"row {index}: high is below open or close")
        if values["low"] > values["high"]:
            raise ValueError(f"row {index}: low exceeds high")

        if "volume" not in row or row["volume"] is None or row["volume"] == "":
            volume_missing += 1
        else:
            try:
                volume = float(row["volume"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"row {index}: volume must be numeric when supplied") from exc
            if not isfinite(volume) or volume < 0:
                raise ValueError(f"row {index}: volume must be finite and non-negative")
            volume_present += 1

    gaps: list[dict[str, int]] = []
    for index in range(1, len(timestamps)):
        delta = (timestamps[index] - timestamps[index - 1]).total_seconds()
        if delta == 0:
            raise ValueError(f"row {index + 1}: duplicate timestamp")
        if delta < 0:
            raise ValueError(f"row {index + 1}: timestamps must be strictly increasing")
        if interval_seconds is not None and delta > interval_seconds:
            missing_count = max(0, int(delta // interval_seconds) - 1)
            if missing_count:
                gaps.append({
                    "after_row": index,
                    "before_row": index + 1,
                    "elapsed_seconds": int(delta),
                    "estimated_missing_intervals": missing_count,
                })

    if volume_present == len(rows):
        volume_status = "COMPLETE"
    elif volume_present == 0:
        volume_status = "NOT_PROVIDED"
    else:
        volume_status = "PARTIALLY_MISSING"

    if gaps:
        quality_status = "VALID_WITH_INTERVAL_GAPS"
    elif volume_status == "PARTIALLY_MISSING":
        quality_status = "VALID_WITH_PARTIAL_VOLUME"
    else:
        quality_status = "STRUCTURE_VALID"

    return {
        "engine": "V7.6_DATA_QUALITY",
        "dataset_label": dataset_label or "USER_SUPPLIED_DATASET",
        "rows": len(rows),
        "first_timestamp": timestamps[0].isoformat(),
        "last_timestamp": timestamps[-1].isoformat(),
        "timezone_aware": True,
        "strictly_increasing": True,
        "duplicate_timestamps": 0,
        "volume_status": volume_status,
        "volume_rows_present": volume_present,
        "volume_rows_missing": volume_missing,
        "interval_seconds_checked": interval_seconds,
        "gap_count": len(gaps),
        "gaps": gaps,
        "quality_status": quality_status,
        "source_authenticity": "NOT_VERIFIED",
        "exchange_origin": "NOT_VERIFIED",
        "licensing_status": "NOT_VERIFIED",
        "classification": "READ_ONLY_DATASET_STRUCTURE_AND_COMPLETENESS_DIAGNOSTICS",
        "missing_values_fabricated": False,
        "real_orders_enabled": False,
        "paper_only": True,
        "is_trade_signal": False,
        "limitations": [
            "Valid structure does not prove that data came from an exchange.",
            "This check does not verify data licensing, correctness or completeness outside the supplied rows.",
            "Estimated interval gaps are diagnostics; missing candles are never generated.",
            "No forecasts, BUY/SELL instructions or orders are produced.",
        ],
    }
