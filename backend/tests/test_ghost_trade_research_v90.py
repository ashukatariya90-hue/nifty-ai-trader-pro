from datetime import datetime,timedelta,timezone
import pytest
from app.ghost_trade_research import analyze_ghost_trade_research

def sample_rows(count=80):
    start=datetime(2026,1,5,tzinfo=timezone.utc); rows=[]; price=22000.0
    for i in range(count):
        drift=2.0 if (i//8)%2==0 else -1.5; o=price; c=price+drift
        rows.append({"timestamp":(start+timedelta(minutes=5*i)).isoformat(),"open":o,
          "high":max(o,c)+5,"low":min(o,c)-5,"close":c,"volume":1000+(i%7)*50})
        price=c
    return rows

def test_research_contract():
    r=analyze_ghost_trade_research(sample_rows())
    assert r["engine"]=="V9_INDEPENDENT_GTI_INSPIRED_RESEARCH" and r["observations"]==80
    assert not r["is_trade_signal"] and not r["real_orders_enabled"]
    assert "daily_poc" in r and "weekly_poc" in r and "demand_supply_zones" in r

def test_rejects_short_history():
    with pytest.raises(ValueError,match="at least 30"): analyze_ghost_trade_research(sample_rows(20))

def test_rejects_invalid_ohlc():
    rows=sample_rows(); rows[10]["low"]=rows[10]["high"]+1
    with pytest.raises(ValueError,match="invalid OHLC"): analyze_ghost_trade_research(rows)

def test_rejects_missing_volume():
    rows=sample_rows(); del rows[0]["volume"]
    with pytest.raises(ValueError,match="volume"): analyze_ghost_trade_research(rows)

def test_rejects_out_of_order_timestamps():
    rows=sample_rows(); rows[40],rows[41]=rows[41],rows[40]
    with pytest.raises(ValueError,match="chronological"): analyze_ghost_trade_research(rows)
