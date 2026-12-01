from datetime import datetime, timedelta, timezone
import pytest
from app.research_dashboard import build_research_dashboard

def sample_rows():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    closes = [100.0, 102.0, 101.0, 104.0]
    return [{
        "timestamp": (start + timedelta(minutes=i)).isoformat(),
        "open": close - 0.5, "high": close + 1.0,
        "low": close - 1.0, "close": close, "volume": 1000 + i * 100,
    } for i, close in enumerate(closes)]

def test_dashboard_statistics_and_safety_labels():
    result = build_research_dashboard(sample_rows(), interval_seconds=60)
    assert result["engine"] == "V7.7_HISTORICAL_RESEARCH_DASHBOARD"
    assert result["dataset_quality"]["quality_status"] == "STRUCTURE_VALID"
    assert result["price_statistics"]["first_close"] == 100.0
    assert result["price_statistics"]["last_close"] == 104.0
    assert result["observation_statistics"]["return_observations"] == 3
    assert result["volume_statistics"]["rows_with_volume"] == 4
    assert result["is_forecast"] is False
    assert result["is_trade_signal"] is False
    assert result["real_orders_enabled"] is False
    assert result["paper_only"] is True

def test_missing_volume_is_not_fabricated():
    rows = sample_rows()
    for row in rows:
        row.pop("volume")
    result = build_research_dashboard(rows)
    assert result["volume_statistics"]["classification"] == "NOT_PROVIDED"
    assert result["volume_statistics"]["mean_volume"] is None
    assert result["dataset_quality"]["volume_rows_missing"] == 4

def test_invalid_ohlc_is_rejected():
    rows = sample_rows()
    rows[1]["low"] = rows[1]["high"] + 1
    with pytest.raises(ValueError, match="low exceeds"):
        build_research_dashboard(rows)

def test_duplicate_timestamps_are_rejected():
    rows = sample_rows()
    rows[2]["timestamp"] = rows[1]["timestamp"]
    with pytest.raises(ValueError, match="duplicate timestamp"):
        build_research_dashboard(rows)
