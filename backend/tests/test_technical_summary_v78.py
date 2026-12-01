from datetime import datetime, timedelta, timezone
import pytest

from app.technical_summary import build_technical_summary


def sample_rows(n=80):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    previous = 25000.0
    for i in range(n):
        close = 25000.0 + i * 1.25 + ((i % 5) - 2) * 0.4
        rows.append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": previous,
            "high": max(previous, close) + 2.0,
            "low": min(previous, close) - 2.0,
            "close": close,
        })
        previous = close
    return rows


def test_v78_calculates_indicators_and_keeps_research_only_labels():
    result = build_technical_summary(sample_rows(), interval_seconds=300)
    assert result["engine"] == "V7.8_DESCRIPTIVE_TECHNICAL_SUMMARY"
    assert result["moving_averages"]["ema_9"] is not None
    assert result["moving_averages"]["ema_21"] is not None
    assert result["moving_averages"]["ema_50"] is not None
    assert result["rsi"]["latest"] is not None
    assert result["macd"]["line"] is not None
    assert result["macd"]["signal"] is not None
    assert result["atr"]["latest"] is not None
    assert result["is_forecast"] is False
    assert result["is_trade_signal"] is False
    assert result["investment_advice"] is False
    assert result["real_orders_enabled"] is False
    assert result["paper_only"] is True


def test_short_series_does_not_fabricate_long_period_values():
    result = build_technical_summary(sample_rows(20))
    assert result["moving_averages"]["ema_9"] is not None
    assert result["moving_averages"]["ema_21"] is None
    assert result["moving_averages"]["ema_50"] is None
    assert result["rsi"]["latest"] is not None
    assert result["macd"]["signal"] is None
    assert result["atr"]["latest"] is not None


def test_invalid_rows_are_rejected():
    rows = sample_rows()
    rows[2]["high"] = rows[2]["low"] - 1
    with pytest.raises(ValueError):
        build_technical_summary(rows)


def test_missing_volume_is_not_required_or_fabricated():
    result = build_technical_summary(sample_rows())
    assert result["dataset_quality"]["volume_status"] == "NOT_PROVIDED"
    assert result["dataset_quality"]["missing_values_fabricated"] is False
