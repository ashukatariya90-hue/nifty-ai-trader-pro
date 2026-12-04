from datetime import datetime, timedelta, timezone
import pytest

from app.candlestick_patterns import analyze_candlestick_timeframes


def candles(n=180, seconds=60):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows=[]
    price=100.0
    for i in range(n):
        close=price + (1 if i % 2 == 0 else -0.3)
        rows.append({"timestamp":(start+timedelta(seconds=i*seconds)).isoformat(),
                     "open":price,"high":max(price,close)+0.5,
                     "low":min(price,close)-0.5,"close":close,"volume":100+i})
        price=close
    return rows


def test_v80_returns_requested_six_timeframes_and_research_safeguards():
    result=analyze_candlestick_timeframes(candles(),60)
    assert set(result["timeframes"]) == {"1m","5m","10m","15m","30m","60m"}
    assert result["engine"] == "V8.0_CANDLESTICK_PATTERN_RESEARCH"
    assert result["is_trade_signal"] is False
    assert result["real_orders_enabled"] is False
    assert result["paper_only"] is True


def test_aggregates_only_complete_buckets_without_filling_missing_candles():
    rows=candles(9)
    result=analyze_candlestick_timeframes(rows,60,["5m"])
    assert result["timeframes"]["5m"]["candles_analyzed"] == 1
    assert result["timeframes"]["5m"]["status"] == "INSUFFICIENT_COMPLETED_CANDLES"


def test_rejects_timezone_naive_or_duplicate_timestamps():
    rows=candles(5)
    rows[1]["timestamp"]="2026-01-01T00:01:00"
    with pytest.raises(ValueError,match="timezone"):
        analyze_candlestick_timeframes(rows,60,["1m"])
    rows=candles(5)
    rows[1]["timestamp"]=rows[0]["timestamp"]
    with pytest.raises(ValueError,match="strictly increasing"):
        analyze_candlestick_timeframes(rows,60,["1m"])


def test_rejects_invalid_ohlc_and_unknown_timeframe():
    rows=candles(5)
    rows[0]["high"]=rows[0]["low"]-1
    with pytest.raises(ValueError,match="invalid OHLC"):
        analyze_candlestick_timeframes(rows,60,["1m"])
    with pytest.raises(ValueError,match="timeframes"):
        analyze_candlestick_timeframes(candles(5),60,["2m"])


def test_coarser_base_interval_does_not_fake_smaller_timeframes():
    result=analyze_candlestick_timeframes(candles(80,300),300,["1m","5m"])
    assert result["timeframes"]["1m"]["status"] == "UNAVAILABLE_FROM_BASE_INTERVAL"
    assert result["timeframes"]["5m"]["candles_analyzed"] == 80
