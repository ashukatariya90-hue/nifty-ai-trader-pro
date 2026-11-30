import pytest

from app.paper import PaperLedger


def test_v75_exposure_limit_blocks_buy_fill():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=0.5)
    order = ledger.submit("BUY", 6, 100, "EXPOSURE")
    with pytest.raises(ValueError, match="maximum total paper position exposure"):
        ledger.fill(order["order_id"])
    assert ledger.snapshot()["positions"] == {}


def test_v75_daily_loss_limit_pauses_new_buys_but_allows_exits():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1, daily_loss_limit_fraction=0.02)
    buy = ledger.submit("BUY", 2, 100, "LOSS")
    ledger.fill(buy["order_id"], 100)
    sell = ledger.submit("SELL", 2, 100, "LOSS")
    ledger.fill(sell["order_id"], 89)
    snap = ledger.snapshot()
    assert snap["risk_controls"]["new_buy_fills_paused"] is True
    assert snap["risk_controls"]["daily_loss_limit_basis"] == "REALIZED_PNL_ONLY_UTC"
    blocked = ledger.submit("BUY", 1, 50, "OTHER")
    with pytest.raises(ValueError, match="daily paper loss limit reached"):
        ledger.fill(blocked["order_id"])
    assert snap["real_orders_enabled"] is False


def test_v75_daily_pnl_persists_in_sqlite(tmp_path):
    db = tmp_path / "v75-ledger.sqlite3"
    first = PaperLedger(db_path=str(db))
    first.daily_realized_pnl[first._today_key()] = -123.45
    first._persist()
    second = PaperLedger(db_path=str(db))
    assert second.snapshot()["risk_controls"]["today_realized_pnl_utc"] == -123.45
    assert second.snapshot()["risk_controls"]["max_total_position_exposure"] == 250000


def test_v751_actual_fill_notional_cannot_exceed_order_cap():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=0.2,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 2, 100, "SLIPPAGE")
    with pytest.raises(ValueError, match="actual fill exceeds"):
        ledger.fill(order["order_id"], 150)
    assert ledger.snapshot()["positions"] == {}
    assert ledger.snapshot()["orders"][0]["status"] == "ACCEPTED"


def test_v751_reports_unrealized_pnl_only_when_mark_is_supplied():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 2, 100, "MARK")
    ledger.fill(order["order_id"], 100)
    before = ledger.snapshot()
    assert before["unrealized_pnl"] == 0.0
    assert before["unrealized_pnl_complete"] is False
    ledger.update_market_prices({"MARK": 110}, source="TEST_FEED", timestamp=PaperLedger._now())
    after = ledger.snapshot()
    # Average cost includes the entry fee, so the unrealized figure is net of it.
    assert after["unrealized_pnl"] == pytest.approx(19.8)
    assert after["positions"]["MARK"]["mark_price"] == 110
    assert after["unrealized_pnl_complete"] is True


def test_v751_market_mark_rejects_invalid_prices():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 1, 100, "MARK")
    ledger.fill(order["order_id"])
    with pytest.raises(ValueError, match="finite positive price"):
        ledger.update_market_prices({"MARK": float("nan")}, source="TEST", timestamp=PaperLedger._now())


def test_v752_market_mark_requires_source_and_timezone():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 1, 100, "META")
    ledger.fill(order["order_id"])
    with pytest.raises(ValueError, match="timezone"):
        ledger.update_market_prices({"META": 101}, source="TEST", timestamp="2026-11-29T10:00:00")
    with pytest.raises(ValueError, match="source"):
        ledger.update_market_prices({"META": 101}, source="", timestamp=PaperLedger._now())


def test_v752_stale_market_mark_rejected():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 1, 100, "STALE")
    ledger.fill(order["order_id"])
    with pytest.raises(ValueError, match="stale"):
        ledger.update_market_prices({"STALE": 101}, source="TEST",
                                    timestamp="2020-01-01T00:00:00+00:00")


def test_v752_fill_invalidates_old_mark():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    first = ledger.submit("BUY", 1, 100, "INVALIDATE")
    ledger.fill(first["order_id"])
    ledger.update_market_prices({"INVALIDATE": 110}, source="TEST", timestamp=PaperLedger._now())
    assert ledger.snapshot()["positions"]["INVALIDATE"]["mark_price"] == 110
    second = ledger.submit("BUY", 1, 100, "INVALIDATE")
    ledger.fill(second["order_id"])
    snap = ledger.snapshot()
    assert snap["positions"]["INVALIDATE"]["mark_price"] is None
    assert snap["positions"]["INVALIDATE"]["unrealized_pnl"] is None
    assert snap["unrealized_pnl_complete"] is False


def test_v752_mark_provenance_in_snapshot():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 1, 100, "SOURCE")
    ledger.fill(order["order_id"])
    result = ledger.update_market_prices({"SOURCE": 105}, source="AUTHORIZED_TEST_FEED",
                                         timestamp=PaperLedger._now())
    assert result["SOURCE"]["source"] == "AUTHORIZED_TEST_FEED"
    snap = ledger.snapshot()
    assert snap["positions"]["SOURCE"]["mark_source"] == "AUTHORIZED_TEST_FEED"
    assert snap["positions"]["SOURCE"]["mark_timestamp"] is not None


def test_v752_future_market_mark_rejected():
    ledger = PaperLedger(initial_balance=1000, max_order_notional_fraction=1,
                         max_position_exposure_fraction=1)
    order = ledger.submit("BUY", 1, 100, "FUTURE")
    ledger.fill(order["order_id"])
    with pytest.raises(ValueError, match="future"):
        ledger.update_market_prices({"FUTURE": 101}, source="TEST",
                                    timestamp="2999-01-01T00:00:00+00:00")
