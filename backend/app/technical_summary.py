"""V7.8 descriptive OHLC technical-statistics summary; no forecasts or trade signals."""
from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Any

from .data_quality import assess_dataset_quality


def _ema_series(values: list[float], period: int) -> list[float | None]:
    if len(values) < period:
        return [None] * len(values)
    alpha = 2.0 / (period + 1.0)
    result: list[float | None] = [None] * (period - 1)
    current = sum(values[:period]) / period
    result.append(current)
    for value in values[period:]:
        current = alpha * value + (1.0 - alpha) * current
        result.append(current)
    return result


def _wilder_series(values: list[float], period: int) -> list[float | None]:
    """Wilder-smoothed series, used for the Average True Range calculation."""
    output: list[float | None] = [None] * len(values)
    if len(values) < period:
        return output
    current = sum(values[:period]) / period
    output[period - 1] = current
    for index in range(period, len(values)):
        current = ((period - 1) * current + values[index]) / period
        output[index] = current
    return output


def _rsi_series(values: list[float], period: int = 14) -> list[float | None]:
    output: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return output
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    avg_gain = sum(max(x, 0.0) for x in changes[:period]) / period
    avg_loss = sum(max(-x, 0.0) for x in changes[:period]) / period

    def value(gain: float, loss: float) -> float:
        if loss == 0:
            return 50.0 if gain == 0 else 100.0
        return 100.0 - 100.0 / (1.0 + gain / loss)

    output[period] = value(avg_gain, avg_loss)
    for change_index in range(period, len(changes)):
        change = changes[change_index]
        avg_gain = ((period - 1) * avg_gain + max(change, 0.0)) / period
        avg_loss = ((period - 1) * avg_loss + max(-change, 0.0)) / period
        output[change_index + 1] = value(avg_gain, avg_loss)
    return output


def build_technical_summary(
    rows: list[dict[str, Any]],
    interval_seconds: int | None = None,
    dataset_label: str | None = None,
) -> dict[str, Any]:
    """Calculate descriptive EMA/RSI/MACD/ATR values from supplied chronological OHLC rows."""
    quality = assess_dataset_quality(
        rows, interval_seconds=interval_seconds, dataset_label=dataset_label
    )
    closes = [float(row["close"]) for row in rows]
    highs = [float(row["high"]) for row in rows]
    lows = [float(row["low"]) for row in rows]

    if any(not isfinite(x) for x in closes + highs + lows):
        raise ValueError("OHLC values must be finite")

    ema9 = _ema_series(closes, 9)
    ema21 = _ema_series(closes, 21)
    ema50 = _ema_series(closes, 50)
    rsi14 = _rsi_series(closes, 14)

    ema12 = _ema_series(closes, 12)
    ema26 = _ema_series(closes, 26)
    macd_line: list[float | None] = [
        (a - b) if a is not None and b is not None else None
        for a, b in zip(ema12, ema26)
    ]
    valid_macd = [x for x in macd_line if x is not None]
    signal_valid = _ema_series(valid_macd, 9)
    signal_line: list[float | None] = [None] * (len(macd_line) - len(signal_valid)) + signal_valid
    histogram = [
        (m - s) if m is not None and s is not None else None
        for m, s in zip(macd_line, signal_line)
    ]

    true_ranges: list[float] = []
    for index, (high, low) in enumerate(zip(highs, lows)):
        if index == 0:
            true_ranges.append(high - low)
        else:
            previous_close = closes[index - 1]
            true_ranges.append(max(
                high - low,
                abs(high - previous_close),
                abs(low - previous_close),
            ))
    atr14 = _wilder_series(true_ranges, 14)

    def latest(values: list[float | None]) -> float | None:
        for item in reversed(values):
            if item is not None:
                return round(item, 6)
        return None

    latest_timestamp = rows[-1]["timestamp"]
    # Dataset quality enforces timezone-aware, strictly increasing timestamps.
    datetime.fromisoformat(str(latest_timestamp).replace("Z", "+00:00"))

    return {
        "engine": "V7.8_DESCRIPTIVE_TECHNICAL_SUMMARY",
        "dataset_quality": quality,
        "latest_observation": {
            "timestamp": latest_timestamp,
            "close": round(closes[-1], 6),
        },
        "moving_averages": {
            "ema_9": latest(ema9),
            "ema_21": latest(ema21),
            "ema_50": latest(ema50),
            "available_observations": {
                "ema_9": sum(x is not None for x in ema9),
                "ema_21": sum(x is not None for x in ema21),
                "ema_50": sum(x is not None for x in ema50),
            },
        },
        "rsi": {"period": 14, "latest": latest(rsi14)},
        "macd": {
            "fast_period": 12,
            "slow_period": 26,
            "signal_period": 9,
            "line": latest(macd_line),
            "signal": latest(signal_line),
            "histogram": latest(histogram),
        },
        "atr": {"period": 14, "latest": latest(atr14)},
        "data_basis": "USER_SUPPLIED_HISTORICAL_OHLC",
        "classification": "DESCRIPTIVE_HISTORICAL_INDICATOR_STATISTICS_ONLY",
        "is_forecast": False,
        "is_trade_signal": False,
        "investment_advice": False,
        "real_orders_enabled": False,
        "paper_only": True,
        "limitations": [
            "Indicators describe only the supplied historical OHLC rows.",
            "EMA, RSI, MACD and ATR are descriptive calculations, not predictions.",
            "Values are unavailable until enough observations exist; no values are fabricated.",
            "Dataset structure validation does not authenticate exchange origin or licensing.",
            "No BUY/SELL instruction, entry, exit, target or order is produced.",
        ],
    }
